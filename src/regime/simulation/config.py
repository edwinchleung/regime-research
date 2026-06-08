"""
Configuration for real-time trading simulation.
"""

from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass
class SimulationConfig:
    """Configuration for real-time trading simulation."""

    # Data source configuration
    mode: str = "historical"  # historical | live | replay
    data_source: str = "yahoo"  # yahoo | alphavantage | csv
    tickers: List[str] = field(default_factory=list)

    # Timing configuration
    update_interval: int = 60  # seconds between market data updates
    throttle_interval: float = 0.5  # min seconds between portfolio calculations
    trading_schedule: str = "09:30"  # HH:MM ET for daily rebalancing
    market_hours: Tuple[float, float] = (9.5, 16.0)  # 9:30 AM - 4:00 PM ET

    # Execution configuration
    realism_level: str = "simple"  # simple | basic | advanced
    enable_slippage: bool = False
    enable_market_impact: bool = False
    enable_partial_fills: bool = False

    # Backtesting configuration (for historical mode)
    backtest_start: str = "2020-01-01"
    backtest_end: str = "2024-01-01"
    replay_speed: float = 1.0  # 1.0 = real-time, 10.0 = 10x speed

    # Portfolio configuration
    initial_capital: float = 100000.0
    max_drawdown_threshold: float = 0.20  # Kill switch at 20% drawdown

    # Output configuration
    enable_cli_output: bool = True
    enable_websocket: bool = True
    log_trades: bool = True

    def validate(self) -> None:
        """Validate configuration parameters."""
        if self.mode not in ["historical", "live", "replay"]:
            raise ValueError(f"Invalid mode: {self.mode}")

        if self.realism_level not in ["simple", "basic", "advanced"]:
            raise ValueError(f"Invalid realism_level: {self.realism_level}")

        if self.update_interval < 1:
            raise ValueError("update_interval must be >= 1 second")

        if not (0.0 <= self.throttle_interval <= 10.0):
            raise ValueError("throttle_interval must be between 0.0 and 10.0 seconds")

        if not (0 < self.max_drawdown_threshold <= 1.0):
            raise ValueError("max_drawdown_threshold must be between 0 and 1")
