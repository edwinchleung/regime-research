"""Paper/live trading execution pipeline."""

from regime.trading.state import TradingState
from regime.trading.signals import load_trained_models, compute_daily_signals
from regime.trading.orders import generate_orders
from regime.trading.execution import execute_paper, execute_dry
from regime.trading.monitoring import (
    compute_portfolio_value,
    check_kill_switch,
    check_retrain_needed,
    print_daily_report,
)

__all__ = [
    "TradingState",
    "load_trained_models",
    "compute_daily_signals",
    "generate_orders",
    "execute_paper",
    "execute_dry",
    "compute_portfolio_value",
    "check_kill_switch",
    "check_retrain_needed",
    "print_daily_report",
]
