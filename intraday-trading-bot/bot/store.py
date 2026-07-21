"""Thread-safe JSON-file status store shared between the background watcher
loop and the dashboard's web server (both live in the same process, one
writing, one reading on each HTTP request)."""

from __future__ import annotations

import json
import os
import threading

_LOCK = threading.Lock()

DEFAULT_STATE = {
    "symbol": None,
    "market_open": False,
    "checked_at": None,
    "candles": [],
    "latest": None,
    "history": [],
    "errors": [],
}


class StatusStore:
    def __init__(self, path: str = "configs/live_status.json"):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if not os.path.exists(path):
            self.write(dict(DEFAULT_STATE))

    def read(self) -> dict:
        with _LOCK:
            if not os.path.exists(self.path):
                return dict(DEFAULT_STATE)
            with open(self.path) as f:
                return json.load(f)

    def write(self, data: dict) -> None:
        with _LOCK:
            tmp = f"{self.path}.tmp"
            with open(tmp, "w") as f:
                json.dump(data, f, indent=2, default=str)
            os.replace(tmp, self.path)
