"""
Main simulation engine orchestrator.
"""

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from ..config import MasterConfig
from ..portfolio.config import PortfolioConfig
from ..trading.state import TradingState
from ..utils.logging import get_logger
from .config import SimulationConfig
from .market_data import MarketDataEngine
from .price_cache import PriceCache
from .rebalancer import DailyRebalancer
from .valuator import PortfolioState, PortfolioValuator

logger = get_logger(__name__)
SIMULATION_HEARTBEAT_SECONDS = 10.0


def _reset_trading_state_to_cash_only(trading_state: TradingState, initial_capital: float) -> TradingState:
    trading_state.positions = {}
    trading_state.shares = {}
    trading_state.entry_prices = {}
    trading_state.cash = initial_capital
    trading_state.equity = initial_capital
    trading_state.peak_equity = initial_capital
    trading_state.daily_pnl = []
    trading_state.total_trades = 0
    return trading_state


def _prepare_trading_state_for_mode(trading_state: TradingState, sim_config: SimulationConfig) -> TradingState:
    initial_capital = sim_config.initial_capital

    # Historical/replay should be deterministic snapshots from configured capital.
    if sim_config.mode in {"historical", "replay"}:
        return _reset_trading_state_to_cash_only(trading_state, initial_capital)

    # Defensive recovery for impossible persisted states observed in mode switches.
    has_active_positions = any(abs(pos) > 0.001 for pos in trading_state.positions.values())
    if has_active_positions and trading_state.equity <= 0:
        logger.warning("Resetting invalid persisted trading state with active positions and non-positive equity")
        return _reset_trading_state_to_cash_only(trading_state, initial_capital)

    return trading_state


