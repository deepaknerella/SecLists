#!/usr/bin/env python3
"""Intraday trading bot CLI.

    python main.py signal   --symbol AAPL --interval 5m --period 5d
    python main.py backtest --symbol AAPL --interval 5m --period 5d
    python main.py backtest --csv data/AAPL_5m.csv
    python main.py optimize --symbol AAPL --interval 5m --period 1mo
    python main.py think    --symbol AAPL --interval 5m --period 5d
    python main.py execute  --symbol AAPL --interval 5m --qty 10
    python main.py watch    --symbol AAPL --interval 5m --poll-seconds 60
    python main.py scan     --symbols RELIANCE.NS,TCS.NS,INFY.NS --interval 5m --period 5d

Not financial advice. See README.md for the full disclaimer.
"""

import argparse
import os
import sys

from dotenv import load_dotenv
from tabulate import tabulate

load_dotenv()

from bot.backtest import run_backtest
from bot.broker.factory import get_broker
from bot.data import fetch_intraday, load_csv
from bot.optimizer import grid_search, load_best_params, save_best_params
from bot.risk import position_size
from bot.screener import DEFAULT_WATCHLIST, screen
from bot.strategy import StrategyParams, generate_signals, latest_signal
from bot.thinking_agent import analyze
from bot.watcher import run_forever


def _load_data(args) -> "pd.DataFrame":
    if args.csv:
        return load_csv(args.csv)
    return fetch_intraday(args.symbol, interval=args.interval, period=args.period)


def cmd_signal(args):
    df = _load_data(args)
    params = StrategyParams()
    signals = generate_signals(df, params)
    info = latest_signal(signals)

    print(f"\nSymbol: {args.symbol or args.csv}")
    print(f"As of:  {info['time']}")
    print(f"Price:  {info['price']}")
    print(f"\n>>> SIGNAL: {info['signal']} <<<\n")
    print(tabulate(
        [
            ["RSI(14)", info["rsi"]],
            ["VWAP", info["vwap"]],
            ["EMA fast/slow", f"{info['ema_fast']} / {info['ema_slow']}"],
            ["Suggested stop-loss", info["suggested_stop_loss"]],
            ["Suggested take-profit", info["suggested_take_profit"]],
        ],
        headers=["Metric", "Value"],
    ))

    recent = signals[signals["Signal"] != "HOLD"].tail(10)
    if not recent.empty:
        print("\nRecent BUY/SELL signals:")
        print(tabulate(
            recent[["Close", "Signal", "RSI", "VWAP"]].round(4),
            headers="keys",
        ))
    print(
        "\nNote: this is a rules-based technical signal, not financial advice. "
        "Always confirm with your own judgment and risk limits."
    )


def cmd_backtest(args):
    df = _load_data(args)
    signals = generate_signals(df, StrategyParams())
    result = run_backtest(
        signals,
        starting_equity=args.equity,
        risk_per_trade_pct=args.risk_pct,
        commission_per_trade=args.commission,
    )

    print(f"\nBacktest: {args.symbol or args.csv}  ({len(df)} bars)")
    print(tabulate(result.summary().items(), headers=["Metric", "Value"]))

    if args.trades and result.trades:
        rows = [
            [
                t.entry_time, round(t.entry_price, 4), t.shares,
                t.exit_time, round(t.exit_price, 4) if t.exit_price else None,
                t.exit_reason, round(t.pnl, 2), round(t.return_pct, 2),
            ]
            for t in result.trades
        ]
        print("\nTrade log:")
        print(tabulate(
            rows,
            headers=["Entry Time", "Entry $", "Shares", "Exit Time", "Exit $", "Reason", "P&L $", "Return %"],
        ))

    if args.plot:
        import matplotlib.pyplot as plt
        result.equity_curve.plot(title=f"Equity Curve - {args.symbol or args.csv}")
        plt.xlabel("Time")
        plt.ylabel("Equity ($)")
        plt.tight_layout()
        plt.savefig(args.plot)
        print(f"\nSaved equity curve to {args.plot}")


def cmd_optimize(args):
    df = _load_data(args)
    leaderboard, tested = grid_search(
        df, top_n=5, starting_equity=args.equity, risk_per_trade_pct=args.risk_pct
    )
    print(f"\nTested {tested} strategy-parameter combinations on {len(df)} bars of {args.symbol or args.csv}.\n")

    if not leaderboard:
        print("No combination produced enough trades to evaluate. Try a longer --period.")
        return

    rows = [
        [
            score, p.ema_fast, p.ema_slow, p.rsi_length, p.atr_stop_mult, p.atr_target_mult,
            s["total_trades"], s["win_rate_pct"], s["total_return_pct"], s["sharpe_ratio_annualized"],
        ]
        for score, p, s in leaderboard
    ]
    print(tabulate(
        rows,
        headers=["Score", "EMA_f", "EMA_s", "RSI_len", "ATR_stop", "ATR_target",
                 "Trades", "WinRate%", "Return%", "Sharpe"],
    ))

    if args.symbol:
        best_params = leaderboard[0][1]
        path = save_best_params(args.symbol, best_params)
        print(f"\nSaved best-performing params for {args.symbol} to {path}.")
        print("`think` and `execute` will automatically use these tuned params for this symbol from now on.")
    else:
        print("\n(Pass --symbol instead of --csv to save these tuned params for reuse by `think`/`execute`.)")


