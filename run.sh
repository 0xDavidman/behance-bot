#!/usr/bin/env sh
# macOS / Linux launcher: installs everything on first run, then starts the bot
# in polling mode (no Render, no public URL needed).
set -e
cd "$(dirname "$0")"

[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate

if [ ! -f .venv/.installed ]; then
    echo "Installing requirements - this takes a few minutes the first time..."
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    patchright install chromium
    touch .venv/.installed
fi

if [ -z "$BOT_TOKEN" ]; then
    printf "Paste the BOT_TOKEN from BotFather and press Enter: "
    read -r BOT_TOKEN
    export BOT_TOKEN
fi

echo "Bot is starting. Leave this window open while you use it. Press Ctrl+C to stop."
POLLING=1 python bot.py
