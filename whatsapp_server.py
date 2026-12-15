"""Expose one agent through a browser chat and Meta’s WhatsApp webhooks.

Course Modules 1 and 3: Uvicorn runs the FastAPI app below. Routes beginning
with @app.get/@app.post receive HTTP requests. Both chat channels eventually
call the same generate_reply() function, so their agent logic is shared.
"""
import os
import hmac
import hashlib
import re
import secrets
from html import escape
import requests
from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.responses import PlainTextResponse, HTMLResponse, JSONResponse
from dotenv import load_dotenv

from agent import generate_reply
from config import AGENT_NAME

# Load local .env settings when developing; Render supplies these through
# its environment dashboard. Never paste real tokens into this source file.
load_dotenv()

# Uvicorn’s whatsapp_server:app start command imports this exact object.
app = FastAPI(title="Metana AI Agent Deployment — Personal AI Agent")

# Access token = permission to send; phone number ID = sender resource ID.
# VERIFY_TOKEN is the matching string used during the callback handshake.
# The app secret signs incoming payloads; it is not the access token.
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "").strip()
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "metana_verify_token_123").strip()
WHATSAPP_APP_SECRET = os.getenv("WHATSAPP_APP_SECRET", "").strip()
# Graph API version for sending replies. v26.0 is current; Meta retires old
# versions (v19/v20 no longer work), so override this if API Setup shows newer.
WHATSAPP_API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v26.0").strip() or "v26.0"
# Anyone with your Render URL can open the web chat, so /api/chat requires this
# password. Set WEB_CHAT_PASSWORD in Render -> Environment. Empty = chat locked.
WEB_CHAT_PASSWORD = os.getenv("WEB_CHAT_PASSWORD", "").strip()
# Every browser visitor shares this one ID. It is fixed on the server so a caller
# cannot pass someone's WhatsApp number as user_id and read their tasks.
WEB_CHAT_USER_ID = "web_playground_user"

# Meta can retry an event. Remember IDs seen by this process to avoid some
# duplicate replies. This set resets on restart and is not a durable queue.
PROCESSED_MESSAGE_IDS: set[str] = set()


