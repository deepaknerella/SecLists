"""Data loading: live/recent intraday bars from Yahoo Finance, or a local CSV."""

import pandas as pd

REQUIRED_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def fetch_intraday(symbol: str, interval: str = "5m", period: str = "5d") -> pd.DataFrame:
    """Download recent intraday OHLCV bars for `symbol` via yfinance.

    Yahoo limits intraday history: interval=1m -> period<=7d, other sub-daily
    intervals (5m/15m/30m/60m) -> period<=60d.
    """
    import yfinance as yf

    df = yf.download(
        symbol,
        interval=interval,
        period=period,
        progress=False,
        auto_adjust=True,
    )
    if df.empty:
        raise ValueError(
            f"No data returned for {symbol} (interval={interval}, period={period}). "
            "Check the symbol and that markets have recent data."
        )
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.index.name = "Datetime"
    return df[REQUIRED_COLUMNS]


def load_csv(path: str) -> pd.DataFrame:
    """Load OHLCV bars from a local CSV. Expects a Datetime column plus
    Open, High, Low, Close, Volume (case-insensitive)."""
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    rename = {c: c.title() for c in df.columns}
    df = df.rename(columns=rename)

    date_col = next((c for c in df.columns if c.lower() in ("datetime", "date", "timestamp", "time")), None)
    if date_col is None:
        raise ValueError("CSV must have a Datetime/Date/Timestamp column.")
    df[date_col] = pd.to_datetime(df[date_col])
    df = df.set_index(date_col).sort_index()
    df.index.name = "Datetime"

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV missing required columns: {missing}")
    return df[REQUIRED_COLUMNS]
