"""
Real-time trading simulation package.

This package provides real-time portfolio monitoring and paper trading
capabilities that enhance the existing HMM regime trading system.

Components:
- SimulationEngine: Main orchestrator
- MarketDataEngine: Data fetching (historical/live/replay)
- PriceCache: Thread-safe price storage
- PortfolioValuator: Real-time portfolio calculations
- DailyRebalancer: Scheduled HMM-based trading
- SimulationConfig: Configuration management

Usage:
    from regime.simulation import SimulationEngine, SimulationConfig

    config = SimulationConfig(mode="replay", trading_schedule="09:30")
    engine = SimulationEngine(config, master_config, portfolio_config)
    await engine.start()
"""

from .config import SimulationConfig
from .engine import SimulationEngine
from .market_data import MarketDataEngine
from .price_cache import PriceCache
from .rebalancer import DailyRebalancer
from .valuator import PortfolioState, PortfolioValuator

__all__ = [
    "SimulationConfig",
    "SimulationEngine",
    "MarketDataEngine",
    "PriceCache",
    "PortfolioValuator",
    "PortfolioState",
    "DailyRebalancer",
]