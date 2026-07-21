"""Position sizing based on a fixed percentage of account equity risked per trade."""


def position_size(
    account_equity: float,
    entry_price: float,
    stop_loss_price: float,
    risk_per_trade_pct: float = 1.0,
) -> int:
    """Return number of shares/units to buy so that a stop-loss hit loses no
    more than `risk_per_trade_pct` percent of account equity."""
    risk_amount = account_equity * (risk_per_trade_pct / 100.0)
    per_share_risk = max(entry_price - stop_loss_price, 1e-6)
    shares = int(risk_amount / per_share_risk)
    max_affordable = int(account_equity / entry_price)
    return max(0, min(shares, max_affordable))
