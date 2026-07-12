"""Optional push notifications on signal changes, via a Telegram bot.

Fully optional — if TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID aren't set,
send_telegram() just returns False and the caller carries on. Never raises,
so a notification failure (bad token, no network) can never take down the
watcher loop.

Setup: message @BotFather on Telegram to create a bot and get a token,
message your new bot once, then fetch https://api.telegram.org/bot<token>/getUpdates
to read your chat_id. Put both in your local .env.
"""

from __future__ import annotations

import os

import requests


def send_telegram(message: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message},
            timeout=10,
        )
        r.raise_for_status()
        return True
    except Exception:
        return False
