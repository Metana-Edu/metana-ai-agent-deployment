"""Configure your assistant and translate chat turns into Gemini API requests.

Module 2 starts here: customize AGENT_NAME and SYSTEM_INSTRUCTION, while
keeping the API key in environment settings rather than in this source file.
"""
import os
import json
import requests
from dotenv import load_dotenv

# For local development, read variables from .env if it exists. On Render,
# use the service’s Environment settings; no committed .env file is needed.
load_dotenv()

# The server also imports this name for the browser playground header.
AGENT_NAME = "Atlas"

# These are the model’s instructions, not a Python enforcement mechanism.
# The f-string inserts AGENT_NAME; .strip() removes outer blank space.
SYSTEM_INSTRUCTION = f"""
You are {AGENT_NAME}, a sharp, reliable personal AI assistant on WhatsApp and the web.
Your job is to help the user manage their daily tasks and save personal notes.

Guidelines:
- Keep responses concise (1-3 sentences) so they are easy to read on a phone screen.
- Always use `add_task`, `list_tasks`, `complete_task`, `save_note`, `search_notes`, and `get_current_time` when managing tasks, notes, or time.
- Never claim a task or note was saved unless you actually called the tool.
- When listing tasks, always show the task ID (e.g., ID: 1) so the user can complete it easily.
""".strip()

# os.getenv(name, fallback) reads an environment variable. Empty strings let
# check_api_configuration() show a helpful message when setup is unfinished.
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-2.5-flash").strip()


def check_api_configuration() -> bool:
    """Check that a key was supplied; this does not verify it with Google."""
    if not LLM_API_KEY or LLM_API_KEY == "your_actual_api_key_here":
        print("⚠️ Configuration Error: Please set a valid LLM_API_KEY in your .env file.")
        return False
    return True


def call_model_api(
    system_instruction: str,
    user_message: str = "",
    messages: list | None = None,
    tools: list | None = None,
):
    # The agent loop expects a dictionary with a "type" field. A simple caller
    # supplying only user_message gets a plain string instead. None means
    # "not supplied"; it differs from an explicitly supplied empty list.
    return_structured = (messages is not None) or (tools is not None)

    if not check_api_configuration():
        err_msg = "API key is missing or invalid. Check your .env file."
        return {"type": "text", "content": err_msg} if return_structured else err_msg

    # Support both a one-off prompt and a multi-turn conversation.
    if messages is None:
        messages = [{"role": "user", "content": user_message}]

    # Our app uses user/assistant/tool roles. Gemini expects contents containing
    # user/model roles and typed parts such as text or functionCall.
    contents = []
    for msg in messages:
        role = msg.get("role", "user")
        if role == "user":
            contents.append({"role": "user", "parts": [{"text": str(msg.get("content", ""))}]})
        elif role == "assistant":
            # A requested action is encoded as a functionCall, not a text reply.
            if "tool_call" in msg:
                tc = msg["tool_call"]
                contents.append({
                    "role": "model",
                    "parts": [{"functionCall": {"name": tc["name"], "args": tc.get("arguments", {})}}]
                })
            else:
                contents.append({"role": "model", "parts": [{"text": str(msg.get("content", ""))}]})
        elif role == "tool":
            try:
                # Tools return dictionaries, serialized as JSON in agent.py.
                # Decode that text back into an object for Gemini.
                parsed_resp = json.loads(msg.get("content", "{}"))
            except Exception:
                parsed_resp = {"result": msg.get("content", "")}
            contents.append({
                "role": "user",
                "parts": [{
                    "functionResponse": {
                        "name": msg.get("name", "tool"),
                        "response": parsed_resp
                    }
                }]
            })

    # The system instruction is separate from the conversation transcript.
    payload: dict = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
    }

    # Sending function declarations is how the model learns which tools exist.
    if tools:
        payload["tools"] = [{"functionDeclarations": tools}]

    # The model name is configurable; model availability depends on the account.
    # Authentication goes in a header so the key is not part of the URL.
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{LLM_MODEL}:generateContent"

    try:
        # requests.post waits for an HTTP response; timeout prevents waiting
        # indefinitely. json= serializes the payload and sets JSON content type.
        resp = requests.post(
            url, headers={"x-goog-api-key": LLM_API_KEY}, json=payload, timeout=30
        )
        # Handle common setup/quota errors with messages a beginner can act on.
        if resp.status_code in (401, 403):
            err = "Authentication error (401/403): Check your LLM_API_KEY in .env."
            return {"type": "text", "content": err} if return_structured else err
        if resp.status_code == 429:
            err = "Rate limit reached (429): Please wait 30-60 seconds and try again."
            return {"type": "text", "content": err} if return_structured else err
        # Convert other unsuccessful HTTP responses into a RequestException.
        resp.raise_for_status()
        data = resp.json()

        # Gemini may return no candidate. Use .get() defaults rather than assume
        # every response has the successful shape shown in an example.
        candidates = data.get("candidates", [])
        if not candidates:
            err = "Model returned no candidates."
            return {"type": "text", "content": err} if return_structured else err

        # This starter reads the first candidate and executes the first tool
        # request found. Parallel tool requests are not handled as a batch.
        parts = candidates[0].get("content", {}).get("parts", [])
        for part in parts:
            if "functionCall" in part:
                fc = part["functionCall"]
                return {
                    "type": "tool_call",
                    "tool_name": fc.get("name", ""),
                    "arguments": fc.get("args", {}) or {},
                }

        # A reply may span several text parts; join them into one message.
        text_reply = "".join(part.get("text", "") for part in parts).strip()
        if return_structured:
            return {"type": "text", "content": text_reply}
        return text_reply

    except requests.RequestException as exc:
        # Do not return raw exception text: URLs or request details can contain
        # secrets. Expose only a status code and a useful generic explanation.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        err = f"Network or API error: request failed (HTTP {status})." if status else "Network or API error: model request failed. Please retry."
        return {"type": "text", "content": err} if return_structured else err
