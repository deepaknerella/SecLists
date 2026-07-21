"""Simulated broker: no real orders, no real money, no credentials. Tracks
virtual cash/positions in a local JSON file so state persists across runs.
This is the default broker — use it to dry-run the thinking agent's signals
before ever connecting a real account."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime

from ..data import fetch_intraday
from .base import Broker, OrderResult


class PaperBroker(Broker):
    name = "paper"

    def __init__(self, starting_cash: float = 100_000.0, state_file: str = "configs/paper_broker_state.json"):
        self.state_file = state_file
        os.makedirs(os.path.dirname(state_file) or ".", exist_ok=True)
        if os.path.exists(state_file):
            with open(state_file) as f:
                self.state = json.load(f)
        else:
            self.state = {"cash": starting_cash, "positions": {}, "orders": []}
            self._save()

    def _save(self):
        with open(self.state_file, "w") as f:
            json.dump(self.state, f, indent=2)

    def get_ltp(self, symbol: str) -> float:
        df = fetch_intraday(symbol, interval="1m", period="1d")
        return float(df["Close"].iloc[-1])

    def get_historical_data(self, symbol: str, interval: str, days: int):
        return fetch_intraday(symbol, interval=interval, period=f"{days}d")

    def place_order(self, symbol: str, side: str, quantity: int, order_type: str = "MARKET", price: float = None) -> OrderResult:
        side = side.upper()
        if side not in ("BUY", "SELL"):
            raise ValueError(f"Unknown side {side}")

        fill_price = price if (order_type.upper() == "LIMIT" and price) else self.get_ltp(symbol)
        cost = fill_price * quantity
        current_qty = self.state["positions"].get(symbol, 0)

        if side == "BUY":
            if cost > self.state["cash"]:
                raise ValueError(f"Insufficient paper cash: need {cost:.2f}, have {self.state['cash']:.2f}")
            self.state["cash"] -= cost
            self.state["positions"][symbol] = current_qty + quantity
        else:
            self.state["cash"] += cost
            self.state["positions"][symbol] = current_qty - quantity

        order_id = str(uuid.uuid4())[:8]
        order = {
            "order_id": order_id,
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "price": fill_price,
            "time": datetime.now().isoformat(),
        }
        self.state["orders"].append(order)
        self._save()
        return OrderResult(order_id=order_id, status="FILLED (paper)", raw=order)

    def get_positions(self) -> list:
        return [{"symbol": s, "quantity": q} for s, q in self.state["positions"].items() if q != 0]

    def get_funds(self) -> dict:
        return {"cash": self.state["cash"]}
