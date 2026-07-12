from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class OrderResult:
    order_id: str
    status: str
    raw: dict


class Broker(ABC):
    name = "base"

    @abstractmethod
    def get_ltp(self, symbol: str) -> float:
        """Last traded price for symbol."""

    @abstractmethod
    def get_historical_data(self, symbol: str, interval: str, days: int):
        """Historical OHLCV bars for symbol."""

    @abstractmethod
    def place_order(self, symbol: str, side: str, quantity: int, order_type: str = "MARKET", price: float = None) -> OrderResult:
        """Place a BUY or SELL order."""

    @abstractmethod
    def get_positions(self) -> list:
        """Current open positions."""

    @abstractmethod
    def get_funds(self) -> dict:
        """Available cash/margin."""
