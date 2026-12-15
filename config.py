"""Configure your assistant and translate chat turns into Gemini API requests.

Module 2 starts here: customize AGENT_NAME and SYSTEM_INSTRUCTION, while
keeping the API key in environment settings rather than in this source file.
"""
import os
import re
import json
import time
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
# Gemini 3.8 Flash is the default. When it is busy (HTTP 503 "high demand") or
# does not answer in time, requests fall back to the lighter Flash-Lite model.
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.8-flash").strip()
LLM_FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "gemini-3.5-flash-lite").strip()
# Free-tier keys hit rate limits (HTTP 429) quickly. Retry a few times, but never
# wait so long that WhatsApp or the browser gives up on the request.
GEMINI_MAX_RETRIES = 4
GEMINI_MAX_RETRY_WAIT = 45.0
# 500/503 mean "the model is overloaded", not "your request is wrong".
OVERLOADED_STATUSES = (500, 503)


def check_api_configuration() -> bool:
    """Check that a key was supplied; this does not verify it with Google."""
    if not LLM_API_KEY or LLM_API_KEY == "your_actual_api_key_here":
        print("⚠️ Configuration Error: Please set a valid LLM_API_KEY in your .env file.")
        return False
    return True


def _gemini_function_declarations(tools: list) -> list:
    """Convert our tool schemas into Gemini functionDeclarations.

    Gemini rejects an object schema with no properties, so a tool that takes
    no arguments (such as list_tasks) is declared without a parameters block.
    """
    declarations = []
    for tool in tools:
        declaration = {"name": tool["name"], "description": tool.get("description", "")}
        parameters = tool.get("parameters") or {}
        properties = parameters.get("properties") or {}
        if properties:
            schema = {"type": "object", "properties": properties}
            required = parameters.get("required") or []
            if required:
                schema["required"] = required
            declaration["parameters"] = schema
        declarations.append(declaration)
    return declarations


def _format_gemini_error(resp) -> str:
    """Show Google’s own error message, which explains most setup problems."""
    try:
        message = resp.json().get("error", {}).get("message", "").strip()
    except Exception:
        message = ""
    if not message:
        message = (getattr(resp, "text", "") or "").strip()[:300] or str(getattr(resp, "reason", ""))
    return f"Gemini API error {resp.status_code}: {message}"


def _retry_after_seconds(resp, attempt: int) -> float:
    """Use the wait time Google suggests, or back off 1s, 2s, 4s... if none."""
    header = str(resp.headers.get("Retry-After", "") or "").strip()
    if header:
        try:
            return max(1.0, float(header))
        except ValueError:
            pass
    try:
        payload = resp.json()
        for detail in payload.get("error", {}).get("details", []):
            match = re.match(r"([\d.]+)\s*s?", str(detail.get("retryDelay", "")).strip(), re.I)
            if match:
                return max(1.0, float(match.group(1)))
        match = re.search(r"retry in ([\d.]+)", payload.get("error", {}).get("message", ""), re.I)
        if match:
            return max(1.0, float(match.group(1)))
    except Exception:
        pass
    return float(min(2 ** attempt, 16))


def _model_url(model: str) -> str:
    # Authentication goes in a header, so the key is never part of this URL.
    return f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _post_gemini(url: str, payload: dict, headers: dict):
    """POST to one model, retrying briefly when it is busy or rate limited."""
    last_response = None
    for attempt in range(GEMINI_MAX_RETRIES + 1):
        # requests.post waits for an HTTP response; timeout prevents waiting
        # indefinitely. json= serializes the payload and sets JSON content type.
        last_response = requests.post(url, json=payload, headers=headers, timeout=30)
        status = last_response.status_code
        if status in OVERLOADED_STATUSES and attempt < 1:
            # One short retry for "high demand"; after that, use the fallback model.
            print(f"⚠️ Gemini is busy ({status}). Retrying once in 2s...")
            time.sleep(2)
            continue
        if status != 429 or attempt == GEMINI_MAX_RETRIES:
            return last_response
        wait = min(_retry_after_seconds(last_response, attempt), GEMINI_MAX_RETRY_WAIT)
        print(f"⚠️ Gemini rate limit (429). Retrying in {wait:.0f}s (attempt {attempt + 1}/{GEMINI_MAX_RETRIES})...")
        time.sleep(wait)
    return last_response


