"""Continuous background signal watcher, and the single-tick logic it's
built on (also reused by scripts/generate_status_snapshot.py for the
GitHub Pages static dashboard, so both hosting modes compute identically).

`run_forever` runs the thinking agent on a fixed tick for as long as the
process is alive, auto-pausing outside NSE market hours and resuming when
the market reopens. Every iteration is wrapped in try/except: a bad network
call or a data hiccup gets logged to the status store and the loop ticks on
at the next interval — it never dies, and it never silently skips a check
without recording why. It only ever reads market data and writes a status
file; it never places an order (see `execute` in main.py for that,
deliberately kept separate and gated behind --confirm-live).
"""

from __future__ import annotations

import time as time_module
import traceback
from datetime import datetime

from .data import fetch_intraday
from .market_hours import is_market_open, is_opening_range, now_ist
from .notify import send_telegram
from .optimizer import load_best_params
from .store import StatusStore
from .strategy import StrategyParams
from .thinking_agent import analyze


def compute_tick(
    symbol: str,
    interval: str = "5m",
    period: str = "5d",
    existing: dict | None = None,
    skip_opening_minutes: int = 15,
    notify: bool = False,
) -> dict:
    """Run one thinking-agent check and return an updated status dict,
    merging into `existing` (previous history/state) if given. Raises on
    failure -- callers decide how to handle/log that."""
    existing = existing or {}

    if not is_market_open():
        return {**existing, "symbol": symbol, "market_open": False, "checked_at": now_ist().isoformat()}

    df = fetch_intraday(symbol, interval=interval, period=period)
    params = load_best_params(symbol) or StrategyParams()
    plan = analyze(df, params)

    note = None
    if is_opening_range(minutes=skip_opening_minutes) and plan.action != "HOLD":
        note = (
            f"First {skip_opening_minutes} min of the session — opening-range volatility. "
            "Many experienced traders wait this out before acting on a signal."
        )

    candles = df.tail(150).reset_index()
    candles["Datetime"] = candles["Datetime"].astype(str)

    history = existing.get("history", [])
    last_action = existing.get("_last_action")
    if plan.action != "HOLD" and plan.action != last_action:
        entry = {
            "time": str(df.index[-1]), "action": plan.action, "price": plan.entry,
            "confidence": plan.confidence, "score": plan.score,
        }
        history = (history + [entry])[-100:]
        if notify:
            send_telegram(
                f"[{symbol}] {plan.action} @ {plan.entry} "
                f"(confidence {plan.confidence}, score {plan.score:+.1f}/100)\n"
                f"SL {plan.stop_loss} / TP {plan.take_profit}"
                + (f"\nNote: {note}" if note else "")
            )
    if plan.action != "HOLD":
        last_action = plan.action

    return {
        "symbol": symbol,
        "market_open": True,
        "checked_at": now_ist().isoformat(),
        "candles": candles.to_dict(orient="records"),
        "latest": {
            "action": plan.action,
            "confidence": plan.confidence,
            "score": plan.score,
            "entry": plan.entry,
            "stop_loss": plan.stop_loss,
            "take_profit": plan.take_profit,
            "reasoning": plan.reasoning,
            "note": note,
        },
        "history": history,
        "errors": [],
        "_last_action": last_action,
    }


def run_forever(
    symbol: str,
    interval: str = "5m",
    period: str = "5d",
    poll_seconds: int = 60,
    skip_opening_minutes: int = 15,
    notify: bool = True,
    store: StatusStore = None,
    stop_event=None,
):
    store = store or StatusStore()

    while stop_event is None or not stop_event.is_set():
        try:
            existing = store.read()
            updated = compute_tick(
                symbol, interval=interval, period=period, existing=existing,
                skip_opening_minutes=skip_opening_minutes, notify=notify,
            )
            store.write(updated)
        except Exception as exc:  # noqa: BLE001 -- must never let one bad tick kill the loop
            data = store.read()
            err = f"{datetime.now().isoformat()}: {exc}"
            data["errors"] = (data.get("errors", []) + [err])[-20:]
            store.write(data)
            traceback.print_exc()

        time_module.sleep(poll_seconds if is_market_open() else min(poll_seconds, 60))