def cmd_think(args):
    df = _load_data(args)
    params = load_best_params(args.symbol) or StrategyParams()
    plan = analyze(df, params, risk_reward=args.risk_reward)

    print(f"\n{'=' * 64}")
    print(f"THINKING AGENT -- {args.symbol or args.csv}")
    print(f"{'=' * 64}")
    print(f"As of: {df.index[-1]}   Price: {plan.entry}")

    print("\nReasoning:")
    for line in plan.reasoning:
        print(f"  - {line}")

    print(f"\n>>> VERDICT: {plan.action}  (confidence: {plan.confidence}, score {plan.score:+.1f}/100) <<<")
    if plan.action != "HOLD":
        print(tabulate(
            [
                ["Entry", plan.entry],
                ["Stop-loss", plan.stop_loss],
                ["Take-profit", plan.take_profit],
                ["Risk:Reward", f"1:{plan.risk_reward}"],
            ],
            headers=["Trade plan", "Value"],
        ))
    print(
        "\nThis is a weighted technical read, not a guarantee. Position-size by risk, "
        "respect the stop-loss, and never risk money you can't afford to lose."
    )


def cmd_execute(args):
    df = _load_data(args)
    params = load_best_params(args.symbol) or StrategyParams()
    plan = analyze(df, params, risk_reward=args.risk_reward)

    print(f"Thinking-agent verdict for {args.symbol}: {plan.action} "
          f"(confidence {plan.confidence}, score {plan.score:+.1f}/100)")

    if plan.action == "HOLD" or plan.confidence == "Low":
        print("No trade clears the confidence bar -- no order placed.")
        return

    broker = get_broker(args.broker)

    if broker.name != "paper" and not args.confirm_live:
        print(
            f"\nRefusing to place a REAL order on broker '{broker.name}' without --confirm-live. "
            "Review the trade plan above, then re-run with --confirm-live if you want to proceed."
        )
        return

    funds = broker.get_funds()
    equity = funds.get("cash") or args.equity
    qty = args.qty or position_size(equity, plan.entry, plan.stop_loss, args.risk_pct)
    if qty <= 0:
        print("Computed position size is 0 for the given risk settings -- no order placed.")
        return

    result = broker.place_order(args.symbol, plan.action, qty)
    print(
        f"\nOrder placed via {broker.name}: {result.status} (id={result.order_id}) -- "
        f"{plan.action} {qty} {args.symbol} @ ~{plan.entry}"
    )
    print(
        f"Suggested stop-loss {plan.stop_loss} / take-profit {plan.take_profit}. "
        "This bot does not place bracket/GTT exit orders automatically -- monitor the "
        "position and exit manually (or extend bot/broker to add SL/TP orders)."
    )


def cmd_watch(args):
    if not args.symbol:
        print("Error: --symbol is required for `watch` (it needs a live feed to poll).", file=sys.stderr)
        sys.exit(1)
    print(f"Watching {args.symbol} every {args.poll_seconds}s. Auto-pauses outside NSE market hours. Ctrl+C to stop.")
    run_forever(
        symbol=args.symbol,
        interval=args.interval,
        period=args.period,
        poll_seconds=args.poll_seconds,
        notify=args.notify,
    )


