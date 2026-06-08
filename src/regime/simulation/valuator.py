"""
Portfolio valuation engine for real-time calculations.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional

from ..trading.state import TradingState
from ..utils.metrics import max_drawdown


@dataclass
class PortfolioState:
    """Current portfolio state snapshot."""

    timestamp: datetime
    equity: float
    cash: float
    market_value: float
    unrealized_pnl: float
    realized_pnl: float
    total_pnl: float
    drawdown: float
    peak_equity: float
    n_positions: int
    total_exposure: float
    positions: Dict[str, float]
    position_values: Dict[str, float]


class PortfolioValuator:
    """
    Real-time portfolio valuation engine.

    Calculates equity, unrealized PnL, and risk metrics from current market prices
    and position data. Uses throttling to prevent excessive calculations.
    """

    def __init__(self, throttle_interval: float = 0.5):
        """
        Initialize portfolio valuator.

        Args:
            throttle_interval: Minimum seconds between calculations
        """
        self._throttle_interval = throttle_interval
        self._last_calculation = 0.0
        self._last_state: Optional[PortfolioState] = None
        self._lock = asyncio.Lock()

    async def calculate_portfolio_state(
        self,
        trading_state: TradingState,
        current_prices: Dict[str, float],
        force_update: bool = False,
        as_of_timestamp: Optional[datetime] = None,
    ) -> PortfolioState:
        """
        Calculate current portfolio state.

        Args:
            trading_state: Current trading state with positions
            current_prices: Latest market prices
            force_update: Skip throttling if True
            as_of_timestamp: Optional market timestamp for snapshot time

        Returns:
            PortfolioState with current valuation
        """
        async with self._lock:
            now = datetime.now().timestamp()

            # Check throttling
            if not force_update and self._last_state is not None:
                time_since_last = now - self._last_calculation
                if time_since_last < self._throttle_interval:
                    return self._last_state

            # Calculate market values for each position
            position_values = {}
            total_market_value = 0.0

            for ticker, position_pct in trading_state.positions.items():
                if abs(position_pct) < 0.001:  # Skip tiny positions
                    continue

                price = current_prices.get(ticker)
                if price is None or price <= 0:
                    # Use last known price or entry price as fallback
                    price = trading_state.entry_prices.get(ticker, 0.0)
                    if price <= 0:
                        continue

                # Calculate position value
                shares = trading_state.shares.get(ticker, 0.0)
                position_value = shares * price
                position_values[ticker] = position_value
                total_market_value += position_value

            # Calculate total equity
            equity = trading_state.cash + total_market_value

            # Safeguard: Don't return state with zero equity if we have positions
            if equity <= 0 and len(trading_state.positions) > 0:
                # Return cached state if available
                if self._last_state is not None:
                    return self._last_state
                # Otherwise skip this calculation
                raise ValueError("Invalid portfolio state: zero equity with active positions")

            # Calculate unrealized PnL
            unrealized_pnl = 0.0
            for ticker, shares in trading_state.shares.items():
                if abs(shares) < 0.001:
                    continue

                current_price = current_prices.get(ticker, 0.0)
                entry_price = trading_state.entry_prices.get(ticker, 0.0)

                if current_price > 0 and entry_price > 0:
                    unrealized_pnl += shares * (current_price - entry_price)

            # Calculate realized PnL (from trading state history)
            initial_equity = getattr(trading_state, 'initial_equity', 100000.0)
            total_pnl = equity - initial_equity
            realized_pnl = total_pnl - unrealized_pnl

            # Update peak equity
            peak_equity = max(trading_state.peak_equity, equity)
            if peak_equity > trading_state.peak_equity:
                trading_state.peak_equity = peak_equity

            # Calculate drawdown
            drawdown = (peak_equity - equity) / peak_equity if peak_equity > 0 else 0.0

            # Calculate exposure metrics
            total_exposure = sum(abs(pos) for pos in trading_state.positions.values())
            n_positions = sum(1 for pos in trading_state.positions.values() if abs(pos) > 0.001)

            # Create portfolio state
            portfolio_state = PortfolioState(
                timestamp=as_of_timestamp or datetime.now(),
                equity=equity,
                cash=trading_state.cash,
                market_value=total_market_value,
                unrealized_pnl=unrealized_pnl,
                realized_pnl=realized_pnl,
                total_pnl=total_pnl,
                drawdown=drawdown,
                peak_equity=peak_equity,
                n_positions=n_positions,
                total_exposure=total_exposure,
                positions=trading_state.positions.copy(),
                position_values=position_values,
            )

            # Update tracking
            self._last_calculation = now
            self._last_state = portfolio_state

            return portfolio_state

    async def check_risk_limits(
        self,
        portfolio_state: PortfolioState,
        max_drawdown_threshold: float = 0.50
    ) -> Dict[str, bool]:
        """
        Check if portfolio breaches risk limits.

        Args:
            portfolio_state: Current portfolio state
            max_drawdown_threshold: Maximum allowed drawdown

        Returns:
            Dict with risk limit status
        """
        return {
            "kill_switch_triggered": portfolio_state.drawdown >= max_drawdown_threshold,
            "high_drawdown": portfolio_state.drawdown >= max_drawdown_threshold * 0.75,
            "high_exposure": portfolio_state.total_exposure > 1.5,
            "negative_equity": portfolio_state.equity <= 0,
        }

    async def get_position_details(
        self,
        trading_state: TradingState,
        current_prices: Dict[str, float],
    ) -> Dict[str, Dict]:
        """
        Get detailed breakdown of each position.

        Returns:
            Dict with position details including PnL, allocation, etc.
        """
        details = {}

        for ticker, position_pct in trading_state.positions.items():
            if abs(position_pct) < 0.001:
                continue

            shares = trading_state.shares.get(ticker, 0.0)
            entry_price = trading_state.entry_prices.get(ticker, 0.0)
            current_price = current_prices.get(ticker, entry_price)

            if current_price <= 0:
                current_price = entry_price

            market_value = shares * current_price
            cost_basis = shares * entry_price if entry_price > 0 else 0.0
            unrealized_pnl = market_value - cost_basis
            pnl_pct = (unrealized_pnl / cost_basis * 100) if cost_basis > 0 else 0.0

            details[ticker] = {
                "shares": shares,
                "position_pct": position_pct,
                "entry_price": entry_price,
                "current_price": current_price,
                "market_value": market_value,
                "cost_basis": cost_basis,
                "unrealized_pnl": unrealized_pnl,
                "pnl_pct": pnl_pct,
            }

        return details