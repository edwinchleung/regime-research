"""Order generation — compare target vs current positions."""

import numpy as np
from typing import Dict, List

from regime.config import MasterConfig
from regime.trading.state import TradingState


def generate_orders(
    signals: Dict[str, Dict], state: TradingState, config: MasterConfig
) -> List[Dict]:
    """Compare target positions to current positions → generate orders."""
    orders = []

    for ticker, sig in signals.items():
        target = sig.get("position", 0.0)

        if not np.isfinite(target):
            continue

        current = state.positions.get(ticker, 0.0)
        delta = target - current

        if abs(delta) < max(0.02, abs(target) * 0.05):
            continue

        cost_bps = config.total_cost_bps(ticker)
        estimated_cost = abs(delta) * cost_bps / 10000 * state.equity

        orders.append(
            {
                "ticker": ticker,
                "action": "BUY" if delta > 0 else "SELL",
                "current_position": round(current, 4),
                "target_position": round(target, 4),
                "delta": round(delta, 4),
                "dollar_amount": round(delta * state.equity, 2),
                "estimated_cost_bps": round(abs(delta) * cost_bps, 1),
                "reason": sig.get("reason", "unknown"),
            }
        )

    return orders
