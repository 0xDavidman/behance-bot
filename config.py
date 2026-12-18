import os

BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
RENDER_EXTERNAL_URL = os.getenv("RENDER_EXTERNAL_URL")
PORT = int(os.getenv("PORT", "10000"))
# POLLING=1 runs the bot with long polling (no public URL needed), e.g. on a PC.
POLLING = os.getenv("POLLING") == "1"
