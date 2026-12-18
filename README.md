# Behance Telegram bot

The bot accepts public Behance project links and sends the project's images and
videos to the Telegram chat. Scrapling's browser fetcher renders the page,
scrolls through lazy-loaded content, and extracts the largest available image
URLs. It runs as a Render Docker web service and uses Telegram webhooks, with
`/health` available for Render health checks.

## Deploy to Render

1. Create a new Blueprint from this repository, or create a Docker web service
   using the repository's `Dockerfile`.
2. Set `BOT_TOKEN` to the token from BotFather.
3. Set `WEBHOOK_SECRET` to a secret containing 1-256 letters, digits,
   underscores, or hyphens. Generate one with:

   ```sh
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. Deploy. Render supplies `RENDER_EXTERNAL_URL` and `PORT`; the app registers
   the Telegram webhook automatically and serves the health check at `/health`.

The included Blueprint uses Render's free web-service plan. Free services can
spin down while idle, so the first Telegram update after idle time may be
delayed while Render wakes the service. Use an always-on plan if the bot must
respond without that wake-up delay.

## Run on your own computer (recommended if Behance blocks Render)

Behance serves a "Client Challenge" page (or HTTP 403) to requests coming from
data-center IPs such as Render's, so the bot may work only from a normal home
connection. Polling mode needs no public URL.

**Quick start** (needs Python 3.10+; on Windows tick "Add Python to PATH"):

1. `git clone https://github.com/0xDavidman/behance-bot` (or download the ZIP from GitHub and unzip it).
2. Windows: double-click `run.bat`. macOS/Linux: run `sh run.sh`.
3. Paste the bot token when asked. The first run installs everything (a few minutes).
4. Keep the window open and send a Behance project link to the bot on Telegram.

Manual steps, if you prefer:

```sh
pip install -r requirements.txt
patchright install chromium
BOT_TOKEN=... POLLING=1 python bot.py        # Windows PowerShell: $env:BOT_TOKEN="..."; $env:POLLING="1"; python bot.py
```

Polling removes the Telegram webhook, so suspend the Render service while you
run it locally (otherwise Render re-registers the webhook on its next start).

## Run locally with webhooks

Install the requirements and a Patchright Chromium browser, then set
`BOT_TOKEN`, `WEBHOOK_SECRET`, and `RENDER_EXTERNAL_URL` before starting
`python bot.py`:

```sh
pip install -r requirements.txt
patchright install chromium
```

Telegram needs a public HTTPS URL to deliver webhook updates; for local
development, expose the local service through a secure tunnel and use that
HTTPS URL as `RENDER_EXTERNAL_URL`.
