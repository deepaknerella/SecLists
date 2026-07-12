# Intraday Trading Bot

A self-contained Python tool that:

- Pulls intraday OHLCV bars for a stock (Indian tickers like `RELIANCE.NS`, `TCS.NS`, `NIFTYBEES.NS` work via Yahoo Finance's `.NS`/`.BO` suffixes, as do US tickers, crypto, etc.) via [yfinance](https://pypi.org/project/yfinance/), or loads them from a local CSV.
- Generates **BUY / SELL / HOLD** signals two ways: a simple EMA/RSI/VWAP rule set (`signal`), and a multi-factor **thinking agent** (`think`) that scores trend, momentum, momentum-confirmation, participation, and cycle-timing independently — like a trader running a checklist — and combines them into one weighted verdict with full reasoning shown.
- **Optimizes**: sweeps hundreds of parameter combinations against a symbol's own history and keeps the ones that actually backtested best (`optimize`), instead of guessing one fixed setting.
- **Backtests** any strategy configuration and reports win rate, P&L, drawdown, Sharpe ratio, and a full trade log.
- **Executes**: turns a thinking-agent verdict into an order — by default against a built-in paper broker (fake money, real prices), or against a real Indian broker (Zerodha/Upstox) once you've configured API credentials.

## ⚠️ Disclaimer

This is a rules-based technical-analysis tool, **not financial advice, and it does not guarantee profits**. Backtested results do not predict future performance — markets change, past patterns break down, and live trading has slippage/fees/latency a backtest can't fully capture. Only trade with money you can afford to lose. Start on the paper broker, review the thinking agent's reasoning for a while, and only connect a real account once you trust the process.

## Setup

```bash
cd intraday-trading-bot
pip install -r requirements.txt
cp .env.example .env   # only needed if you'll connect a real broker
```

## Usage

### 1. Simple signal

```bash
python main.py signal --symbol RELIANCE.NS --interval 5m --period 5d
```

EMA(9/21) crossover + RSI + VWAP → BUY/SELL/HOLD for the latest bar, plus the last 10 flips.

### 2. Thinking agent — the "trader's checklist" verdict

```bash
python main.py think --symbol RELIANCE.NS --interval 5m --period 5d
```

Scores five independent factors and prints its reasoning before giving one verdict:

| Factor | What it reads | Weight |
|---|---|---|
| Trend | Price vs EMA(fast)/EMA(slow) stack | 0.30 |
| Momentum | RSI level | 0.20 |
| Momentum confirmation | MACD histogram direction vs trend | 0.15 |
| Participation | Price vs session VWAP | 0.15 |
| Cycle timing | Stochastic %K/%D | 0.10 |
| Volatility regime | ATR percentile — dampens confidence, doesn't set direction | multiplier |

The weighted score (-100..+100) becomes **BUY** (≥+40), **SELL** (≤-40), or **HOLD**, with a confidence label (Low/Medium/High) and a concrete trade plan: entry, ATR-based stop-loss, take-profit at your target risk:reward (`--risk-reward`, default 1:2).

### 3. Optimize — test many parameter sets, keep what actually works

```bash
python main.py optimize --symbol RELIANCE.NS --interval 5m --period 1mo
```

Backtests hundreds of EMA/RSI/ATR combinations on that symbol's own recent history, ranks them by a Sharpe/profit-factor/win-rate score, prints the top 5, and **saves the best one** to `configs/RELIANCE.NS.json`. From then on, `think`, `backtest`, and `execute` automatically use those tuned params for that symbol instead of the defaults. Re-run periodically — markets change regime, so what worked last month may not work this month.

### 4. Backtest

```bash
python main.py backtest --symbol RELIANCE.NS --interval 5m --period 1mo \
    --equity 10000 --risk-pct 1 --trades --plot equity_curve.png
```

- `--equity` — starting account size for the simulation.
- `--risk-pct` — percent of equity risked per trade (position size sized so a stop-loss hit loses about this much).
- `--commission` — flat round-trip commission per trade.
- `--trades` — full trade-by-trade log. `--plot FILE.png` — equity curve chart.

### 5. Execute — turn a verdict into an order

```bash
# Paper trading (default) — fake money, real prices, no credentials needed
python main.py execute --symbol RELIANCE.NS --interval 5m --equity 100000 --risk-pct 1

# Real broker — requires .env credentials AND --confirm-live
python main.py execute --symbol RELIANCE.NS --broker zerodha --confirm-live
```

Runs the thinking agent; if the verdict is BUY/SELL with Medium+ confidence, sizes a position by `--risk-pct` (or `--qty` to force a size) and places the order. **Any broker other than `paper` refuses to place an order unless you pass `--confirm-live`** — a deliberate speed bump against accidentally trading real money. The bot does not place bracket/stop-loss/target orders on the broker automatically — it prints the suggested levels for you to manage.

### 6. Work offline (no network / no broker)

```bash
python main.py backtest --csv data/SAMPLE_5m.csv --trades --plot equity_curve.png
python main.py think    --csv data/SAMPLE_5m.csv
```

CSV must have columns `Datetime, Open, High, Low, Close, Volume`. A synthetic sample file ships at `data/SAMPLE_5m.csv`.

## Connecting a real Indian broker

Supported: **Zerodha (Kite Connect)** and **Upstox**, both via their official REST APIs.

**Never paste your broker account password, PIN, or TOTP anywhere in this tool or in chat.** Both brokers' algo-trading APIs are built specifically so you never hand over your login — you register a developer app, complete a one-time browser login/OAuth flow they control, and get back an `api_key`/`access_token` pair. That's the *only* thing this bot ever touches:

1. **Zerodha**: register an app at [developers.kite.trade](https://developers.kite.trade), complete the Kite Connect login flow, and put the resulting `KITE_API_KEY` and `KITE_ACCESS_TOKEN` in your local `.env` (copy `.env.example` first — `.env` is gitignored and never committed).
2. **Upstox**: register an app at [developer.upstox.com](https://developer.upstox.com), complete the OAuth flow, and put the resulting `UPSTOX_ACCESS_TOKEN` in `.env`.
3. Access tokens from both brokers expire daily — you'll regenerate them each trading day through their login flow, not by editing this bot.

Kite/Upstox access tokens are bearer credentials for your trading account — treat `.env` like a password file (local only, never shared, never committed, never pasted into a chat window).

## How the base strategy and thinking agent work

Long-only, intraday (no overnight holds):

- **Base rule set (`signal`/`backtest`)**: BUY when the fast EMA crosses above the slow EMA, price is above session VWAP, and RSI isn't already overbought. SELL when the fast EMA crosses back below the slow EMA, RSI turns overbought, or price falls back below VWAP.
- **Thinking agent (`think`/`execute`)**: doesn't wait for a single crossover — it scores trend/momentum/confirmation/participation/timing every time you ask, and only calls BUY/SELL when the weighted evidence clears a confidence bar. See the factor table above.
- Every trade gets an **ATR-based stop-loss** and a take-profit sized to your target risk:reward. In the backtester, whichever is hit first closes the trade; any position still open at the last bar of the day is force-closed (no overnight holds).

Tune the base rule set's parameters in `bot/strategy.py::StrategyParams`, or just run `optimize` to have the bot find good parameters for a specific symbol itself.

## Project layout

```
intraday-trading-bot/
├── main.py                 # CLI: signal / think / optimize / backtest / execute
├── requirements.txt
├── .env.example             # broker credential variable names (copy to .env, never commit .env)
├── data/
│   └── SAMPLE_5m.csv        # synthetic offline sample data
├── configs/                 # gitignored: saved tuned params + paper-broker state (created at runtime)
└── bot/
    ├── data.py              # yfinance download + CSV loader
    ├── indicators.py        # SMA, EMA, RSI, MACD, ATR, Bollinger Bands, VWAP, Stochastic, OBV
    ├── strategy.py           # base rule-set signal generation
    ├── thinking_agent.py     # multi-factor scoring engine + trade plan + reasoning trace
    ├── optimizer.py          # parameter grid search / leaderboard / save-load tuned params
    ├── risk.py               # position sizing by % equity risked
    ├── backtest.py           # bar-by-bar backtest engine + performance metrics
    └── broker/
        ├── base.py           # Broker interface
        ├── paper.py          # default: simulated broker, no credentials
        ├── zerodha.py        # Kite Connect REST integration (api_key + access_token only)
        ├── upstox.py         # Upstox v2 REST integration (access_token only)
        └── factory.py        # get_broker("paper"|"zerodha"|"upstox")
```

## Extending it

- Add a short-selling leg to `bot/strategy.py` / `bot/thinking_agent.py` / `bot/backtest.py` for long+short trading.
- Add bracket/GTT stop-loss and take-profit order placement in `bot/broker/zerodha.py` / `upstox.py` so `execute` manages exits automatically instead of just suggesting levels.
- Add walk-forward re-optimization (re-run `optimize` on a rolling window) instead of a one-off parameter sweep.
- Loop `execute`/`think` over a watchlist and only alert/trade on the highest-conviction symbol.
