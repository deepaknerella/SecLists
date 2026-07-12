"""Parameter optimizer: backtest many strategy variants on a symbol's own
history and keep the ones that actually performed best, instead of guessing
one fixed set of indicator settings.

This is what "thinking like a trader who's built 100+ bots" looks like in
code — a disciplined sweep + ranking, not a claim. Past performance on this
data still doesn't guarantee future results; see README.md.
"""

from __future__ import annotations

import itertools
import json
import os
from dataclasses import asdict

import pandas as pd

from .backtest import run_backtest
from .strategy import StrategyParams, generate_signals

DEFAULT_GRID = {
    "ema_fast": [5, 8, 9, 12],
    "ema_slow": [21, 26, 34, 50],
    "rsi_length": [7, 14, 21],
    "atr_stop_mult": [1.0, 1.5, 2.0],
    "atr_target_mult": [2.0, 2.5, 3.0],
}


def _score(summary: dict) -> float:
    pf = summary["profit_factor"]
    pf = 5.0 if pf == float("inf") else min(pf, 5.0)
    sharpe = summary["sharpe_ratio_annualized"]
    win_rate = summary["win_rate_pct"] / 100
    return sharpe * 0.5 + pf * 0.3 + win_rate * 10 * 0.2


def grid_search(
    df: pd.DataFrame,
    grid: dict | None = None,
    starting_equity: float = 10_000.0,
    risk_per_trade_pct: float = 1.0,
    min_trades: int = 5,
    top_n: int = 5,
):
    """Backtest every valid combination in `grid` and return the top_n ranked
    by a composite Sharpe/profit-factor/win-rate score, plus the total
    combination count actually tested."""
    grid = grid or DEFAULT_GRID
    keys = list(grid.keys())
    combos = list(itertools.product(*[grid[k] for k in keys]))

    leaderboard = []
    tested = 0
    for combo in combos:
        kwargs = dict(zip(keys, combo))
        if kwargs.get("ema_fast", 0) >= kwargs.get("ema_slow", 1):
            continue
        tested += 1
        params = StrategyParams(**kwargs)
        signals = generate_signals(df, params)
        result = run_backtest(signals, starting_equity=starting_equity, risk_per_trade_pct=risk_per_trade_pct)
        summary = result.summary()
        if summary["total_trades"] < min_trades:
            continue
        leaderboard.append((round(_score(summary), 4), params, summary))

    leaderboard.sort(key=lambda x: x[0], reverse=True)
    return leaderboard[:top_n], tested


def save_best_params(symbol: str, params: StrategyParams, path: str = "configs") -> str:
    os.makedirs(path, exist_ok=True)
    fname = os.path.join(path, f"{symbol.replace('/', '_')}.json")
    with open(fname, "w") as f:
        json.dump(asdict(params), f, indent=2)
    return fname


def load_best_params(symbol: str | None, path: str = "configs") -> StrategyParams | None:
    if not symbol:
        return None
    fname = os.path.join(path, f"{symbol.replace('/', '_')}.json")
    if not os.path.exists(fname):
        return None
    with open(fname) as f:
        data = json.load(f)
    return StrategyParams(**data)
