# Intraday Trading Bot

A self-contained Python tool that:

- Pulls intraday OHLCV bars for a stock (Indian tickers like `RELIANCE.NS`, `TCS.NS`, `NIFTYBEES.NS` work via Yahoo Finance's `.NS`/`.BO` suffixes, as do US tickers, crypto, etc.) via [yfinance](https://pypi.org/project/yfinance/), or loads them from a local CSV.
- Generates **BUY / SELL / HOLD** signals two ways: a simple EMA/RSI/VWAP rule set (`signal`), and a multi-factor **thinking agent** (`think`) that scores trend, momentum, momentum-confirmation, participation, and cycle-timing independently — like a trader running a checklist — and combines them into one weighted verdict with full reasoning shown.
- **Optimizes**: sweeps hundreds of parameter combinations against a symbol's own history and keeps the ones that actually backtested best (`optimize`), instead of guessing one fixed setting.
- **Backtests** any strategy configuration and reports win rate, P&L, drawdown, Sharpe ratio, and a full trade log.
- **Executes**: turns a thinking-agent verdict into an order — by default against a built-in paper broker (fake money, real prices), or against a real Indian broker (Zerodha/Upstox) once you've configured API credentials.
- **Watches continuously**: a background loop (`watch`, or the web dashboard below) that re-runs the thinking agent on a fixed tick for as long as it's running, auto-pausing outside NSE market hours and resuming when the market reopens, and never dies on a bad tick — errors get logged and it ticks on. It's built into two things you can actually run: a live local dashboard, and a GitHub Pages/Actions static dashboard that needs no server of your own.
- **Screens a watchlist** (`scan`): the answer to "which one do I actually buy" — filters candidates by liquidity and volatility first (the same gate every day-trading screener guide uses), then ranks what's left by the thinking agent's conviction score, and reports the single top BUY with its full reasoning. See [How the bot decides what to trade](#how-the-bot-decides-what-to-trade) below.

## ⚠️ Disclaimer, read before use

This is a rules-based technical-analysis tool. It reads price/volume patterns; it does not read "the whole internet," it has no special insight into where a stock is headed, and **no bot — this one included — can guarantee profits.** Backtested results do not predict future performance. Live trading adds slippage, fees, and latency a backtest can't fully capture. Only trade money you can afford to lose. Start on the paper broker, sit with the thinking agent's reasoning for a while, and only connect a real account once you trust the process. The risk-management defaults here (1% risk/trade, ATR-based stops, an opening-range caution filter) reflect widely-cited day-trading practice — see [sources](#risk-management-sources-consulted) at the bottom — not a proprietary edge.

## Watch it live

Two ways to get a URL you can actually watch, in order of how "always on" they are:

### Option A — self-hosted dashboard (real-time, needs a host you keep running)

```bash
pip install -r requirements.txt
python webapp/app.py --symbol RELIANCE.NS --interval 5m --poll-seconds 60
# open http://127.0.0.1:5000
```

This starts a background thread running the watcher loop and a Flask server showing a live candlestick chart with BUY/SELL markers, the current verdict + full reasoning, and a signal history table — polling itself every 5 seconds. **This process has to stay running for the dashboard to stay live** — a laptop that sleeps, or a terminal you close, stops it. For real 24/7:

- Run it in Docker: `docker build -t intraday-bot . && docker run -d -p 5000:5000 -e SYMBOL=RELIANCE.NS intraday-bot`
- Deploy that image to any always-on host (a small VPS, a free-tier PaaS like Render/Railway/Fly.io, a Raspberry Pi at home, etc.) — I can't provision or pay for one of these on your behalf, but the Dockerfile is ready for whichever you pick.
- Run it under `systemd`/`pm2`/`tmux` if you're keeping it on your own always-on machine.

### Option B — GitHub Pages + Actions (no server to run, updates every ~15 min, not real-time)

`.github/workflows/intraday-signal.yml` (repo root) is a scheduled GitHub Action that runs during NSE hours, computes one signal tick, and commits the result to `intraday-trading-bot/docs/data/status.json`. `intraday-trading-bot/docs/index.html` is a static copy of the same dashboard that reads that file. Enable it:

1. **Merge this branch to your default branch.** GitHub only fires `schedule:` triggers for workflow files that live on the default branch — until then you can only run it manually via the "Run workflow" button in the Actions tab.
2. In repo Settings → Pages, set Source = "Deploy from a branch," branch = your default branch, folder = `/intraday-trading-bot/docs` (or move/symlink `docs/` to repo root if your Pages setup expects that). Your dashboard URL will be `https://<you>.github.io/<repo>/`.
3. **Private-repo caveat**: GitHub Pages only serves privately on GitHub Pro/Team/Enterprise plans — on the Free plan, Pages is public even if the repo is private. This dashboard only ever shows price/indicator data (no credentials, no account info), so making just this snapshot public is usually fine even if the rest of the repo stays private — but that's your call, not mine to make for you.
4. **Actions minutes**: private repos get a monthly free-minutes budget; the default `*/15` schedule uses roughly 100-150 minutes/month, comfortably inside it. Public repos have unlimited Actions minutes.
5. Optional: set `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` as repo Actions secrets to get a push notification every time the signal flips (see below) — without needing to watch any dashboard at all.

### Push notifications instead of/alongside a dashboard

Both `watch` and the web dashboard's background loop send a Telegram message the moment the signal changes, if `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` are set (`.env` locally, or repo secrets for the Actions route). See `.env.example` for how to get them from @BotFather. This is silent and free if unset — nothing breaks, you just don't get pinged.

## How the bot decides what to trade

Nothing in this repo picks a stock out of thin air, and no part of it should be trusted to. `signal`/`think`/`execute`/`watch` all require *you* to name the symbol — that's deliberate: you decide the universe you're willing to trade, the bot only decides timing within that universe. `scan` is the piece that helps narrow "which one" when you're not sure, and it follows the same funnel every day-trading screener guide converges on ([Tickeron](https://tickeron.com/trading-investing-101/what-are-the-guidelines-to-follow-when-selecting-stocks-for-intraday-trading/), [TradingSim](https://www.tradingsim.com/blog/how-to-find-the-best-stocks-for-day-trading)):

1. **Liquidity gate** — average volume below `--min-avg-volume`-equivalent (defaults to 50k shares over the lookback window) is dropped. Illiquid names have wide spreads and slippage that eat any edge before it shows up.
2. **Volatility gate** — average `(High-Low)/Close` below 0.15% is dropped as "won't realistically hit a target intraday"; above 6% is dropped as "stops will whipsaw." Everything in between passes through.
3. **Conviction ranking** — every symbol that survives gets scored by the thinking agent (same five-factor engine described below), and the list is sorted BUY-highest-score-first. SELL and HOLD candidates are shown too (so you can see *why* something was excluded, not just that it was), but only a BUY can be the top pick — this bot is long-only, so "SELL" here means "exit/avoid," not "short this."

Run it:

```bash
python main.py scan --symbols RELIANCE.NS,TCS.NS,INFY.NS,HDFCBANK.NS,ICICIBANK.NS --interval 5m --period 5d
python main.py scan                                    # uses a built-in 10-stock NSE large-cap watchlist
python main.py scan --csv-dir data/watchlist            # offline demo, no network needed
```

`data/watchlist/` ships five synthetic offline demo series built specifically to test each gate — a clean uptrend, a clean downtrend, a choppy/sideways one, one that's liquid but barely moves, and one that moves but is too thin. Running the scan against them proves each filter actually fires, not just the happy path:

```
Symbol       Signal    Confidence    Score      Avg Volume  Volatility    Note
-----------  --------  ------------  -------  ------------  ------------  ------------------------------------------------
CHOPPY       BUY       High          +68.2         126,096  0.39%
STRONG_UP    BUY       Medium        +62.0         152,634  0.27%
STRONG_DOWN  SELL      Medium        -56.4         132,709  0.39%
ILLIQUID     SKIPPED   --            --              7,885  0.21%         too illiquid (low average volume)
QUIET        SKIPPED   --            --            149,449  0.04%         too quiet -- unlikely to reach a target intraday

>>> Top pick: BUY CHOPPY <<<  (confidence High, score +68.2/100)
```

`ILLIQUID` and `QUIET` are correctly excluded before they're ever scored; `STRONG_DOWN` scores but is shown as SELL/avoid, not a buy; the top pick is whichever surviving name has the strongest evidence *at that moment* — note that's `CHOPPY`, not `STRONG_UP`, in this snapshot, because conviction is about the current five-factor read, not the label I gave the synthetic file. That's the honest behavior: a name with a strong multi-day trend can still have a weak reading on any given bar, and a choppy name can have a genuinely strong setup on one. Re-run it — it's a live read, not a fixed ranking.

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

**Sample P&L output** (₹100,000 starting equity, 1% risk/trade, optimized params, 20 sessions of data — synthetic with an intentional upward drift, to make the mechanics visible; run `optimize` then `backtest` on real `--symbol` history for a real read):

```
Metric                       Value
-----------------------  ---------
total_trades                 16
wins                         12
losses                        4
win_rate_pct                 75
total_pnl                  5984.25
profit_factor                 5.37
avg_win                     612.72
avg_loss                   -342.09
starting_equity          100000
ending_equity             105984
total_return_pct              5.98
max_drawdown_pct             -0.7
sharpe_ratio_annualized       8.59
```

Every row in `--trades` output is auditable: entry time/price, shares (sized by `--risk-pct`), exit time/price, and *why* it exited (`signal`, `stop_loss`, `take_profit`, or `end_of_day`) — nothing here is a black-box number, you can trace every rupee to a specific bar.

### 5. Execute — turn a verdict into an order

```bash
# Paper trading (default) — fake money, real prices, no credentials needed
python main.py execute --symbol RELIANCE.NS --interval 5m --equity 100000 --risk-pct 1

# Real broker — requires .env credentials AND --confirm-live
python main.py execute --symbol RELIANCE.NS --broker zerodha --confirm-live
```

Runs the thinking agent; if the verdict is BUY/SELL with Medium+ confidence, sizes a position by `--risk-pct` (or `--qty` to force a size) and places the order. **Any broker other than `paper` refuses to place an order unless you pass `--confirm-live`** — a deliberate speed bump against accidentally trading real money. The bot does not place bracket/stop-loss/target orders on the broker automatically — it prints the suggested levels for you to manage.

### 6. Watch, headless (no web UI, e.g. under systemd/Docker with just Telegram alerts)

```bash
python main.py watch --symbol RELIANCE.NS --interval 5m --poll-seconds 60
```

Same continuous, market-hours-aware, never-dies loop the dashboard uses internally, without the Flask server — useful if all you want is Telegram pings.

### 7. Work offline (no network / no broker)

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
├── main.py                  # CLI: signal / think / optimize / backtest / execute / watch
├── requirements.txt
├── Dockerfile                # containerize the live dashboard for 24/7 self-hosting
├── .env.example              # broker/Telegram variable names (copy to .env, never commit .env)
├── data/
│   ├── SAMPLE_5m.csv         # synthetic offline sample data
│   └── watchlist/            # 5 synthetic series (uptrend/downtrend/choppy/illiquid/quiet) for offline `scan` demos
├── configs/                  # gitignored: saved tuned params + paper-broker/live-status state (created at runtime)
├── webapp/                   # Option A: self-hosted live dashboard (Flask)
│   ├── app.py                 # serves the dashboard + /api/status, runs the watcher in a background thread
│   ├── templates/index.html
│   └── static/                # dashboard.css/js + vendored (Apache-2.0) lightweight-charts, no CDN dependency
├── docs/                     # Option B: static GitHub Pages dashboard (same UI, reads a JSON file)
│   ├── index.html
│   ├── data/status.json       # written by the scheduled Action; placeholder until the first run
│   └── static/                # copy of webapp's dashboard.css/js/vendor
├── scripts/
│   └── generate_status_snapshot.py  # one-shot watcher tick, used by the GitHub Action
├── ../.github/workflows/intraday-signal.yml  # repo-root scheduled Action driving Option B
└── bot/
    ├── data.py               # yfinance download + CSV loader
    ├── indicators.py         # SMA, EMA, RSI, MACD, ATR, Bollinger Bands, VWAP, Stochastic, OBV
    ├── strategy.py            # base rule-set signal generation
    ├── thinking_agent.py      # multi-factor scoring engine + trade plan + reasoning trace
    ├── optimizer.py           # parameter grid search / leaderboard / save-load tuned params
    ├── screener.py            # cross-symbol watchlist ranking -- "which one do I buy"
    ├── risk.py                # position sizing by % equity risked
    ├── backtest.py            # bar-by-bar backtest engine + performance metrics
    ├── market_hours.py        # NSE session gate + opening-range check
    ├── store.py               # thread-safe status JSON store shared by watcher + dashboard
    ├── notify.py              # optional Telegram push on signal change
    ├── watcher.py             # the continuous/never-dies loop (and its single-tick core, compute_tick)
    └── broker/
        ├── base.py            # Broker interface
        ├── paper.py           # default: simulated broker, no credentials
        ├── zerodha.py         # Kite Connect REST integration (api_key + access_token only)
        ├── upstox.py          # Upstox v2 REST integration (access_token only)
        └── factory.py         # get_broker("paper"|"zerodha"|"upstox")
```

## Extending it

- Add a short-selling leg to `bot/strategy.py` / `bot/thinking_agent.py` / `bot/backtest.py` for long+short trading.
- Add bracket/GTT stop-loss and take-profit order placement in `bot/broker/zerodha.py` / `upstox.py` so `execute` manages exits automatically instead of just suggesting levels.
- Add walk-forward re-optimization (re-run `optimize` on a rolling window) instead of a one-off parameter sweep.
- Wire `scan`'s ranking into `watch`/the dashboard so the background loop follows a watchlist instead of one fixed symbol, switching to whatever currently ranks highest.
- Wire `execute`'s order-placement logic into `watcher.compute_tick`/`run_forever` if you want fully automatic execution instead of a signal-only watch — deliberately not done by default, so a bad tick can never place a real order on its own.
- Add an NSE holiday calendar to `bot/market_hours.py` — it currently only checks weekday + time-of-day.

## Sources consulted

Nobody can actually "read the whole internet" — that's not a real capability, mine or any bot's, and I won't claim it. What this was built against is a representative set of reputable, independent trading-education sources, cross-checked against each other rather than taken from one place:

- Position sizing / the 1%-of-capital risk-per-trade convention: [Trade That Swing](https://tradethatswing.com/the-1-risk-rule-for-day-trading-and-swing-trading/), [CenterPoint Securities](https://centerpointsecurities.com/risk-management/)
- Stops placed at technical invalidation points, not arbitrary distances: [Warrior Trading](https://www.warriortrading.com/day-trading-risk-management/)
- Avoiding the first ~15 minutes of the session: [DayTrading.com](https://www.daytrading.com/rules)
- Watchlist selection criteria (liquidity, volatility, relative volume): [Tickeron](https://tickeron.com/trading-investing-101/what-are-the-guidelines-to-follow-when-selecting-stocks-for-intraday-trading/), [TradingSim](https://www.tradingsim.com/blog/how-to-find-the-best-stocks-for-day-trading)
- Standard intraday playbook (ORB, VWAP breakout, momentum/relative-strength, gap-and-go) that this bot's trend/VWAP/momentum factors are built from variants of: [LiteFinance](https://www.litefinance.org/blog/for-beginners/trading-strategies/opening-range-breakout-strategy/), [Humbled Trader](https://www.humbledtrader.com/blog/vwap-strategy-secrets-boosting-your-trading-skills-to-the-next-level/), [Flattrade Kosh](https://flattrade.in/kosh/common-intraday-trading-strategies-used-in-indian-markets/)

These are widely-cited norms and common strategy shapes, not a proprietary edge, and none of them come with a performance guarantee in any specific market condition.
