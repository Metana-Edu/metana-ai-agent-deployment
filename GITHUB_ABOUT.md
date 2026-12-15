# GitHub repository settings

**Recommended repository name**

`metana-ai-agent-deployment`

**About description**

Build and deploy a personal AI agent with Metana’s free AI learning course. Python, FastAPI, Google Gemini, SQLite, Render and WhatsApp — a hands-on starter for AI courses, tool calling, memory and cloud deployment.

**Website**

https://metana.io

Replace this with the actual public course URL after launch if you want the repository to point directly to enrollment.

**Suggested topics**

```text
metana ai ai-learning ai-courses ai-agent ai-agents agentic-ai python fastapi gemini google-gemini whatsapp whatsapp-cloud-api render cloud-deployment tool-calling function-calling sqlite learning-by-building
```

The README uses these phrases in context. Avoid repeating keywords in unrelated sections or promising search rankings.

## Rename handoff

1. Rename the repository to `metana-ai-agent-deployment` in GitHub Settings.
2. Update local clones after the rename:

   ```bash
   git remote set-url origin https://github.com/Metana-Edu/metana-ai-agent-deployment.git
   ```

3. Confirm the repository is **public** (not internal or private) and marked as a **Template repository** (Settings → General → Template repository).
4. Update the course's template link from `https://github.com/AaronJE45/personal-agent-cloud` to `https://github.com/Metana-Edu/metana-ai-agent-deployment` once the repository is public. The curriculum deliberately keeps the current working template URL until then.
5. Check the connected Render service still follows the intended repository and branch. Confirm auto-deploy settings rather than assuming every commit will deploy.

GitHub documents redirects for renamed repositories, but recommends updating clone remotes. Do not create a different repository at the old name if you want to keep the old URL redirect working.

Reference: https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository
