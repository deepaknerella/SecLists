"""Multi-factor "thinking" decision engine.

Instead of one indicator flipping a switch, this scores several independent
reads on the market the way a discretionary trader would run a checklist —
trend, momentum, momentum-confirmation, participation, cycle timing — then
combines them into a single weighted conviction score and a concrete trade
plan (entry / stop-loss / take-profit / risk:reward), with the reasoning
behind every number shown, not just the verdict.

This is still a technical/statistical read on price action. It is not
financial advice and it cannot guarantee profit — see README.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import indicators as ind
from .strategy import StrategyParams


@dataclass
class FactorReading:
    name: str
    value: str
    score: float   # -1..1, negative = bearish, positive = bullish
    weight: float
    note: str


@dataclass
class TradePlan:
    action: str        # BUY / SELL / HOLD
    confidence: str     # High / Medium / Low
    score: float         # -100..100 composite conviction
    entry: float
    stop_loss: float
    take_profit: float
    risk_reward: float
    factors: list = field(default_factory=list)
    reasoning: list = field(default_factory=list)


def analyze(df: pd.DataFrame, params: StrategyParams = StrategyParams(), risk_reward: float = 2.0) -> TradePlan:
    d = df.copy()
    close = d["Close"]

    d["EMA_fast"] = ind.ema(close, params.ema_fast)
    d["EMA_slow"] = ind.ema(close, params.ema_slow)
    d["RSI"] = ind.rsi(close, params.rsi_length)
    d["VWAP"] = ind.vwap(d)
    d["ATR"] = ind.atr(d, params.atr_length)
    _, _, hist = ind.macd(close)
    d["MACD_hist"] = hist
    k, dline = ind.stochastic(d)
    d["Stoch_K"], d["Stoch_D"] = k, dline

    if len(d) < max(params.ema_slow, params.atr_length) + 2:
        raise ValueError("Not enough bars for a reliable read — fetch more history (--period).")

    last = d.iloc[-1]
    prev = d.iloc[-2]
    price = float(last["Close"])
    factors: list[FactorReading] = []

    # 1. Trend: EMA stack + price position
    ema_fast, ema_slow = float(last["EMA_fast"]), float(last["EMA_slow"])
    if price > ema_fast > ema_slow:
        trend_score, trend_note = 1.0, "Uptrend confirmed: price above both EMAs, fast EMA above slow EMA"
    elif price < ema_fast < ema_slow:
        trend_score, trend_note = -1.0, "Downtrend confirmed: price below both EMAs, fast EMA below slow EMA"
    elif ema_fast > ema_slow:
        trend_score, trend_note = 0.4, "EMAs bullish but price hasn't confirmed above them yet"
    elif ema_fast < ema_slow:
        trend_score, trend_note = -0.4, "EMAs bearish but price hasn't confirmed below them yet"
    else:
        trend_score, trend_note = 0.0, "No clear trend"
    factors.append(FactorReading(
        f"Trend (EMA{params.ema_fast}/{params.ema_slow})",
        f"price {price:.2f} vs EMA{params.ema_fast} {ema_fast:.2f} / EMA{params.ema_slow} {ema_slow:.2f}",
        trend_score, 0.30, trend_note,
    ))

    # 2. Momentum: RSI
    rsi_val = float(last["RSI"])
    momentum_score = float(np.clip((rsi_val - 50) / 30, -1, 1))
    if rsi_val >= 70:
        momentum_note = f"RSI {rsi_val:.1f}: overbought, reversal risk is rising"
    elif rsi_val <= 30:
        momentum_note = f"RSI {rsi_val:.1f}: oversold, bounce potential"
    else:
        momentum_note = f"RSI {rsi_val:.1f}: {'bullish' if rsi_val > 50 else 'bearish'} momentum, not extreme"
    factors.append(FactorReading(f"Momentum (RSI{params.rsi_length})", f"{rsi_val:.1f}", momentum_score, 0.20, momentum_note))

    # 3. Momentum confirmation: MACD histogram direction
    hist_val, hist_prev = float(last["MACD_hist"]), float(prev["MACD_hist"])
    atr_now = float(last["ATR"]) or price * 0.001
    macd_score = float(np.clip(hist_val / atr_now, -1, 1))
    rising = hist_val > hist_prev
    agrees = (hist_val > 0) == (trend_score > 0)
    macd_note = f"MACD histogram {hist_val:+.4f}, {'rising' if rising else 'falling'} — {'confirms' if agrees else 'diverges from'} the trend read"
    factors.append(FactorReading("Momentum confirmation (MACD)", f"{hist_val:+.4f}", macd_score, 0.15, macd_note))

    # 4. Participation: price vs session VWAP
    vwap_val = float(last["VWAP"])
    vwap_dist_pct = (price - vwap_val) / vwap_val * 100
    participation_score = float(np.clip(vwap_dist_pct / 0.5, -1, 1))
    participation_note = f"Price is {vwap_dist_pct:+.2f}% vs session VWAP ({vwap_val:.2f}) — {'buyers' if vwap_dist_pct > 0 else 'sellers'} in control intraday"
    factors.append(FactorReading("Participation (VWAP)", f"{vwap_dist_pct:+.2f}%", participation_score, 0.15, participation_note))

    # 5. Cycle timing: Stochastic oscillator
    k_val, d_val = float(last["Stoch_K"]), float(last["Stoch_D"])
    stoch_score = float(np.clip((k_val - 50) / 50, -1, 1))
    stoch_state = "overbought" if k_val > 80 else "oversold" if k_val < 20 else "neutral"
    stoch_note = f"Stochastic %K {k_val:.1f} / %D {d_val:.1f}: {stoch_state}"
    factors.append(FactorReading("Cycle timing (Stochastic)", f"{k_val:.1f}", stoch_score, 0.10, stoch_note))

    # 6. Volatility regime — not directional, dampens confidence instead
    atr_series = d["ATR"].dropna()
    atr_pct_rank = float((atr_series <= atr_now).mean()) if len(atr_series) else 0.5
    if atr_pct_rank > 0.85:
        vol_note = "Volatility is unusually HIGH vs its own recent history — wider stops, smaller size warranted"
        confidence_mult = 0.75
    elif atr_pct_rank < 0.15:
        vol_note = "Volatility is unusually LOW vs its own recent history — moves may be choppy/false breakouts"
        confidence_mult = 0.85
    else:
        vol_note = "Volatility is in a normal range for this symbol"
        confidence_mult = 1.0

    weighted_score = sum(f.score * f.weight for f in factors) / sum(f.weight for f in factors)
    composite = weighted_score * 100 * confidence_mult

    if composite >= 40:
        action = "BUY"
    elif composite <= -40:
        action = "SELL"
    else:
        action = "HOLD"

    if abs(composite) >= 65:
        confidence = "High"
    elif abs(composite) >= 40:
        confidence = "Medium"
    else:
        confidence = "Low"

    atr_safe = max(atr_now, price * 0.0005)
    if action == "BUY":
        stop_loss = price - params.atr_stop_mult * atr_safe
        take_profit = price + (price - stop_loss) * risk_reward
    elif action == "SELL":
        stop_loss = price + params.atr_stop_mult * atr_safe
        take_profit = price - (stop_loss - price) * risk_reward
    else:
        stop_loss = price - params.atr_stop_mult * atr_safe
        take_profit = price + (price - stop_loss) * risk_reward

    reasoning = [f"{f.name}: {f.note}  [score {f.score:+.2f}, weight {f.weight:.2f}]" for f in factors]
    reasoning.append(vol_note)
    reasoning.append(f"Weighted conviction score: {composite:+.1f}/100 (volatility confidence multiplier {confidence_mult:.2f})")

    return TradePlan(
        action=action,
        confidence=confidence,
        score=round(composite, 1),
        entry=round(price, 4),
        stop_loss=round(stop_loss, 4),
        take_profit=round(take_profit, 4),
        risk_reward=risk_reward,
        factors=factors,
        reasoning=reasoning,
    )