def cmd_scan(args):
    if args.csv_dir:
        symbols = args.symbols.split(",") if args.symbols else [
            os.path.splitext(f)[0] for f in sorted(os.listdir(args.csv_dir)) if f.endswith(".csv")
        ]

        def loader(symbol):
            return load_csv(os.path.join(args.csv_dir, f"{symbol}.csv"))
    else:
        symbols = args.symbols.split(",") if args.symbols else DEFAULT_WATCHLIST

        def loader(symbol):
            return fetch_intraday(symbol, interval=args.interval, period=args.period)

    symbols = [s.strip() for s in symbols if s.strip()]
    print(f"Scanning {len(symbols)} symbols: {', '.join(symbols)}\n")

    results = screen(symbols, loader, risk_reward=args.risk_reward)

    rows = []
    for r in results:
        if r.plan is None:
            rows.append([r.symbol, "SKIPPED", "--", "--", f"{r.avg_volume:,.0f}", f"{r.volatility_pct:.2f}%", r.skipped_reason])
        else:
            rows.append([
                r.symbol, r.plan.action, r.plan.confidence, f"{r.plan.score:+.1f}",
                f"{r.avg_volume:,.0f}", f"{r.volatility_pct:.2f}%", "",
            ])
    print(tabulate(rows, headers=["Symbol", "Signal", "Confidence", "Score", "Avg Volume", "Volatility", "Note"]))

    top = next((r for r in results if r.plan is not None and r.plan.action == "BUY"), None)
    print()
    if top:
        p = top.plan
        print(f">>> Top pick: BUY {top.symbol} <<<  (confidence {p.confidence}, score {p.score:+.1f}/100)")
        print(tabulate(
            [["Entry", p.entry], ["Stop-loss", p.stop_loss], ["Take-profit", p.take_profit], ["Risk:Reward", f"1:{p.risk_reward}"]],
            headers=["Trade plan", "Value"],
        ))
        print("\nWhy this one and not the others:")
        for line in p.reasoning:
            print(f"  - {line}")
    else:
        print("No symbol in this watchlist clears the confidence bar right now -- best action is to wait, not force a trade.")

    print(
        "\nRanking = liquidity/volatility gate first (avg volume, ATR-range%), then highest thinking-agent "
        "conviction score among what's left. Not financial advice."
    )


def build_parser():
    parser = argparse.ArgumentParser(description="Intraday trading signal & backtest bot")
    sub = parser.add_subparsers(dest="command", required=True)

    sig = sub.add_parser("signal", help="Print the current EMA/RSI/VWAP signal")
    bt = sub.add_parser("backtest", help="Backtest the base strategy over history")
    opt = sub.add_parser("optimize", help="Sweep strategy parameters and keep the best-performing combo")
    think = sub.add_parser("think", help="Multi-factor thinking-agent verdict with full reasoning")
    execute = sub.add_parser("execute", help="Run the thinking agent and place an order (paper by default)")
    watch = sub.add_parser("watch", help="Run the thinking agent forever, following market hours (headless, no web UI)")

    for p, fn in ((sig, cmd_signal), (bt, cmd_backtest), (opt, cmd_optimize), (think, cmd_think), (execute, cmd_execute), (watch, cmd_watch)):
        p.add_argument("--symbol", help="Ticker symbol, e.g. AAPL or RELIANCE.NS (ignored if --csv given)")
        p.add_argument("--interval", default="5m", help="Bar interval: 1m,5m,15m,30m,60m (default 5m)")
        p.add_argument("--period", default="5d", help="History window, e.g. 5d, 1mo (default 5d)")
        p.add_argument("--csv", help="Load bars from a local CSV instead of downloading")
        p.set_defaults(func=fn)

    watch.add_argument("--poll-seconds", type=int, default=60, dest="poll_seconds", help="Seconds between checks (default 60)")
    watch.add_argument("--no-notify", action="store_false", dest="notify", help="Disable Telegram alerts even if configured")

    for p in (bt, opt, execute):
        p.add_argument("--equity", type=float, default=10_000.0, help="Starting/fallback account equity")
        p.add_argument("--risk-pct", type=float, default=1.0, dest="risk_pct", help="Percent equity risked per trade")

    bt.add_argument("--commission", type=float, default=0.0, help="Flat commission per trade (round trip)")
    bt.add_argument("--trades", action="store_true", help="Print full trade log")
    bt.add_argument("--plot", metavar="FILE.png", help="Save an equity curve chart to this file")

    for p in (think, execute):
        p.add_argument("--risk-reward", type=float, default=2.0, dest="risk_reward", help="Target risk:reward ratio (default 2.0 = 1:2)")

    execute.add_argument("--broker", default=None, help="paper (default) | zerodha | upstox")
    execute.add_argument("--qty", type=int, default=None, help="Order quantity (default: auto-sized by --risk-pct)")
    execute.add_argument("--confirm-live", action="store_true", dest="confirm_live",
                          help="Required to actually place an order on a real (non-paper) broker")

    scan = sub.add_parser("scan", help="Rank a watchlist and report the single best BUY candidate")
    scan.add_argument("--symbols", help="Comma-separated tickers, e.g. RELIANCE.NS,TCS.NS,INFY.NS (default: a built-in NSE large-cap watchlist)")
    scan.add_argument("--interval", default="5m", help="Bar interval (default 5m)")
    scan.add_argument("--period", default="5d", help="History window (default 5d)")
    scan.add_argument("--csv-dir", help="Scan local CSVs (SYMBOL.csv per ticker) instead of downloading")
    scan.add_argument("--risk-reward", type=float, default=2.0, dest="risk_reward", help="Target risk:reward ratio (default 2.0 = 1:2)")
    scan.set_defaults(func=cmd_scan)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    if args.command != "scan" and not args.csv and not args.symbol:
        parser.error("either --symbol or --csv is required")
    args.func(args)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
