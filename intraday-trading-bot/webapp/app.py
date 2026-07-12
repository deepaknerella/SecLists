#!/usr/bin/env python3
"""Live dashboard: runs the watcher loop in a background thread and serves
a chart + verdict + reasoning UI that polls it.

    python webapp/app.py --symbol RELIANCE.NS --interval 5m --poll-seconds 60

Keep this process running (systemd, pm2, Docker, tmux, a small always-on
VM/free-tier host...) for a true 24/7 dashboard; it auto-pauses outside NSE
market hours and resumes when the market reopens, and never crashes out of
its loop on a transient error. See README.md for deployment options.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, jsonify, render_template

from bot.store import StatusStore
from bot.watcher import run_forever

app = Flask(__name__)
store = StatusStore()


@app.route("/")
def index():
    return render_template("index.html", symbol=app.config.get("SYMBOL", ""))


@app.route("/api/status")
def status():
    return jsonify(store.read())


def main():
    parser = argparse.ArgumentParser(description="Intraday signal dashboard")
    parser.add_argument("--symbol", required=True, help="Ticker symbol, e.g. RELIANCE.NS")
    parser.add_argument("--interval", default="5m")
    parser.add_argument("--period", default="5d")
    parser.add_argument("--poll-seconds", type=int, default=60, dest="poll_seconds")
    parser.add_argument("--no-notify", action="store_false", dest="notify")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()

    app.config["SYMBOL"] = args.symbol

    watcher_thread = threading.Thread(
        target=run_forever,
        kwargs=dict(
            symbol=args.symbol, interval=args.interval, period=args.period,
            poll_seconds=args.poll_seconds, notify=args.notify, store=store,
        ),
        daemon=True,
    )
    watcher_thread.start()

    app.run(host=args.host, port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
