# Intraday Trading Bot

A self-contained Python tool that:

- Pulls intraday OHLCV bars for a stock/crypto/forex ticker (via [yfinance](https://pypi.org/project/yfinance/)) or loads them from a local CSV.
- Generates **BUY / SELL / HOLD** signals from an EMA crossover + RSI + VWAP rule set, with ATR-based stop-loss and take-profit levels.
- **Backtests** the strategy over historical bars and reports win rate, P&L, drawdown, Sharpe ratio, and a full trade log.
- Suggests position size per trade based on a fixed percent-of-equity risk rule.

## ⚠️ Disclaimer

This is a rules-based technical-analysis tool, **not financial advice, and it does not guarantee profits**. Backtested results do not predict future performance — markets change, past patterns break down, and live trading has slippage/fees/latency a backtest can't fully capture. Only trade with money you can afford to lose, and validate any strategy extensively (including paper trading) before risking real capital.

## Setup

```bash
cd intraday-trading-bot
pip install -r requirements.txt
```

## Usage

### 1. Get a live-ish signal for a symbol

```bash
python main.py signal --symbol AAPL --interval 5m --period 5d
```

Output includes the current signal (BUY/SELL/HOLD), RSI, VWAP, EMA values, and suggested stop-loss / take-profit prices for the most recent bar, plus the last 10 BUY/SELL flips.

`--interval` can be `1m`, `5m`, `15m`, `30m`, or `60m`. Yahoo Finance limits how far back intraday data goes: `1m` bars only go back ~7 days, other intraday intervals go back up to ~60 days.

### 2. Backtest the strategy

```bash
python main.py backtest --symbol AAPL --interval 5m --period 1mo \
    --equity 10000 --risk-pct 1 --trades --plot equity_curve.png
```

- `--equity` — starting account size for the simulation.
- `--risk-pct` — percent of equity risked per trade (position size is sized so a stop-loss hit loses about this much).
- `--commission` — flat round-trip commission per trade, if you want to model fees.
- `--trades` — print the full trade-by-trade log.
- `--plot FILE.png` — save an equity curve chart.

### 3. Backtest against your own data (no internet needed)

```bash
python main.py backtest --csv data/SAMPLE_5m.csv --trades --plot equity_curve.png
```

CSV must have columns `Datetime, Open, High, Low, Close, Volume` (case-insensitive). A synthetic sample file is included at `data/SAMPLE_5m.csv` so you can try the bot with zero network access.

## How the strategy works

Long-only, intraday (no overnight holds):

- **BUY** when the fast EMA (9) crosses above the slow EMA (21), price is above session VWAP (bullish intraday bias), and RSI(14) isn't already overbought.
- **SELL / exit** when the fast EMA crosses back below the slow EMA, RSI turns overbought (≥70), or price falls back below VWAP.
- Every trade gets an **ATR-based stop-loss** (entry − 1.5×ATR) and **take-profit** (entry + 2.5×ATR); whichever is hit first closes the trade. Any position still open at the last bar of the trading day is force-closed (this bot doesn't hold overnight).

All parameters (EMA lengths, RSI thresholds, ATR multipliers) live in `bot/strategy.py::StrategyParams` — tune them and re-run the backtest to see the effect.

## Project layout

```
intraday-trading-bot/
├── main.py              # CLI entry point (signal / backtest commands)
├── requirements.txt
├── data/
│   └── SAMPLE_5m.csv     # synthetic offline sample data
└── bot/
    ├── data.py           # yfinance download + CSV loader
    ├── indicators.py     # SMA, EMA, RSI, MACD, ATR, Bollinger Bands, VWAP
    ├── strategy.py        # signal generation rules
    ├── risk.py           # position sizing
    └── backtest.py       # bar-by-bar backtest engine + performance metrics
```

## Extending it

- Swap/add indicators in `bot/indicators.py` (MACD and Bollinger Bands are already implemented but not wired into the default strategy).
- Add a short-selling leg to `bot/strategy.py` / `bot/backtest.py` for long+short trading.
- Wire `bot/data.py` to a broker's real-time API (e.g., Alpaca, Interactive Brokers) to move from "recent-bar signals" to true live streaming.
- Add walk-forward or multi-symbol backtesting by looping `run_backtest()` over a list of tickers/date ranges.
