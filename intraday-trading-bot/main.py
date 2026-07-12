#!/usr/bin/env python3
"""Intraday trading bot CLI.

    python main.py signal   --symbol AAPL --interval 5m --period 5d
    python main.py backtest --symbol AAPL --interval 5m --period 5d
    python main.py backtest --csv data/AAPL_5m.csv

Not financial advice. See README.md for the full disclaimer.
"""

import argparse
import sys

from tabulate import tabulate

from bot.backtest import run_backtest
from bot.data import fetch_intraday, load_csv
from bot.strategy import StrategyParams, generate_signals, latest_signal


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


def build_parser():
    parser = argparse.ArgumentParser(description="Intraday trading signal & backtest bot")
    sub = parser.add_subparsers(dest="command", required=True)

    sig = sub.add_parser("signal")
    bt = sub.add_parser("backtest")

    for p, fn in ((sig, cmd_signal), (bt, cmd_backtest)):
        p.add_argument("--symbol", help="Ticker symbol, e.g. AAPL (ignored if --csv given)")
        p.add_argument("--interval", default="5m", help="Bar interval: 1m,5m,15m,30m,60m (default 5m)")
        p.add_argument("--period", default="5d", help="History window, e.g. 5d, 1mo (default 5d)")
        p.add_argument("--csv", help="Load bars from a local CSV instead of downloading")
        p.set_defaults(func=fn)

    bt.add_argument("--equity", type=float, default=10_000.0, help="Starting account equity")
    bt.add_argument("--risk-pct", type=float, default=1.0, dest="risk_pct", help="Percent equity risked per trade")
    bt.add_argument("--commission", type=float, default=0.0, help="Flat commission per trade (round trip)")
    bt.add_argument("--trades", action="store_true", help="Print full trade log")
    bt.add_argument("--plot", metavar="FILE.png", help="Save an equity curve chart to this file")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    if not args.csv and not args.symbol:
        parser.error("either --symbol or --csv is required")
    args.func(args)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
