# Obbo256 Bot

A standalone Python Telegram AI assistant for **@Obbo256_bot**.

## Features

- `/start`, `/help`, `/about`, and `/cancel` commands
- Inline menu with Ask AI, Help, and About
- Configurable OpenAI-compatible chat-completions endpoint
- Credentials supplied through environment variables (never committed)
- No REDWAP NEWS integration

## Requirements

- Python 3.10+
- A Telegram bot token from BotFather
- An API key for an OpenAI-compatible AI service

## Run locally

1. Create and activate a virtual environment.
2. Install dependencies: `pip install -r requirements.txt`
3. Set these environment variables:

   - `TELEGRAM_BOT_TOKEN` — token issued for your Telegram bot
   - `AI_API_KEY` — key from your chosen AI provider
   - `AI_BASE_URL` — optional; defaults to `https://api.openai.com/v1`
   - `AI_MODEL` — optional; defaults to `gpt-4o-mini`

4. Start the bot: `python main.py`

Do not paste tokens or API keys into source files, commits, screenshots, or public chats. Add them only as private environment secrets in your hosting provider.

## Deployment

Deploy as a **worker/background process**, not a static website. Use the start command:

```bash
python main.py
```

Add the environment variables listed above in the host's secret/environment settings. Keep the worker running continuously.

## Security notes

- The repository contains no real credentials.
- Do not enable verbose HTTP request logging.
- If a token is ever exposed, revoke it through BotFather and create a replacement.
