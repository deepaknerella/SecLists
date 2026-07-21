#!/usr/bin/env python3
"""One-shot watchlist scan + snapshot, for a scheduled/manually-triggered
GitHub Action.

Scans a watchlist with bot.screener.screen(), picks the top-ranked BUY (or
the single highest-ranked result if nothing clears the bar) as the
"primary" symbol, and reuses bot.watcher.compute_tick for that symbol's
candles/verdict/reasoning/signal-history continuity -- exactly like the
single-symbol path, just fed by the screener's pick instead of a fixed
--symbol. The full ranked watchlist is added as its own field so the page
can show "why this one and not the others."

Exits 0 even on failure (after recording the error) so a bad run doesn't
fail the whole workflow -- the dashboard just shows the error and the next
triggered run tries again.

    python scripts/generate_status_snapshot.py --symbols RELIANCE.NS,TCS.NS,INFY.NS
    python scripts/generate_status_snapshot.py   # uses the built-in default watchlist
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

from bot.data import fetch_intraday
from bot.screener import DEFAULT_WATCHLIST, best_buy, screen
from bot.watcher import compute_tick

OUTPUT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "data", "status.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", help="Comma-separated tickers (default: built-in NSE large-cap watchlist)")
    parser.add_argument("--interval", default="5m")
    parser.add_argument("--period", default="5d")
    parser.add_argument("--skip-opening-minutes", type=int, default=15, dest="skip_opening_minutes")
    parser.add_argument("--risk-reward", type=float, default=2.0, dest="risk_reward")
    parser.add_argument("--notify", action="store_true", help="Send a Telegram alert on a signal change")
    args = parser.parse_args()

    symbols = [s.strip() for s in args.symbols.split(",")] if args.symbols else DEFAULT_WATCHLIST

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    existing = {}
    if os.path.exists(OUTPUT_PATH):
        with open(OUTPUT_PATH) as f:
            existing = json.load(f)

    try:
        def loader(symbol):
            return fetch_intraday(symbol, interval=args.interval, period=args.period)

        results = screen(symbols, loader, risk_reward=args.risk_reward)
        watchlist = [
            {
                "symbol": r.symbol,
                "action": r.plan.action if r.plan else None,
                "confidence": r.plan.confidence if r.plan else None,
                "score": r.plan.score if r.plan else None,
                "avg_volume": round(r.avg_volume, 0),
                "volatility_pct": round(r.volatility_pct, 2),
                "skipped_reason": r.skipped_reason,
            }
            for r in results
        ]

        top = best_buy(results) or next((r for r in results if r.plan is not None), None)
        if top is None:
            raise ValueError("Every symbol in the watchlist was filtered out (illiquid/too quiet/too erratic).")

        updated = compute_tick(
            top.symbol, interval=args.interval, period=args.period, existing=existing,
            skip_opening_minutes=args.skip_opening_minutes, notify=args.notify,
        )
        updated["watchlist"] = watchlist
        updated["primary_symbol"] = top.symbol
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
