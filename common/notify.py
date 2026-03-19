from __future__ import annotations
import os
import requests
from datetime import datetime, timezone

_LAST_SENT: dict[str, float] = {}

def _utc_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def send_telegram(message: str, key: str | None = None, min_seconds: int = 60) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return

    if key:
        import time
        now = time.time()
        last = _LAST_SENT.get(key, 0.0)
        if now - last < min_seconds:
            return
        _LAST_SENT[key] = now

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    text = f"[TB1] {_utc_ts()}\n{message}"
    try:
        requests.post(url, data={"chat_id": chat_id, "text": text}, timeout=10)
    except Exception:
        pass
