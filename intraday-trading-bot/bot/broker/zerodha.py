"""Zerodha Kite Connect broker, talking to Kite's REST API directly.

Auth model: an app API key (from developers.kite.trade) plus a daily
access_token generated through Kite's own login/redirect flow. This module
never accepts or asks for your Zerodha account username/password/TOTP —
only these two post-login values, read from environment variables.
"""

from __future__ import annotations

import os

import requests

from .base import Broker, OrderResult

BASE_URL = "https://api.kite.trade"


class ZerodhaBroker(Broker):
    name = "zerodha"

    def __init__(self):
        self.api_key = os.environ.get("KITE_API_KEY")
        self.access_token = os.environ.get("KITE_ACCESS_TOKEN")
        if not self.api_key or not self.access_token:
            raise EnvironmentError(
                "Set KITE_API_KEY and KITE_ACCESS_TOKEN environment variables (e.g. in a "
                "local .env file). Generate these via Kite Connect's login flow at "
                "developers.kite.trade — never your raw Zerodha account password."
            )
        self.session = requests.Session()
        self.session.headers.update({
            "X-Kite-Version": "3",
            "Authorization": f"token {self.api_key}:{self.access_token}",
        })

    def _get(self, path: str, **params):
        r = self.session.get(f"{BASE_URL}{path}", params=params, timeout=10)
        r.raise_for_status()
        return r.json()["data"]

    def get_ltp(self, symbol: str, exchange: str = "NSE") -> float:
        key = f"{exchange}:{symbol}"
        data = self._get("/quote/ltp", i=key)
        return float(data[key]["last_price"])

    def get_historical_data(self, symbol: str, interval: str, days: int):
        raise NotImplementedError(
            "Kite historical candles require an instrument_token lookup via /instruments. "
            "Use `signal` / `think` / `optimize` with --symbol SYM.NS (Yahoo Finance) for "
            "historical analysis; use Zerodha only for live LTP and order execution via `execute`."
        )

    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        order_type: str = "MARKET",
        price: float = None,
        exchange: str = "NSE",
        product: str = "MIS",
    ) -> OrderResult:
        payload = {
            "tradingsymbol": symbol,
            "exchange": exchange,
            "transaction_type": side.upper(),
            "order_type": order_type.upper(),
            "quantity": quantity,
            "product": product,
            "validity": "DAY",
        }
        if order_type.upper() == "LIMIT" and price:
            payload["price"] = price

        r = self.session.post(f"{BASE_URL}/orders/regular", data=payload, timeout=10)
        r.raise_for_status()
        data = r.json()["data"]
        return OrderResult(order_id=data["order_id"], status="PLACED", raw=data)

    def get_positions(self) -> list:
        return self._get("/portfolio/positions")["net"]

    def get_funds(self) -> dict:
        return self._get("/user/margins")
