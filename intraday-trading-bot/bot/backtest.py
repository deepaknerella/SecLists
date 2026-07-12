"""Bar-by-bar backtest engine for the long-only intraday strategy.

Simulates one open position at a time. A trade opens on a BUY signal and
closes on whichever comes first: a SELL signal, the ATR stop-loss, the ATR
take-profit, or end of the trading day (no overnight holds, since this is
an intraday-only bot).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .risk import position_size


@dataclass
class Trade:
    entry_time: pd.Timestamp
    entry_price: float
    shares: int
    exit_time: pd.Timestamp = None
    exit_price: float = None
    exit_reason: str = None

    @property
    def pnl(self) -> float:
        if self.exit_price is None:
            return 0.0
        return (self.exit_price - self.entry_price) * self.shares

    @property
    def return_pct(self) -> float:
        if self.exit_price is None:
            return 0.0
        return (self.exit_price - self.entry_price) / self.entry_price * 100


@dataclass
class BacktestResult:
    trades: list = field(default_factory=list)
    equity_curve: pd.Series = None
    starting_equity: float = 0.0
    ending_equity: float = 0.0

    def summary(self) -> dict:
        closed = [t for t in self.trades if t.exit_price is not None]
        n = len(closed)
        wins = [t for t in closed if t.pnl > 0]
        losses = [t for t in closed if t.pnl <= 0]
        total_pnl = sum(t.pnl for t in closed)
        gross_profit = sum(t.pnl for t in wins)
        gross_loss = abs(sum(t.pnl for t in losses))

        equity = self.equity_curve if self.equity_curve is not None else pd.Series([self.starting_equity])
        running_max = equity.cummax()
        drawdown = (equity - running_max) / running_max
        max_drawdown_pct = drawdown.min() * 100 if len(drawdown) else 0.0

        returns = equity.pct_change().dropna()
        sharpe = 0.0
        if len(returns) > 1 and returns.std() != 0:
            bars_per_year = 252 * 78  # approx 5-min bars in a US trading year
            sharpe = (returns.mean() / returns.std()) * np.sqrt(bars_per_year)

        return {
            "total_trades": n,
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": round(len(wins) / n * 100, 2) if n else 0.0,
            "total_pnl": round(total_pnl, 2),
            "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss else float("inf") if gross_profit else 0.0,
            "avg_win": round(np.mean([t.pnl for t in wins]), 2) if wins else 0.0,
            "avg_loss": round(np.mean([t.pnl for t in losses]), 2) if losses else 0.0,
            "starting_equity": round(self.starting_equity, 2),
            "ending_equity": round(self.ending_equity, 2),
            "total_return_pct": round((self.ending_equity / self.starting_equity - 1) * 100, 2) if self.starting_equity else 0.0,
            "max_drawdown_pct": round(max_drawdown_pct, 2),
            "sharpe_ratio_annualized": round(sharpe, 2),
        }


def run_backtest(
    df_with_signals: pd.DataFrame,
    starting_equity: float = 10_000.0,
    risk_per_trade_pct: float = 1.0,
    commission_per_trade: float = 0.0,
) -> BacktestResult:
    equity = starting_equity
    equity_points = []
    trades: list[Trade] = []
    open_trade: Trade | None = None

    days = df_with_signals.index.normalize()

    for i, (ts, row) in enumerate(df_with_signals.iterrows()):
        price = row["Close"]
        is_last_bar_of_day = (i == len(df_with_signals) - 1) or (days[i] != days[i + 1])

        if open_trade is not None:
            stop = row["StopLoss"]
            target = row["TakeProfit"]
            exit_price = None
            reason = None

            if row["Low"] <= stop:
                exit_price, reason = stop, "stop_loss"
            elif row["High"] >= target:
                exit_price, reason = target, "take_profit"
            elif row["Signal"] == "SELL":
                exit_price, reason = price, "signal"
            elif is_last_bar_of_day:
                exit_price, reason = price, "end_of_day"

            if exit_price is not None:
                open_trade.exit_time = ts
                open_trade.exit_price = exit_price
                open_trade.exit_reason = reason
                equity += open_trade.pnl - commission_per_trade
                trades.append(open_trade)
                open_trade = None

        elif row["Signal"] == "BUY" and not is_last_bar_of_day:
            shares = position_size(equity, price, row["StopLoss"], risk_per_trade_pct)
            if shares > 0:
                open_trade = Trade(entry_time=ts, entry_price=price, shares=shares)
                equity -= commission_per_trade

        equity_points.append((ts, equity))

    equity_curve = pd.Series(dict(equity_points))
    return BacktestResult(
        trades=trades,
        equity_curve=equity_curve,
        starting_equity=starting_equity,
        ending_equity=equity,
    )
