"""Upstox broker, talking to the Upstox v2 REST API directly.

Auth model: an access_token generated through Upstox's OAuth login flow
(developer.upstox.com). This module never accepts or asks for your Upstox
account username/password/PIN — only the post-login access_token, read
from an environment variable.
"""

from __future__ import annotations

import os

import requests

from .base import Broker, OrderResult

BASE_URL = "https://api.upstox.com/v2"


class UpstoxBroker(Broker):
    name = "upstox"

    def __init__(self):
        self.access_token = os.environ.get("UPSTOX_ACCESS_TOKEN")
        if not self.access_token:
            raise EnvironmentError(
                "Set UPSTOX_ACCESS_TOKEN environment variable (e.g. in a local .env file). "
                "Generate it via Upstox's OAuth login flow at developer.upstox.com — never "
                "your raw Upstox account password."
            )
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
        })

    def get_ltp(self, symbol: str, instrument_key: str = None) -> float:
        key = instrument_key or symbol
        r = self.session.get(f"{BASE_URL}/market-quote/ltp", params={"symbol": key}, timeout=10)
        r.raise_for_status()
        data = r.json()["data"]
        first = next(iter(data.values()))
        return float(first["last_price"])

    def get_historical_data(self, symbol: str, interval: str, days: int):
        raise NotImplementedError(
            "Upstox historical candles require an instrument_key lookup. Use `signal` / "
            "`think` / `optimize` with --symbol SYM.NS (Yahoo Finance) for historical "
            "analysis; use Upstox only for live LTP and order execution via `execute`."
        )

    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        order_type: str = "MARKET",
        price: float = None,
        product: str = "I",
        instrument_key: str = None,
    ) -> OrderResult:
        payload = {
            "quantity": quantity,
            "product": product,
            "validity": "DAY",
            "price": price or 0,
            "instrument_token": instrument_key or symbol,
            "order_type": order_type.upper(),
            "transaction_type": side.upper(),
            "disclosed_quantity": 0,
            "trigger_price": 0,
            "is_amo": False,
        }
        r = self.session.post(f"{BASE_URL}/order/place", json=payload, timeout=10)
        r.raise_for_status()
        data = r.json()["data"]
        return OrderResult(order_id=data.get("order_id", ""), status="PLACED", raw=data)

    def get_positions(self) -> list:
        r = self.session.get(f"{BASE_URL}/portfolio/short-term-positions", timeout=10)
        r.raise_for_status()
        return r.json()["data"]

    def get_funds(self) -> dict:
        r = self.session.get(f"{BASE_URL}/user/get-funds-and-margin", timeout=10)
        r.raise_for_status()
        return r.json()["data"]
