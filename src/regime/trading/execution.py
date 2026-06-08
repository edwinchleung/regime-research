"""Paper/dry execution engines."""

import math
from numbers import Real
from typing import Dict, List, Optional

from regime.trading.state import TradingState


def execute_paper(
    orders: List[Dict], state: TradingState, prices: Dict[str, float] = None
) -> List[Dict]:
    """Paper trading: update positions and track equity with mark-to-market."""
    executed = []
    for order in orders:
        ticker = order["ticker"]
        target_position = order["target_position"]
        current_position = order["current_position"]

        fill_price = prices.get(ticker) if prices else None
        if (
            fill_price is None
            or not isinstance(fill_price, Real)
            or not math.isfinite(fill_price)
            or fill_price <= 0
        ):
            executed.append(
                {
                    **order,
                    "status": "SKIPPED_NO_PRICE",
                    "fill_price": "unavailable",
                }
            )
            continue

        target_dollar_value = target_position * state.equity
        current_dollar_value = current_position * state.equity

        target_shares = target_dollar_value / fill_price
        current_shares = state.shares.get(ticker, 0.0)

        # Simulate cash flows for paper trading
        shares_delta = target_shares - current_shares
        cash_flow = -shares_delta * fill_price  # Negative for buys, positive for sells
        state.cash += cash_flow

        state.shares[ticker] = target_shares

        if target_shares > current_shares:
            if current_shares > 0 and ticker in state.entry_prices:
                old_cost = current_shares * state.entry_prices[ticker]
                new_cost = (target_shares - current_shares) * fill_price
                state.entry_prices[ticker] = (
                    old_cost + new_cost
                ) / target_shares
            else:
                state.entry_prices[ticker] = fill_price
        elif target_shares == 0:
            state.entry_prices.pop(ticker, None)

        state.positions[ticker] = target_position
        state.total_trades += 1

        executed.append(
            {
                **order,
                "status": "FILLED_PAPER",
                "fill_price": fill_price,
            }
        )

    return executed


def execute_dry(orders: List[Dict], state: TradingState) -> List[Dict]:
    """Dry run: log orders but don't change state."""
    return [{**order, "status": "DRY_RUN"} for order in orders]
