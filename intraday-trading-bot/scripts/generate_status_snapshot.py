#!/usr/bin/env python3
"""One-shot version of the watcher tick, for a scheduled GitHub Action.

Reads docs/data/status.json (if it exists, to keep signal history
continuous across runs), computes one thinking-agent tick, and writes it
back. Exits 0 even on failure (after recording the error) so a bad tick
doesn't fail the whole workflow -- the dashboard will just show the error
and the next scheduled run tries again.

    python scripts/generate_status_snapshot.py --symbol RELIANCE.NS --interval 5m
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()

from bot.watcher import compute_tick

OUTPUT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "data", "status.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--interval", default="5m")
    parser.add_argument("--period", default="5d")
    parser.add_argument("--skip-opening-minutes", type=int, default=15, dest="skip_opening_minutes")
    parser.add_argument("--notify", action="store_true", help="Send a Telegram alert on a signal change")
    args = parser.parse_args()

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    existing = {}
    if os.path.exists(OUTPUT_PATH):
        with open(OUTPUT_PATH) as f:
            existing = json.load(f)

    try:
        updated = compute_tick(
            args.symbol, interval=args.interval, period=args.period, existing=existing,
            skip_opening_minutes=args.skip_opening_minutes, notify=args.notify,
        )
    except Exception as exc:  # noqa: BLE001
        err = f"{datetime.now().isoformat()}: {exc}"
        existing["errors"] = (existing.get("errors", []) + [err])[-20:]
        updated = existing
        traceback.print_exc()

    with open(OUTPUT_PATH, "w") as f:
        json.dump(updated, f, indent=2, default=str)
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