def _post_with_fallback(payload: dict, headers: dict):
    """Try LLM_MODEL first; switch to LLM_FALLBACK_MODEL if it is unavailable."""
    can_fall_back = bool(LLM_FALLBACK_MODEL) and LLM_FALLBACK_MODEL != LLM_MODEL
    try:
        resp = _post_gemini(_model_url(LLM_MODEL), payload, headers)
    except (requests.Timeout, requests.ConnectionError) as exc:
        if not can_fall_back:
            raise
        print(f"⚠️ {LLM_MODEL} did not respond ({exc.__class__.__name__}). Falling back to {LLM_FALLBACK_MODEL}.")
        return _post_gemini(_model_url(LLM_FALLBACK_MODEL), payload, headers)
    # 404 usually means the model name is retired or not offered to this key.
    if can_fall_back and resp.status_code in OVERLOADED_STATUSES + (404,):
        print(f"⚠️ {LLM_MODEL} unavailable ({resp.status_code}). Falling back to {LLM_FALLBACK_MODEL}.")
        resp = _post_gemini(_model_url(LLM_FALLBACK_MODEL), payload, headers)
    return resp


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
            if msg.get("model_content"):
                # Gemini 3 models attach a "thought signature" to each tool call.
                # Send the model’s turn back exactly as received, or the next
                # request fails with HTTP 400.
                contents.append(msg["model_content"])
            elif "tool_call" in msg:
                # A requested action is encoded as a functionCall, not a text reply.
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
            function_response = {"name": msg.get("name", "tool"), "response": parsed_resp}
            # Match the result to the call it answers, when Gemini supplied an ID.
            if msg.get("tool_call_id"):
                function_response["id"] = msg["tool_call_id"]
            contents.append({"role": "user", "parts": [{"functionResponse": function_response}]})

    # The system instruction is separate from the conversation transcript.
    payload: dict = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
    }

    # Sending function declarations is how the model learns which tools exist.
    if tools:
        payload["tools"] = [{"functionDeclarations": _gemini_function_declarations(tools)}]

    headers = {"Content-Type": "application/json", "x-goog-api-key": LLM_API_KEY}

    try:
        resp = _post_with_fallback(payload, headers)
        # Handle common setup/quota errors with messages a beginner can act on.
        if resp.status_code in (401, 403):
            err = "Authentication error (401/403): Check your LLM_API_KEY in .env."
            return {"type": "text", "content": err} if return_structured else err
        if resp.status_code == 429:
            err = "Rate limit reached (429): Gemini is still busy after retries. Please wait a minute and try again."
            return {"type": "text", "content": err} if return_structured else err
        if resp.status_code in OVERLOADED_STATUSES:
            err = "Gemini is overloaded right now (high demand). Please wait a minute and try again."
            return {"type": "text", "content": err} if return_structured else err
        if resp.status_code >= 400:
            err = _format_gemini_error(resp)
            return {"type": "text", "content": err} if return_structured else err
        data = resp.json()

        # Gemini may return no candidate. Use .get() defaults rather than assume
        # every response has the successful shape shown in an example.
        candidates = data.get("candidates", [])
        if not candidates:
            err = "Model returned no candidates."
            return {"type": "text", "content": err} if return_structured else err

        # This starter reads the first candidate and executes the first tool
        # request found. Parallel tool requests are not handled as a batch.
        model_content = candidates[0].get("content") or {}
        parts = model_content.get("parts", [])
        for part in parts:
            if "functionCall" in part:
                fc = part["functionCall"]
                return {
                    "type": "tool_call",
                    "tool_name": fc.get("name", ""),
                    "arguments": fc.get("args", {}) or {},
                    "tool_call_id": fc.get("id"),
                    # Keep the full model turn (including its thought signature).
                    "model_content": {"role": model_content.get("role", "model"), "parts": parts},
                }

        # A reply may span several text parts; join them into one message.
        text_reply = "".join(part.get("text", "") for part in parts if "text" in part).strip()
        if return_structured:
            return {"type": "text", "content": text_reply}
        return text_reply

    except requests.RequestException as exc:
        # Do not return raw exception text: URLs or request details can contain
        # secrets. Expose only a status code and a useful generic explanation.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        err = f"Network or API error: request failed (HTTP {status})." if status else "Network or API error: model request failed. Please retry."
        return {"type": "text", "content": err} if return_structured else err
