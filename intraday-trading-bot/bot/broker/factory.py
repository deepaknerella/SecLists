from __future__ import annotations

import os

from .base import Broker
from .paper import PaperBroker


def get_broker(name: str = None) -> Broker:
    name = (name or os.environ.get("BROKER", "paper")).lower()
    if name == "paper":
        return PaperBroker()
    if name == "zerodha":
        from .zerodha import ZerodhaBroker
        return ZerodhaBroker()
    if name == "upstox":
        from .upstox import UpstoxBroker
        return UpstoxBroker()
    raise ValueError(f"Unknown broker '{name}'. Choose from: paper, zerodha, upstox")
