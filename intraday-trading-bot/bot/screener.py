"""Cross-symbol screener — this is the piece that answers "which one do I
buy," not just "is this one a buy."

Nobody (human or bot) should trade whatever ticker happens to be typed in;
every day-trading guide converges on the same funnel: filter a watchlist
down to names that are actually liquid and actually moving enough to hit a
target intraday, *then* rank what's left by conviction. This mirrors that:
liquidity (average volume) and volatility (average true range as a % of
price) act as hard gates, and only symbols that pass both get scored by the
thinking agent and ranked.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pandas as pd

from .optimizer import load_best_params
from .strategy import StrategyParams
from .thinking_agent import TradePlan, analyze

# A representative, liquid slice of NSE large-caps -- not a recommendation,
# just a reasonable default watchlist to scan if you don't supply your own.
DEFAULT_WATCHLIST = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "LT.NS", "AXISBANK.NS",
]


@dataclass
class ScreenResult:
    symbol: str
    plan: TradePlan | None
    avg_volume: float
    volatility_pct: float
    rank_score: float
    skipped_reason: str | None = None


def screen(
    symbols: list[str],
    data_loader: Callable[[str], pd.DataFrame],
    min_avg_volume: float = 50_000,
    min_volatility_pct: float = 0.15,
    max_volatility_pct: float = 6.0,
    risk_reward: float = 2.0,
) -> list[ScreenResult]:
    """Fetch + filter + score every symbol, return results ranked best-BUY-first.

    `data_loader(symbol)` must return an OHLCV DataFrame (same shape
    fetch_intraday/load_csv return) -- callers choose live or offline data.
    A symbol that errors, is too illiquid, or too quiet/too erratic is kept
    in the results with a `skipped_reason` and pushed to the bottom, so you
    can see why it was excluded instead of it silently vanishing.
    """
    results = []
    for symbol in symbols:
        try:
            df = data_loader(symbol)
        except Exception as exc:  # noqa: BLE001
            results.append(ScreenResult(symbol, None, 0.0, 0.0, -1e9, f"data error: {exc}"))
            continue

        window = df.tail(78)  # roughly one session at 5m bars
        avg_volume = float(window["Volume"].mean())
        volatility_pct = float(((window["High"] - window["Low"]) / window["Close"]).mean() * 100)

        if avg_volume < min_avg_volume:
            results.append(ScreenResult(symbol, None, avg_volume, volatility_pct, -1e9, "too illiquid (low average volume)"))
            continue
        if volatility_pct < min_volatility_pct:
            results.append(ScreenResult(symbol, None, avg_volume, volatility_pct, -1e9, "too quiet -- unlikely to reach a target intraday"))
            continue
        if volatility_pct > max_volatility_pct:
            results.append(ScreenResult(symbol, None, avg_volume, volatility_pct, -1e9, "too erratic -- stops likely to whipsaw"))
            continue

        try:
            params = load_best_params(symbol) or StrategyParams()
            plan = analyze(df, params, risk_reward=risk_reward)
        except Exception as exc:  # noqa: BLE001
            results.append(ScreenResult(symbol, None, avg_volume, volatility_pct, -1e9, f"analysis error: {exc}"))
            continue

        # This bot is long-only: rank BUY candidates by their own conviction,
        # push SELL (avoid/exit signal, not a short entry) and HOLD well below
        # any real BUY so the top of the list is always "what to buy," not
        # "what has the strongest opinion in either direction."
        if plan.action == "BUY":
            rank_score = 100 + plan.score
        elif plan.action == "SELL":
            rank_score = -100 + plan.score
        else:
            rank_score = plan.score * 0.01

        results.append(ScreenResult(symbol, plan, avg_volume, volatility_pct, rank_score))

    results.sort(key=lambda r: r.rank_score, reverse=True)
    return results


def best_buy(results: list[ScreenResult]) -> ScreenResult | None:
    """The single top-ranked actionable BUY, or None if nothing qualifies."""
    for r in results:
        if r.plan is not None and r.plan.action == "BUY":
            return r
    return None
