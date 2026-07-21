"""Signal generation: EMA crossover + RSI filter + VWAP intraday bias + ATR
for volatility-based stop-loss / take-profit levels.

This is a simple, transparent rule set, not a magic profit machine. Trading
involves real risk of loss; see README.md for a full disclaimer.
"""

from dataclasses import dataclass

import pandas as pd

from . import indicators as ind


@dataclass
class StrategyParams:
    ema_fast: int = 9
    ema_slow: int = 21
    rsi_length: int = 14
    rsi_overbought: float = 70.0
    rsi_oversold: float = 30.0
    atr_length: int = 14
    atr_stop_mult: float = 1.5   # stop-loss = entry - atr_stop_mult * ATR
    atr_target_mult: float = 2.5  # take-profit = entry + atr_target_mult * ATR


def generate_signals(df: pd.DataFrame, params: StrategyParams = StrategyParams()) -> pd.DataFrame:
    """Return a copy of df with indicator columns and a `Signal` column:
    'BUY', 'SELL' (exit long), or 'HOLD'.

    Long-only intraday logic:
      BUY  when EMA(fast) crosses above EMA(slow), price is above VWAP
           (bullish intraday bias), and RSI is not already overbought.
      SELL when EMA(fast) crosses below EMA(slow), or RSI turns overbought,
           or price falls back below VWAP.
    """
    out = df.copy()
    close = out["Close"]

    out["EMA_fast"] = ind.ema(close, params.ema_fast)
    out["EMA_slow"] = ind.ema(close, params.ema_slow)
    out["RSI"] = ind.rsi(close, params.rsi_length)
    out["VWAP"] = ind.vwap(out)
    out["ATR"] = ind.atr(out, params.atr_length)

    ema_diff = out["EMA_fast"] - out["EMA_slow"]
    cross_up = (ema_diff > 0) & (ema_diff.shift(1) <= 0)
    cross_down = (ema_diff < 0) & (ema_diff.shift(1) >= 0)

    bullish_bias = close > out["VWAP"]
    not_overbought = out["RSI"] < params.rsi_overbought
    overbought = out["RSI"] >= params.rsi_overbought
    below_vwap = close < out["VWAP"]

    buy = cross_up & bullish_bias & not_overbought
    sell = cross_down | overbought | (below_vwap & cross_down)

    signal = pd.Series("HOLD", index=out.index)
    signal[buy] = "BUY"
    signal[sell & ~buy] = "SELL"
    out["Signal"] = signal

    out["StopLoss"] = close - params.atr_stop_mult * out["ATR"]
    out["TakeProfit"] = close + params.atr_target_mult * out["ATR"]

    return out


def latest_signal(df_with_signals: pd.DataFrame) -> dict:
    """Summarize the most recent bar's signal for a human-readable read-out."""
    last = df_with_signals.iloc[-1]
    return {
        "time": df_with_signals.index[-1],
        "price": round(float(last["Close"]), 4),
        "signal": last["Signal"],
        "rsi": round(float(last["RSI"]), 2),
        "vwap": round(float(last["VWAP"]), 4),
        "ema_fast": round(float(last["EMA_fast"]), 4),
        "ema_slow": round(float(last["EMA_slow"]), 4),
        "suggested_stop_loss": round(float(last["StopLoss"]), 4),
        "suggested_take_profit": round(float(last["TakeProfit"]), 4),
    }
