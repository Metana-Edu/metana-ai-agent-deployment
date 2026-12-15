"""Coordinate the model, tools, and short-term memory (course Modules 1–2).

Follow one request through generate_reply():
    user message -> model decision -> optional Python tool -> model reply
The model chooses an action; this file decides which real function may execute.
"""
import json
from config import AGENT_NAME, SYSTEM_INSTRUCTION, call_model_api
# get_current_time also lives in tools.py, but it is not connected yet: wiring
# it in (import, schema, and AVAILABLE_TOOLS entry) is the Lesson 7 exercise.
from tools import add_task, list_tasks, complete_task, save_note, search_notes

# A step is one model request, not one chat message. A tool result may require
# another request, so cap the loop to avoid an accidental endless chain.
MAX_STEPS = 5
# Store at most 10 individual messages (roughly five user/reply pairs).
MAX_HISTORY_MESSAGES = 10
# This dictionary belongs to the running Python process. Restarting the server
# empties it; durable tasks and notes live separately in storage.py.
CONVERSATION_HISTORY: dict[str, list[dict]] = {}

# A schema is a menu for the model, not executable Python. Its name must match
# both a function in tools.py and a key in AVAILABLE_TOOLS below.
# "properties" describes accepted arguments; "required" names mandatory ones.
# user_id is deliberately omitted: the application supplies it, not the model.
TOOL_SCHEMAS = [
    {
        "name": "add_task",
        "description": "Adds a new task to the user's task list.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "The title or description of the task."
                }
            },
            "required": ["title"]
        }
    },
    {
        "name": "list_tasks",
        "description": "Lists all tasks currently stored in the user's task list.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "complete_task",
        "description": "Marks a task as completed using its unique integer ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "integer",
                    "description": "The numeric ID of the task to complete."
                }
            },
            "required": ["task_id"]
        }
    },
    {
        "name": "save_note",
        "description": "Saves a new personal note for the user.",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "The text content of the note to save."
                }
            },
            "required": ["content"]
        }
    },
    {
        "name": "search_notes",
        "description": "Searches the user's saved notes by keyword, or returns all notes if query is empty.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The keyword to search for in notes (leave empty string to list all notes)."
                }
            },
            "required": []
        }
    },
]

# This allowlist maps model-selected names to actual Python function objects.
# To add a tool: define it in tools.py, import it, describe its schema above,
# and register the same name here (Lesson 7 does this for get_current_time). Never execute arbitrary model-written code.
AVAILABLE_TOOLS = {
    "add_task": add_task,
    "list_tasks": list_tasks,
    "complete_task": complete_task,
    "save_note": save_note,
    "search_notes": search_notes,
}


def _is_transient_api_error(text: str) -> bool:
    """Recognize setup/quota errors so they are not saved as chat history.

    Otherwise the model would see its own "rate limit" message next turn and
    might repeat it even after the API has recovered.
    """
    lowered = (text or "").lower()
    return any(marker in lowered for marker in (
        "rate limit reached",
        "overloaded right now",
        "gemini api error",
        "network or api error",
        "authentication error",
        "api key is missing",
    ))


def reset_conversation(user_id: str = "default_user") -> str:
    # Replace only this user’s chat transcript. No database deletion occurs.
    CONVERSATION_HISTORY[user_id] = []
    return "Conversation history has been reset. Your saved tasks and notes remain intact."


def execute_tool_call(tool_name: str, arguments: dict, user_id: str = "default_user") -> dict:
    # Unknown names become structured errors the model can explain to the user.
    if tool_name not in AVAILABLE_TOOLS:
        return {
            "status": "error",
            "message": f"Unknown tool '{tool_name}'. Available tools: {list(AVAILABLE_TOOLS.keys())}"
        }

    tool_function = AVAILABLE_TOOLS[tool_name]
    try:
        # Copy arguments so we do not alter the model response in place.
        call_args = dict(arguments or {})
        # Override even a model-supplied ID with the ID from the incoming request.
        # This scopes queries; it does not authenticate browser callers.
        call_args["user_id"] = user_id
        # ** expands a dictionary into named arguments, e.g. add_task(title=...).
        return tool_function(**call_args)
    except Exception as exc:
        return {
            "status": "error",
            "message": f"Error executing tool '{tool_name}': {str(exc)}"
        }


def generate_reply(user_message: str, user_id: str = "default_user") -> str:
    # Handle reset locally, without spending a model API request.
    cleaned_input = user_message.strip()
    if cleaned_input.lower() in ["/reset", "reset"]:
        return reset_conversation(user_id)

    # A fresh user starts with an empty transcript. Copy the saved list before
    # adding temporary tool calls so these do not mutate stored history.
    user_history = CONVERSATION_HISTORY.get(user_id, [])
    messages = list(user_history) + [{"role": "user", "content": cleaned_input}]

    for step in range(MAX_STEPS):
        # config.py translates our messages into Gemini’s API format and returns
        # either {"type": "text", ...} or {"type": "tool_call", ...}.
        response = call_model_api(
            system_instruction=SYSTEM_INSTRUCTION,
            messages=messages,
            tools=TOOL_SCHEMAS
        )

        # A text response ends this turn. API errors also arrive as text, so
        # the learner sees an explanation rather than a missing response.
        if response.get("type") != "tool_call":
            final_text = response.get("content", "I'm not sure how to respond to that.")
            if _is_transient_api_error(final_text):
                return final_text
            updated_history = user_history + [
                {"role": "user", "content": cleaned_input},
                {"role": "assistant", "content": final_text},
            ]
            # Negative slicing keeps only the newest messages. Intermediate tool
            # calls stay in this turn’s working list, not in the saved transcript.
            CONVERSATION_HISTORY[user_id] = updated_history[-MAX_HISTORY_MESSAGES:]
            return final_text

        tool_name = response["tool_name"]
        tool_args = response.get("arguments", {})

        # Execute locally: the language model cannot directly update SQLite.
        tool_result = execute_tool_call(tool_name, tool_args, user_id=user_id)

        # Tell the model what it requested AND what the tool actually returned.
        # The next loop iteration can then explain the result or request a tool.
        messages.append({
            "role": "assistant",
            "tool_call": {"name": tool_name, "arguments": tool_args},
            # Gemini 3 needs its original turn (with thought signature) echoed back.
            "model_content": response.get("model_content"),
        })
        messages.append({
            "role": "tool",
            "name": tool_name,
            "content": json.dumps(tool_result),
            "tool_call_id": response.get("tool_call_id"),
        })

    # Reaching the limit exits the loop cleanly. It does not roll back actions
    # already performed by earlier tools in this turn.
    return "I reached my maximum step limit while working on your request. Please try breaking it into smaller steps."