class SimulationEngine:
    """
    Main orchestrator for real-time trading simulation.

    Coordinates market data fetching, portfolio valuation, and daily rebalancing
    to provide a comprehensive real-time trading simulation environment.
    """

    def __init__(
        self,
        sim_config: SimulationConfig,
        master_config: MasterConfig,
        portfolio_config: PortfolioConfig,
        state_path: Path = Path("output/trading_state.json"),
        output_dir: Path = Path("output"),
    ):
        """
        Initialize simulation engine.

        Args:
            sim_config: Simulation configuration
            master_config: Master configuration
            portfolio_config: Portfolio configuration
            state_path: Path to trading state file
            output_dir: Output directory for models and logs
        """
        self.sim_config = sim_config
        self.master_config = master_config
        self.portfolio_config = portfolio_config
        self.state_path = state_path
        self.output_dir = output_dir

        # Validate configuration
        self.sim_config.validate()

        # Initialize trading state
        loaded_state = TradingState.load(state_path)
        self.trading_state = _prepare_trading_state_for_mode(loaded_state, self.sim_config)
        if not hasattr(self.trading_state, 'initial_equity'):
            self.trading_state.initial_equity = self.sim_config.initial_capital

        # Initialize components
        self.price_cache = PriceCache(max_history=1000)
        self.valuator = PortfolioValuator(
            throttle_interval=sim_config.throttle_interval
        )
        self.market_engine = MarketDataEngine(
            mode=sim_config.mode,
            tickers=sim_config.tickers or master_config.data.all_tickers,
            price_cache=self.price_cache,
            data_source=sim_config.data_source,
            update_interval=sim_config.update_interval,
            backtest_start=sim_config.backtest_start,
            backtest_end=sim_config.backtest_end,
            replay_speed=sim_config.replay_speed,
        )
        self.rebalancer = DailyRebalancer(
            config=master_config,
            portfolio_config=portfolio_config,
            trading_state=self.trading_state,
            trading_schedule=sim_config.trading_schedule,
            output_dir=output_dir,
        )

        # State tracking
        self._running = False
        self._main_task: Optional[asyncio.Task] = None
        self._current_portfolio_state: Optional[PortfolioState] = None

        # Callbacks for UI updates
        self._state_callbacks = []

    def register_state_callback(self, callback: Callable[[PortfolioState], None]) -> None:
        """
        Register callback for portfolio state updates.

        Args:
            callback: Function to call with PortfolioState updates
        """
        self._state_callbacks.append(callback)

    async def _get_rebalance_datetime(self):
        """Use replay/historical market timestamps for scheduling when available."""
        if self.sim_config.mode in {"replay", "historical"}:
            latest_timestamps = []
            for ticker in self.market_engine.tickers:
                timestamp = await self.price_cache.get_last_update(ticker)
                if timestamp is not None:
                    latest_timestamps.append(timestamp)
            if latest_timestamps:
                return max(latest_timestamps)
        return None

    async def start(self) -> None:
        """Start the simulation engine."""
        if self._running:
            logger.warning("Simulation engine already running")
            return

        self._running = True
        logger.info("=" * 65)
        logger.info(" REAL-TIME TRADING SIMULATION")
        logger.info(f" Mode: {self.sim_config.mode.upper()}")
        logger.info(f" Tickers: {len(self.sim_config.tickers or self.master_config.data.all_tickers)}")
        logger.info(f" Initial Equity: ${self.trading_state.equity:,.2f}")
        logger.info("=" * 65)

        # Start components
        await self.market_engine.start()

        async def rebalance_datetime_provider():
            replay_dt = await self._get_rebalance_datetime()
            if replay_dt is not None:
                return replay_dt
            return datetime.now()

        await self.rebalancer.start(
            self.price_cache.get_latest_prices,
            rebalance_datetime_provider,
        )

        # Start main simulation loop
        self._main_task = asyncio.create_task(self._simulation_loop())

        logger.info("Simulation engine started successfully")

    async def stop(self) -> None:
        """Stop the simulation engine."""
        if not self._running:
            return

        self._running = False
        logger.info("Stopping simulation engine")

        # Stop components
        await self.market_engine.stop()
        await self.rebalancer.stop()

        # Stop main loop
        if self._main_task:
            self._main_task.cancel()
            try:
                await self._main_task
            except asyncio.CancelledError:
                pass

        # Save final state
        self.trading_state.save(self.state_path)
        logger.info("Simulation engine stopped")

    async def _simulation_loop(self) -> None:
        """Main simulation loop - updates portfolio valuation continuously."""
        logger.info("Starting main simulation loop")

        # Wait for initial prices before starting calculations
        logger.info("Waiting for initial market data...")
        while self._running:
            current_prices = await self.price_cache.get_latest_prices()
            if current_prices and len(current_prices) > 0:
                logger.info(f"Initial market data loaded: {len(current_prices)} tickers")
                break
            await asyncio.sleep(1)

        last_heartbeat_ts = 0.0

        while self._running:
            try:
                loop_time = asyncio.get_running_loop().time()
                if loop_time - last_heartbeat_ts >= SIMULATION_HEARTBEAT_SECONDS:
                    cache_stats = await self.price_cache.get_cache_stats()
                    logger.info(
                        "Simulation heartbeat: tickers=%s bars=%s running=%s",
                        cache_stats.get("total_tickers", 0),
                        cache_stats.get("total_bars", 0),
                        self._running,
                    )
                    last_heartbeat_ts = loop_time

                # Get latest prices
                current_prices = await self.price_cache.get_latest_prices()

                if not current_prices:
                    # No prices yet, wait
                    await asyncio.sleep(1)
                    continue

                latest_timestamps = []
                for ticker in self.market_engine.tickers:
                    timestamp = await self.price_cache.get_last_update(ticker)
                    if timestamp is not None:
                        latest_timestamps.append(timestamp)
                as_of_timestamp = max(latest_timestamps) if latest_timestamps else None

                # Calculate portfolio state (throttled internally)
                portfolio_state = await self.valuator.calculate_portfolio_state(
                    self.trading_state,
                    current_prices,
                    as_of_timestamp=as_of_timestamp,
                )

                # Update current state
                self._current_portfolio_state = portfolio_state

                # Update trading state equity
                self.trading_state.equity = portfolio_state.equity

                # Do not hard-stop simulation on drawdown; stock_backtest parity relies on drawdown brake only.

                # Notify callbacks
                for callback in self._state_callbacks:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            await callback(portfolio_state)
                        else:
                            callback(portfolio_state)
                    except Exception as e:
                        logger.error(f"Error in state callback: {e}")

                # Save state periodically
                if portfolio_state.timestamp.second == 0:  # Every minute
                    self.trading_state.save(self.state_path)

                # Sleep briefly
                await asyncio.sleep(0.1)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in simulation loop: {e}")
                await asyncio.sleep(1)

    async def get_current_state(self) -> Optional[PortfolioState]:
        """Get current portfolio state."""
        return self._current_portfolio_state

    async def get_position_details(self):
        """Get detailed position breakdown."""
        current_prices = await self.price_cache.get_latest_prices()
        return await self.valuator.get_position_details(
            self.trading_state,
            current_prices,
        )

    async def force_rebalance(self) -> dict:
        """Force immediate rebalancing."""
        enqueue_prices = await self.price_cache.get_latest_prices()
        as_of_timestamp = await self._get_rebalance_datetime()
        result = await self.rebalancer.force_rebalance(enqueue_prices, as_of_timestamp=as_of_timestamp)

        # Force portfolio update after serialized rebalance processing.
        if result.get("status") == "success":
            latest_prices = await self.price_cache.get_latest_prices()
            latest_timestamps = []
            for ticker in self.market_engine.tickers:
                timestamp = await self.price_cache.get_last_update(ticker)
                if timestamp is not None:
                    latest_timestamps.append(timestamp)
            as_of_timestamp = max(latest_timestamps) if latest_timestamps else None

            portfolio_state = await self.valuator.calculate_portfolio_state(
                self.trading_state,
                latest_prices,
                force_update=True,
                as_of_timestamp=as_of_timestamp,
            )
            self._current_portfolio_state = portfolio_state

        return result

    def is_running(self) -> bool:
        """Check if simulation is running."""
        return self._running

    async def get_cache_stats(self) -> dict:
        """Get cache and engine statistics."""
        cache_stats = await self.price_cache.get_cache_stats()
        return {
            "cache": cache_stats,
            "market_engine_running": self.market_engine.is_running(),
            "rebalancer_running": self.rebalancer.is_running(),
            "simulation_running": self._running,
        }