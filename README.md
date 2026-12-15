# Metana AI Agent Deployment — Python, Gemini & WhatsApp

Build and deploy your own **personal AI agent** with Python, FastAPI, Google Gemini, SQLite, and the WhatsApp Cloud API. This browser-first starter accompanies **Metana’s free “Deploy Your Personal AI Agent in the Cloud” course**: four modules and 16 hands-on lessons covering AI agents, tool calling, conversation memory, cloud deployment, and WhatsApp integration.

> Built through Metana’s free Personal AI Agent course. Explore [Metana’s AI learning and courses](https://metana.io).

Unlike a basic chatbot that generates text, this AI agent can call Python tools to create tasks, complete tasks, save notes, and retrieve information. Start in the built-in browser playground, then connect the same agent to WhatsApp.

## New to Python? Read the code in this order

The source includes beginner-friendly comments explaining what each major step does and why it exists. Follow one message through these files:

1. **`whatsapp_server.py`** receives a browser or WhatsApp message and chooses the `user_id`.
2. **`agent.py` → `generate_reply()`** loads recent chat history and asks the model what to do.
3. **`config.py` → `call_model_api()`** translates the conversation into Gemini's request format and interprets its response.
4. **`tools.py`** validates the requested action and calls the database helpers.
5. **`storage.py`** reads or updates SQLite, then returns the actual result to the tool and model.
6. **Back in `whatsapp_server.py`**, the final reply goes to the browser or WhatsApp.

Start by changing `AGENT_NAME`, then trace `add_task` from its schema to its function and SQL insert. Comments in `.env.example`, `render.yaml`, and `requirements.txt` explain the setup files as well. Look for the distinction between the model **requesting** an action and Python **executing** it.

## What you will build

- A personal AI assistant you can customize for study, work, or daily planning.
- A bounded tool-calling loop powered by Google Gemini.
- Task and note tools backed by SQLite and scoped by `user_id`.
- Short-term conversation memory, with a `/reset` command.
- A FastAPI web chat playground and WhatsApp webhook on a cloud HTTPS URL.
- A public GitHub portfolio project to submit when claiming your **Metana Certificate of Completion** through the learning platform.

This is a hands-on **AI learning project**, designed to accompany Metana’s AI courses. You can complete the cloud path using GitHub’s browser editor and Render without installing Python on your laptop. An optional local-development path is included below.

## Quick start: deploy your AI agent to Render

### 1. Create your repository

On the GitHub template repository, click **Use this template → Create a new repository**. If you don't see **Use this template**, click **Fork** instead; both give you your own copy. A suggested name for your own copy is:

```text
metana-ai-agent-deployment
```

Make your copy public if you plan to submit it for the course certificate. Keep the Metana attribution in your README so other learners can discover the course. The certificate accepts any public repository name; including `metana` is encouraged, not required.

### 2. Get a Gemini API key

Create an API key in [Google AI Studio](https://aistudio.google.com/apikey). You will store it as **`LLM_API_KEY`** in your cloud environment, not in your repository. The variable name `LLM_API_KEY` is what this template reads, even though the key comes from Gemini.

The starter uses `gemini-3.8-flash`. When that model is overloaded (HTTP 503 "high demand") or does not respond, requests automatically fall back to `gemini-3.5-flash-lite`. Model access, free quotas, and availability depend on your account and may change. Check Google’s [model documentation](https://ai.google.dev/gemini-api/docs/models) and [deprecation schedule](https://ai.google.dev/gemini-api/docs/deprecations); override `LLM_MODEL` with a compatible available model if needed.

### 3. Create a Render web service

In [Render](https://dashboard.render.com), click **+ New → Web Service**, connect your GitHub repository, and configure:

| Setting | Value |
| --- | --- |
| Runtime | Python 3, using Python 3.10 or newer |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn whatsapp_server:app --host 0.0.0.0 --port $PORT` |
| Instance | Free, if available for your account and suitable for your learning project |
| Environment variable | `LLM_API_KEY` = your Gemini API key |
| Environment variable | `WEB_CHAT_PASSWORD` = a password you make up (12+ characters) |
| Optional model override | `LLM_MODEL` / `LLM_FALLBACK_MODEL` = compatible Gemini models available to your account |

Then click **Deploy Web Service**. Alternatively, use the included `render.yaml` as a Render Blueprint. It explicitly selects the free plan and prompts for `LLM_API_KEY` and `WEB_CHAT_PASSWORD` during initial setup. WhatsApp variables are added later through the environment dashboard.

Once deployment succeeds, open your service’s HTTPS URL. You should see the **Metana AI Agent Playground** with the default assistant name, **Atlas**. Type your `WEB_CHAT_PASSWORD` into the 🔒 box at the top before chatting. Your Render URL is public, so the chat stays locked until that variable is set. If auto-deploy is enabled for your connected branch, subsequent GitHub commits trigger redeployments.

### 4. Try a real action

Send these messages in the browser playground:

```text
Hello! Who are you?
Add "finish my Metana AI course" to my tasks.
What are my tasks?
Save a note: I deployed my first personal AI agent with Metana.
Search my notes for Metana.
```

Use the actual task ID returned by your assistant when completing a task:

```text
Mark task 1 as complete.
```

Reply wording varies with the model. Look for a real task or note being retrieved on a later message, rather than requiring an exact example response.

## Connect your AI agent to WhatsApp

1. Create a Meta developer app with WhatsApp access and open its **API Setup** area.
2. Add and verify your recipient phone number in the WhatsApp test sandbox. Send Meta’s sample message first to confirm eligibility.
3. Add these variables to your Render service:
   - `WHATSAPP_TOKEN`: the access token supplied by Meta.
   - `WHATSAPP_PHONE_NUMBER_ID`: the sender phone number ID, not the phone number itself.
   - `WHATSAPP_API_VERSION` (optional): defaults to `v26.0`. Only set it if Meta API Setup shows a newer version. Old versions such as `v19.0`/`v20.0` are retired and fail.
   - `VERIFY_TOKEN`: the same verification string you will enter in Meta. The learning starter defaults to `metana_verify_token_123`.
   - `WHATSAPP_APP_SECRET`: your Meta app secret, to enable webhook signature checks.
4. Deploy the updated environment settings. In Meta’s webhook configuration, set the callback URL to:

   ```text
   https://YOUR-SERVICE.onrender.com/webhook
   ```

5. Enter the matching verify token, verify the callback, and subscribe to the **`messages`** webhook field.
6. Open WhatsApp and message the test number. Try adding and listing a task.

WhatsApp setup, token lifetimes, recipient restrictions, API versions, and messaging windows are controlled by Meta. Follow the values and eligibility shown in your account. The browser playground can be used before any WhatsApp variables are set.

## How the agent works

```text
Browser playground ─┐
                    ├─ FastAPI → agent loop → Gemini model
WhatsApp webhook ───┘                  │
                                Python tools
                                      │
                              SQLite tasks & notes
                                      │
                         Browser or WhatsApp reply
```

The model selects a tool from `TOOL_SCHEMAS`; Python dispatches it through `AVAILABLE_TOOLS`. Tool results are returned to the model so its reply can describe what actually happened. `MAX_STEPS = 5` bounds the loop.

### Project structure

| File | Purpose |
| --- | --- |
| `config.py` | Assistant name, system instructions, Gemini API calls, model selection, and `LLM_API_KEY` loading. |
| `agent.py` | `generate_reply()`, tool schemas, tool dispatch, bounded agent loop, and per-user conversation history. |
| `tools.py` | `add_task`, `list_tasks`, `complete_task`, `save_note`, `search_notes`, and UTC `get_current_time`. |
| `storage.py` | SQLite tables and queries for tasks and notes, scoped by `user_id`. |
| `whatsapp_server.py` | Browser chat page, `/api/chat`, webhook verification, incoming WhatsApp messages, and reply delivery. |
| `requirements.txt` | Python packages required by the starter. |
| `render.yaml` | Render deployment settings. |
| `.env.example` | Placeholder environment settings for local development. |

### Memory, storage, and user IDs

- **Conversation memory** is an in-process dictionary in `agent.py`, limited to the latest 10 user/assistant messages. It disappears when the process restarts.
- **SQLite records** are stored in `agent_data.db`. Sending `/reset` clears only conversation memory; tasks and notes are left untouched.
- **Free cloud storage is not durable.** Render’s free service filesystem can be replaced on redeploy, restart, or idle spin-down. SQLite data can be lost at those events. Use a supported persistent database or paid persistent disk for durable records; that upgrade is not implemented by this template. See [Render’s free-service limits](https://render.com/docs/free).
- All browser chat uses the single ID `web_playground_user`, fixed on the server; any `user_id` sent to `/api/chat` is ignored. WhatsApp uses the sender phone number as the user ID.
- `user_id` scoping separates database queries; it is **not authentication**. The only gate is `WEB_CHAT_PASSWORD`: everyone with the password shares the same browser tasks and notes. This learning starter does not provide private multi-user accounts.

### HTTP endpoints

| Method | Path | Behavior |
| --- | --- | --- |
| `GET` | `/` | Browser chat playground. |
| `POST` | `/api/chat` | JSON input with `message`, plus an `X-Chat-Password` header; returns `reply` and `agent_name` (401 wrong password, 503 no password set). |
| `GET` | `/webhook` | Meta verification challenge using `hub.mode`, `hub.verify_token`, and `hub.challenge`. |
| `POST` | `/webhook` | Receives WhatsApp events and sends a reply for incoming text messages. |

## Follow the four-module Metana course

| Module | Lessons | What you build or verify |
| --- | --- | --- |
| 1. Launch Your Agent in the Cloud | 1–4 | Repository, Gemini key, Render deployment, and browser chat. |
| 2. Customize Your Agent’s Brain, Tools & Memory | 5–8 | Persona, tool schemas, wiring up `get_current_time`, memory, and SQLite behavior. |
| 3. Connect Your Cloud Agent to WhatsApp | 9–12 | Webhook architecture, Meta sandbox, environment settings, and phone-based testing. |
| 4. Polish, Troubleshoot & Claim Your Certificate | 13–16 | End-to-end checks, cloud troubleshooting, a specialized workflow, and portfolio documentation. |

`get_current_time` is written in `tools.py` but deliberately **not connected** in `agent.py`. Lesson 7 has you wire it in (import it, add its schema to `TOOL_SCHEMAS`, and register it in `AVAILABLE_TOOLS`). It reports UTC because cloud servers run on UTC, not your local timezone.

To claim a certificate, sign in to the **Metana learning platform**, pass all 16 lesson checkpoints, and submit your public repository URL. The platform checks repository existence; it does not grade your code or verify repository ownership. Certificate issuing, accounts, and social sharing belong to the learning platform and are not implemented by this Python template.

## Optional local development

Use Python 3.10 or newer:

```bash
git clone https://github.com/YOUR-USERNAME/metana-ai-agent-deployment.git
cd metana-ai-agent-deployment
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
# Windows PowerShell: Copy-Item .env.example .env
# Set LLM_API_KEY in .env before testing Gemini.
uvicorn whatsapp_server:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000`. Keep `.env`, `agent_data.db`, API keys, app secrets, and WhatsApp access tokens out of Git. The included `.gitignore` excludes `.env` and SQLite database files.

## Environment variables

| Variable | Needed for | Notes |
| --- | --- | --- |
| `LLM_API_KEY` | Gemini responses | Read from the environment and sent in the `x-goog-api-key` request header. |
| `LLM_MODEL` | Optional override | Defaults to `gemini-3.8-flash`; confirm model availability for your account. |
| `LLM_FALLBACK_MODEL` | Optional override | Used when the main model is overloaded or unavailable. Defaults to `gemini-3.5-flash-lite`. |
| `WEB_CHAT_PASSWORD` | Browser chat | Required to use the web chat. Empty means `/api/chat` stays locked. |
| `WHATSAPP_TOKEN` | WhatsApp replies | Refresh when the supplied token expires. |
| `WHATSAPP_PHONE_NUMBER_ID` | WhatsApp replies | Copy the sender phone number ID from Meta. |
| `WHATSAPP_API_VERSION` | WhatsApp replies | Defaults to `v26.0`. Override only if Meta API Setup shows a newer version. |
| `VERIFY_TOKEN` | Webhook verification | Must match the value entered in Meta; learning default: `metana_verify_token_123`. |
| `WHATSAPP_APP_SECRET` | Signed webhook validation | When set, incoming webhook signatures are checked. When empty, signature verification is skipped. |
| `PORT` | Render start command | Supplied by the hosting platform. |

## Troubleshooting your cloud AI agent

| Symptom | What to check |
| --- | --- |
| Browser agent says the API key is missing | Set **`LLM_API_KEY`**, not only `GEMINI_API_KEY`, in the service environment. |
| Browser chat says "Web chat is locked" or "Wrong password" | Add `WEB_CHAT_PASSWORD` in Render → Environment, redeploy, and type the same value in the 🔒 box. |
| "Gemini is overloaded right now" | Google’s servers are busy. The fallback model was also busy; wait a minute and retry. |
| Model returns an authentication or quota error | Check the key, account access, model availability, quota, and billing settings in Google AI Studio. |
| First request after inactivity is slow | The free service may be waking from sleep. A wake-up can take about a minute; retry after the service is ready. |
| Tasks disappear after redeployment or idle spin-down | The free service uses ephemeral disk. SQLite is not durable cloud storage in this setup. |
| Browser chat works, but WhatsApp has no reply | Check token expiry, phone number ID, the configured API version, recipient eligibility, and the `messages` subscription. |
| Webhook verification fails | Confirm your service is awake, callback ends in `/webhook`, and verify tokens match. |
| WhatsApp logs show an attempted reply but delivery fails | Inspect the send result/status. An agent-generated reply is not proof Meta delivered a message. |
| The time is a few hours off | It is UTC, the cloud server’s clock. That is expected; Lesson 7 explains how to convert it to your timezone. |

The starter handles webhook messages synchronously. Its duplicate-message set and conversation history are kept only in process memory. Long-running model calls, retries, and restarts can affect message handling. Before expanding beyond a personal learning demo, add proper authentication, durable state, background jobs, and reliable webhook processing.

## Make it your own — and credit the course

Edit `AGENT_NAME` and `SYSTEM_INSTRUCTION` in `config.py` to create a study assistant, habit tracker, or work organizer. Update this README with your own features, example conversation, and deployment details.

Keep this short attribution in your version:

```markdown
## Built with Metana

Built through Metana’s free Personal AI Agent course.
Hands-on AI learning: Python, Gemini, cloud deployment, tools, memory, and WhatsApp.
Explore Metana’s AI courses: https://metana.io
```

Share your project and Metana certificate with `#Metana`, `#AIAgents`, and `#BuildWithMetana`. No course-platform URL is invented here; add the published course URL when it becomes available.