@app.get("/", response_class=HTMLResponse)
async def web_chat_playground():
    """Return the browser demo as HTML; its JavaScript calls POST /api/chat."""
    # escape() prevents a customized name from becoming executable HTML.
    # Use a normal string: JavaScript braces must not become Python f-string
    # expressions. Replace only our explicit name placeholder at the end.
    safe_agent_name = escape(AGENT_NAME)
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>__AGENT_NAME__ — Metana AI Agent Playground</title>
    <meta name="description" content="A personal AI agent built with Metana’s AI learning course: Python, Gemini, cloud deployment, and WhatsApp.">
    <!-- CSS controls appearance; it does not run the agent or save data. -->
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 0; display: flex; justify-content: center; align-items: center; height: 100vh; }
        .chat-container { width: 100%; max-width: 600px; height: 90vh; background: #1e293b; border-radius: 12px; box-shadow: 0 10px 25px rgba(0,0,0,0.3); display: flex; flex-direction: column; overflow: hidden; border: 1px solid #334155; }
        .chat-header { background: #0284c7; padding: 16px; font-size: 1.1rem; font-weight: bold; display: flex; justify-content: space-between; align-items: center; }
        .chat-messages { flex: 1; padding: 16px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; }
        .message { max-width: 80%; padding: 10px 14px; border-radius: 8px; line-height: 1.4; font-size: 0.95rem; }
        .message.user { background: #0369a1; align-self: flex-end; border-bottom-right-radius: 2px; }
        .message.assistant { background: #334155; align-self: flex-start; border-bottom-left-radius: 2px; }
        .chat-input-box { padding: 12px; background: #0f172a; display: flex; gap: 8px; border-top: 1px solid #334155; }
        input { flex: 1; padding: 10px 14px; background: #1e293b; border: 1px solid #475569; border-radius: 6px; color: #f8fafc; font-size: 0.95rem; outline: none; }
        input:focus { border-color: #0284c7; }
        button { padding: 10px 20px; background: #0284c7; color: white; border: none; border-radius: 6px; font-weight: bold; cursor: pointer; transition: background 0.2s; }
        button:hover { background: #0369a1; }
        .lock { padding: 12px 16px; background: #0f172a; border-bottom: 1px solid #334155; display: flex; gap: 8px; align-items: center; font-size: 0.85rem; }
        .lock input { padding: 8px 10px; }
    </style>
</head>
<body>
    <div class="chat-container">
        <div class="chat-header">
            <span>🤖 __AGENT_NAME__ (Cloud Agent)</span>
            <span style="font-size: 0.8rem; background: #0369a1; padding: 4px 8px; border-radius: 4px;">Live Online</span>
        </div>
        <!-- The password is checked by the server, not by this page. -->
        <div class="lock">
            <span>🔒 Password</span>
            <input type="password" id="chatPassword" placeholder="Your WEB_CHAT_PASSWORD" autocomplete="current-password">
        </div>
        <div class="chat-messages" id="chatMessages">
            <div class="message assistant">Hello! I'm __AGENT_NAME__, your cloud-hosted personal assistant. How can I help you manage your tasks and notes today?</div>
        </div>
        <div class="chat-input-box">
            <input type="text" id="userInput" placeholder="Type a message or try 'Add buy milk to my tasks'..." autofocus>
            <button onclick="sendMessage()">Send</button>
        </div>
    </div>
    <a href="https://metana.io" target="_blank" rel="noopener noreferrer" style="position: fixed; bottom: 10px; color: #a3b18a; font-size: 12px;">Built with Metana · AI learning &amp; courses</a>
    <!-- This code runs in the learner’s browser, not on the Python server. -->
    <script>
        // Keep references to the transcript and input so we can update them.
        const messagesDiv = document.getElementById('chatMessages');
        const inputField = document.getElementById('userInput');
        const passwordField = document.getElementById('chatPassword');
        // Remember the password for this browser tab only (cleared when it closes).
        try { passwordField.value = sessionStorage.getItem('chatPassword') || ''; } catch (e) {}
        
        // Enter and the Send button use the same sendMessage() function.
        inputField.addEventListener('keypress', function (e) {
            if (e.key === 'Enter') sendMessage();
        });

        async function sendMessage() {
            const text = inputField.value.trim();
            if (!text) return;

            // Display the user’s message immediately, then clear the input.
            appendMessage(text, 'user');
            inputField.value = '';
            messagesDiv.scrollTop = messagesDiv.scrollHeight;

            // Remember the temporary reply’s ID so we can replace Thinking...
            // when the server responds, instead of adding a second reply bubble.
            const loadingId = appendMessage('Thinking...', 'assistant');

            try {
                // Send JSON to our own server. No Gemini key is exposed here.
                // The server picks the user ID; the page only sends the password.
                const response = await fetch('/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-Chat-Password': passwordField.value },
                    body: JSON.stringify({ message: text })
                });
                // await pauses this function until the response body is ready.
                const data = await response.json();
                if (response.ok) { try { sessionStorage.setItem('chatPassword', passwordField.value); } catch (e) {} }
                document.getElementById(loadingId).innerText = data.reply || 'Something went wrong.';
            } catch (err) {
                document.getElementById(loadingId).innerText = 'Error connecting to cloud server.';
            }
            messagesDiv.scrollTop = messagesDiv.scrollHeight;
        }

        function appendMessage(text, sender) {
            const div = document.createElement('div');
            div.className = `message ${sender}`;
            const id = 'msg-' + Math.random().toString(36).substring(2, 9);
            div.id = id;
            // innerText displays model replies as text rather than HTML.
            div.innerText = text;
            messagesDiv.appendChild(div);
            messagesDiv.scrollTop = messagesDiv.scrollHeight;
            return id;
        }
    </script>
</body>
</html>
    """.replace("__AGENT_NAME__", safe_agent_name)


@app.post("/api/chat")
async def web_chat_endpoint(request: Request):
    """Check the password, read a browser/API message, and return a JSON reply."""
    if not WEB_CHAT_PASSWORD:
        return JSONResponse(status_code=503, content={
            "reply": "Web chat is locked. Add a WEB_CHAT_PASSWORD environment variable in Render, then redeploy."
        })
    # compare_digest avoids leaking how many characters matched.
    supplied = request.headers.get("X-Chat-Password", "")
    if not secrets.compare_digest(supplied.encode("utf-8"), WEB_CHAT_PASSWORD.encode("utf-8")):
        return JSONResponse(status_code=401, content={
            "reply": "Wrong password. Enter the WEB_CHAT_PASSWORD you set in Render (top of this page)."
        })

    # FastAPI serializes the returned Python dictionary into a JSON response.
    data = await request.json()
    user_message = str(data.get("message", "")).strip()
    # Ignore any user_id in the request body: browser chat always uses one ID.
    user_id = WEB_CHAT_USER_ID

    if not user_message:
        return {"reply": "Please enter a message."}

    # The model call is synchronous in this learning starter. async def does
    # not make that work run in the background or turn it into a job queue.
    reply_text = generate_reply(user_message=user_message, user_id=user_id)
    return {"reply": reply_text, "agent_name": AGENT_NAME}


def verify_webhook_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Check Meta’s signature against the exact bytes it sent to this server."""
    # The starter allows unsigned requests when no secret is configured.
    # Set WHATSAPP_APP_SECRET to enable this verification.
    if not WHATSAPP_APP_SECRET:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    # HMAC combines the raw body with the shared app secret. Re-encoding
    # parsed JSON could change its bytes, so verify before interpreting it.
    expected = hmac.new(
        WHATSAPP_APP_SECRET.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha256,
    ).hexdigest()
    received = signature_header.split("sha256=", 1)[1]
    # compare_digest avoids an ordinary early-exit string comparison.
    return hmac.compare_digest(expected, received)


def send_whatsapp_reply(recipient_phone: str, reply_text: str) -> dict:
    """Ask Meta to send text; a successful HTTP response is not a delivery receipt."""
    # Dry run lets browser-only learners inspect the intended reply without
    # making a WhatsApp request. Nothing is delivered to a phone in this case.
    if not WHATSAPP_TOKEN or not WHATSAPP_PHONE_NUMBER_ID:
        print(f"[WhatsApp Dry-Run Reply to {recipient_phone}]: {reply_text}")
        return {"status": "dry_run", "to": recipient_phone, "text": reply_text}

    # Validate the version’s shape (for example v26.0). Meta still decides
    # which versions are supported; an override must use the vNN.N format.
    if not re.fullmatch(r"v[0-9]+\.[0-9]+", WHATSAPP_API_VERSION):
        return {"status": "error", "message": "WHATSAPP_API_VERSION must look like v26.0 (format: vNN.N)."}

    url = f"https://graph.facebook.com/{WHATSAPP_API_VERSION}/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    # The token authenticates this server to Meta. Do not put it in the URL.
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    # "to" is the recipient phone; the URL’s phone-number ID is the sender.
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient_phone,
        "type": "text",
        "text": {"body": reply_text},
    }
    # Meta receives a JSON message request; it does not call the model here.
    resp = requests.post(url, headers=headers, json=payload, timeout=20)
    if not resp.ok:
        # Meta’s error text names the cause (expired token, unverified recipient...).
        print(f"⚠️ WhatsApp send failed: HTTP {resp.status_code}: {str(getattr(resp, 'text', ''))[:300]}")
        return {"status": "error", "http_status": resp.status_code}
    return {"status": "sent", "http_status": resp.status_code}


def handle_incoming_whatsapp_message(sender_phone: str, message_text: str) -> str:
    """Use the sender’s phone as the ID for this channel’s memory and tools."""
    return generate_reply(user_message=message_text, user_id=sender_phone)


@app.get("/webhook")
async def verify_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    # Query aliases accept Meta’s dotted names such as hub.verify_token.
    # On success, echo the challenge as plain text, not a JSON object.
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        print("✅ Webhook verified successfully with Meta!")
        return PlainTextResponse(content=hub_challenge or "", status_code=200)
    raise HTTPException(status_code=403, detail="Webhook verification failed: token mismatch.")


@app.post("/webhook")
async def receive_whatsapp_webhook(request: Request):
    # First validate the signature, then decode the JSON notification.
    raw_body = await request.body()
    sig_header = request.headers.get("X-Hub-Signature-256")
    if not verify_webhook_signature(raw_body, sig_header):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")

    payload = await request.json()
    try:
        # Meta nests notifications as entry -> changes -> value -> messages.
        # Some notifications contain delivery statuses rather than messages.
        entries = payload.get("entry", [])
        for entry in entries:
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages = value.get("messages", [])
                for msg in messages:
                    msg_id = msg.get("id")
                    # Skip an ID seen by this process. IDs are recorded before
                    # processing finishes, so this is not guaranteed delivery.
                    if msg_id and msg_id in PROCESSED_MESSAGE_IDS:
                        continue
                    if msg_id:
                        PROCESSED_MESSAGE_IDS.add(msg_id)

                    # This starter handles plain text only, not audio/images.
                    if msg.get("type") == "text":
                        sender_phone = msg.get("from", "whatsapp_user")
                        message_text = msg.get("text", {}).get("body", "").strip()
                        if message_text:
                            print(f"📩 [WhatsApp Incoming from {sender_phone}]: {message_text}")
                            reply_text = handle_incoming_whatsapp_message(sender_phone, message_text)
                            print(f"📤 [Agent Reply to {sender_phone}]: {reply_text}")
                            send_whatsapp_reply(sender_phone, reply_text)
    except Exception as exc:
        print(f"⚠️ Error processing webhook payload: {exc}")

    # This HTTP acknowledgement tells Meta the handler returned. It does not
    # prove the agent’s outgoing WhatsApp message reached the recipient.
    return {"status": "ok"}
