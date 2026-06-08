"""
Daily rebalancer for scheduled trading decisions.
"""

import asyncio
from datetime import datetime, time
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Optional

import pandas as pd

from ..config import MasterConfig
from ..portfolio.config import PortfolioConfig
from ..portfolio.constructor import PortfolioConstructor
from ..trading.execution import execute_paper
from ..trading.signals import load_trained_models
from ..trading.state import TradingState
from ..utils.data import load_asset_data
from ..utils.logging import get_logger

logger = get_logger(__name__)


DEDUPE_WINDOW_MS = 2000
DEDUPE_CACHE_MAX_ENTRIES = 256


class DailyRebalancer:
    """
    Handles scheduled daily trading decisions.

    Integrates with existing HMM regime classification and portfolio
    construction logic to execute trades at configured times.
    """

    def __init__(
        self,
        config: MasterConfig,
        portfolio_config: PortfolioConfig,
        trading_state: TradingState,
        trading_schedule: str = "09:30",
        output_dir: Path = Path("output"),
    ):
        """
        Initialize daily rebalancer.

        Args:
            config: Master configuration
            portfolio_config: Portfolio configuration
            trading_state: Trading state instance
            trading_schedule: Time to execute trades (HH:MM in ET)
            output_dir: Directory with trained models
        """
        self.config = config
        self.portfolio_config = portfolio_config
        self.trading_state = trading_state
        self.output_dir = output_dir

        # Parse trading schedule
        hour, minute = map(int, trading_schedule.split(":"))
        self.trading_time = time(hour=hour, minute=minute)

        self._last_trade_date: Optional[str] = None
        self._models: Optional[Dict] = None
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._pipeline_data_loaded = False
        self._returns: dict[str, pd.Series] = {}
        self._state_probs: dict[str, pd.DataFrame] = {}
        self._folds_per_asset: dict[str, list] = {}
        self._states: dict[str, pd.Series] = {}

        self._dedupe_window_ms = DEDUPE_WINDOW_MS
        self._dedupe_cache_max_entries = DEDUPE_CACHE_MAX_ENTRIES
        self._trigger_queue: asyncio.PriorityQueue[
            tuple[float, int, str, dict[str, Any], asyncio.Future[dict[str, Any]]]
        ] = asyncio.PriorityQueue()
        self._enqueue_seq = 0
        self._queue_worker_task: Optional[asyncio.Task] = None
        self._dedupe_cache: dict[str, tuple[int, dict[str, Any]]] = {}
        self._last_forced_summary: Optional[tuple[int, dict[str, Any]]] = None
        self._last_cash_accrual_date: Optional[str] = None

    async def start(
        self,
        current_prices_provider: Optional[Callable[[], Awaitable[Dict[str, float]]]] = None,
        trading_datetime_provider: Optional[Callable[[], Awaitable[datetime]]] = None,
    ) -> None:
        """Start the daily rebalancer."""
        if self._running:
            logger.warning("Daily rebalancer already running")
            return

        self._running = True
        logger.info(f"Starting daily rebalancer (schedule: {self.trading_time})")

        # Load trained models and pipeline artifacts
        await self._load_models()
        await self._load_pipeline_data()

        # Start serialized trigger worker and scheduling loop
        self._queue_worker_task = asyncio.create_task(self._drain_trigger_queue())
        self._task = asyncio.create_task(
            self._schedule_loop(current_prices_provider, trading_datetime_provider)
        )

    async def stop(self) -> None:
        """Stop the daily rebalancer."""
        if not self._running:
            return

        self._running = False
        logger.info("Stopping daily rebalancer")

        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        if self._queue_worker_task:
            self._queue_worker_task.cancel()
            try:
                await self._queue_worker_task
            except asyncio.CancelledError:
                pass

    async def _load_models(self) -> None:
        """Load trained HMM models."""
        logger.info("Loading trained HMM models")
        self._models = load_trained_models(self.output_dir, self.config.data.all_tickers, self.config)

        if not self._models:
            logger.error("No models loaded - trading will be disabled")
        else:
            logger.info(f"Loaded {len(self._models)} models")

    async def _load_pipeline_data(self) -> None:
        """Load portfolio-constructor inputs from pipeline artifacts (CLI parity path)."""
        self._returns = {}
        self._state_probs = {}
        self._folds_per_asset = {}
        self._states = {}

        for ticker in self.config.data.all_tickers:
            result = load_asset_data(ticker, self.output_dir, self.config)
            if result is None:
                continue

            log_returns, probs, folds, states = result
            self._returns[ticker] = log_returns
            self._state_probs[ticker] = probs
            self._folds_per_asset[ticker] = folds
            self._states[ticker] = states

        self._pipeline_data_loaded = len(self._returns) > 0
        if not self._pipeline_data_loaded:
            logger.error("No pipeline artifact data loaded - trading will be disabled")
        else:
            logger.info("Loaded pipeline artifact data for %s assets", len(self._returns))

    def _current_epoch_ms(self) -> int:
        """Return current wall clock time in milliseconds."""
        return int(datetime.now().timestamp() * 1000)

    def _build_scheduled_dedupe_key(self, run_date: str) -> str:
        """Build dedupe key for scheduled rebalances."""
        return f"scheduled:{run_date}:{self.trading_time.strftime('%H:%M')}"

    def _build_forced_dedupe_key(self, epoch_ms: Optional[int] = None) -> str:
        """Build dedupe key for forced rebalances."""
        current_epoch_ms = self._current_epoch_ms() if epoch_ms is None else epoch_ms
        bucket = current_epoch_ms // self._dedupe_window_ms
        return f"forced:{bucket}"

    def _prune_dedupe_cache(self, now_epoch_ms: int) -> None:
        """Evict stale and oldest dedupe entries to keep cache bounded."""
        stale_keys = [
            key
            for key, (cached_epoch_ms, _summary) in self._dedupe_cache.items()
            if (now_epoch_ms - cached_epoch_ms) > self._dedupe_window_ms
        ]
        for key in stale_keys:
            self._dedupe_cache.pop(key, None)

        overflow = len(self._dedupe_cache) - self._dedupe_cache_max_entries
        if overflow > 0:
            oldest_keys = sorted(self._dedupe_cache.items(), key=lambda item: item[1][0])[:overflow]
            for key, _ in oldest_keys:
                self._dedupe_cache.pop(key, None)

    async def _enqueue_trigger(
        self,
        *,
        dedupe_key: str,
        trigger_payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Enqueue rebalance trigger and return summary from serialized worker."""
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        monotonic_ts = loop.time()
        seq = self._enqueue_seq
        self._enqueue_seq += 1
        await self._trigger_queue.put((monotonic_ts, seq, dedupe_key, trigger_payload, future))
        return await future

    async def _drain_trigger_queue(self) -> None:
        """Process rebalance triggers in FIFO monotonic enqueue order."""
        try:
            while self._running:
                monotonic_ts, _seq, dedupe_key, payload, future = await self._trigger_queue.get()

                try:
                    enqueue_epoch_ms = int(monotonic_ts * 1000)
                    trigger_type = payload.get("trigger_type")
                    self._prune_dedupe_cache(enqueue_epoch_ms)

                    cached = self._dedupe_cache.get(dedupe_key)
                    if cached and (enqueue_epoch_ms - cached[0]) <= self._dedupe_window_ms:
                        if not future.done():
                            future.set_result(dict(cached[1]))
                        continue

                    if trigger_type == "forced" and self._last_forced_summary is not None:
                        forced_cached_ts, forced_cached_summary = self._last_forced_summary
                        if (enqueue_epoch_ms - forced_cached_ts) <= self._dedupe_window_ms:
                            if not future.done():
                                future.set_result(dict(forced_cached_summary))
                            self._dedupe_cache[dedupe_key] = (
                                enqueue_epoch_ms,
                                dict(forced_cached_summary),
                            )
                            continue

                    current_prices = payload.get("current_prices")
                    as_of_timestamp = payload.get("as_of_timestamp")
                    summary = await self.execute_daily_trades(
                        current_prices=current_prices,
                        as_of_timestamp=as_of_timestamp,
                    )
                    summary_copy = dict(summary)
                    self._dedupe_cache[dedupe_key] = (enqueue_epoch_ms, summary_copy)

                    if trigger_type == "forced":
                        self._last_forced_summary = (enqueue_epoch_ms, dict(summary_copy))

                    if trigger_type == "scheduled" and summary.get("status") == "success":
                        self._last_trade_date = payload["date"]

                    if not future.done():
                        future.set_result(summary)
                except asyncio.CancelledError:
                    if not future.done():
                        future.set_result(
                            {
                                "status": "cancelled",
                                "message": "Rebalance queue stopped before processing trigger",
                            }
                        )
                    raise
                except Exception as e:
                    logger.error(f"Error processing queued rebalance trigger: {e}")
                    if not future.done():
                        future.set_result({"status": "error", "message": str(e)})
                finally:
                    self._trigger_queue.task_done()
        except asyncio.CancelledError:
            raise
        finally:
            while True:
                try:
                    _ts, _seq, _key, _payload, pending_future = self._trigger_queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
                try:
                    if not pending_future.done():
                        pending_future.set_result(
                            {
                                "status": "cancelled",
                                "message": "Rebalance queue stopped before processing trigger",
                            }
                        )
                finally:
                    self._trigger_queue.task_done()

    async def _schedule_loop(
        self,
        current_prices_provider: Optional[Callable[[], Awaitable[Dict[str, float]]]] = None,
        trading_datetime_provider: Optional[Callable[[], Awaitable[datetime]]] = None,
    ) -> None:
        """Main scheduling loop - checks if it's time to trade."""
        while self._running:
            try:
                now = (
                    await trading_datetime_provider()
                    if trading_datetime_provider is not None
                    else datetime.now()
                )
                current_date = now.strftime("%Y-%m-%d")
                current_time = now.time()

                # Daily replay bars commonly use 00:00 timestamps; treat them as eligible for the day's rebalance.
                is_daily_bar_timestamp = (
                    trading_datetime_provider is not None
                    and current_time.hour == 0
                    and current_time.minute == 0
                    and current_time.second == 0
                )

                # Check if we should execute trades
                should_trade = (
                    self._last_trade_date != current_date
                    and (current_time >= self.trading_time or is_daily_bar_timestamp)
                    and self._is_trading_day(now)
                )

                if should_trade:
                    logger.info(f"Executing daily rebalancing at {now}")
                    current_prices = (
                        await current_prices_provider()
                        if current_prices_provider is not None
                        else None
                    )
                    dedupe_key = self._build_scheduled_dedupe_key(current_date)
                    await self._enqueue_trigger(
                        dedupe_key=dedupe_key,
                        trigger_payload={
                            "trigger_type": "scheduled",
                            "date": current_date,
                            "current_prices": current_prices,
                            "as_of_timestamp": now,
                        },
                    )

                # Check every minute
                await asyncio.sleep(60)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in schedule loop: {e}")
                await asyncio.sleep(60)

    def _is_trading_day(self, dt: datetime) -> bool:
        """
        Check if given datetime is a trading day.

        Args:
            dt: Datetime to check

        Returns:
            True if it's a weekday (simple check, doesn't handle holidays)
        """
        # Simple check: Monday-Friday
        # TODO: Add holiday calendar support
        return dt.weekday() < 5

    def _accrue_daily_cash_return_once(self, as_of_timestamp: Optional[datetime]) -> None:
        """Accrue risk-free cash return once per rebalance day (stock_backtest parity)."""
        if not getattr(self.portfolio_config, "apply_cash_return", True):
            return

        accrual_date = (
            as_of_timestamp.strftime("%Y-%m-%d")
            if as_of_timestamp is not None
            else datetime.now().strftime("%Y-%m-%d")
        )
        last_cash_accrual_date = getattr(self, "_last_cash_accrual_date", None)
        if last_cash_accrual_date == accrual_date:
            return

        data_cfg = getattr(self.config, "data", None)
        evaluation_cfg = getattr(self.config, "evaluation", None)
        all_tickers = getattr(data_cfg, "all_tickers", None)
        risk_free_rate = getattr(evaluation_cfg, "risk_free_rate", None)
        trading_days_per_year = getattr(evaluation_cfg, "trading_days_per_year", None)
        if not all_tickers or risk_free_rate is None or trading_days_per_year is None:
            return

        n_assets = max(len(all_tickers), 1)
        total_exposure = sum(abs(float(position)) for position in self.trading_state.positions.values())
        cash_fraction = max(1.0 - (total_exposure / n_assets), 0.0)

        trading_days_per_year = max(int(trading_days_per_year), 1)
        rf_daily = float(risk_free_rate) / trading_days_per_year
        cash_return = self.trading_state.equity * cash_fraction * rf_daily

        if cash_return > 0:
            self.trading_state.cash += cash_return
            self.trading_state.equity += cash_return

        self._last_cash_accrual_date = accrual_date

    def _generate_orders_strict(self, signals: Dict[str, Dict[str, float | str]]) -> list[dict[str, Any]]:
        """Generate target orders without additional live deadband filtering."""
        orders: list[dict[str, Any]] = []
        for ticker, sig in signals.items():
            target = float(sig.get("position", 0.0))
            current = float(self.trading_state.positions.get(ticker, 0.0))
            delta = target - current
            if abs(delta) <= 1e-12:
                continue

            cost_bps = self.config.total_cost_bps(ticker)
            orders.append(
                {
                    "ticker": ticker,
                    "action": "BUY" if delta > 0 else "SELL",
                    "current_position": round(current, 4),
                    "target_position": round(target, 4),
                    "delta": round(delta, 4),
                    "dollar_amount": round(delta * self.trading_state.equity, 2),
                    "estimated_cost_bps": round(abs(delta) * cost_bps, 1),
                    "reason": sig.get("reason", "portfolio_constructor"),
                }
            )
        return orders

    async def execute_daily_trades(
        self,
        current_prices: Optional[Dict[str, float]] = None,
        as_of_timestamp: Optional[datetime] = None,
    ) -> Dict:
        """
        Execute daily trading decisions.

        Args:
            current_prices: Optional dict of current prices for execution
            as_of_timestamp: Optional simulated as-of timestamp for replay/historical parity

        Returns:
            Dict with execution results
        """
        if not self._models:
            logger.error("No models loaded - cannot execute trades")
            return {"status": "error", "message": "No models loaded"}

        if not self._pipeline_data_loaded:
            logger.error("No pipeline artifact data loaded - cannot execute trades")
            return {"status": "error", "message": "No pipeline artifact data loaded"}

        try:
            logger.info("Computing target allocations via portfolio constructor")
            constructor = PortfolioConstructor(self.config, self.portfolio_config)
            portfolio_results = constructor.construct(
                returns=self._returns,
                state_probs=self._state_probs,
                folds_per_asset=self._folds_per_asset,
                states=self._states,
                features={},
            )

            braked_positions = portfolio_results.get("braked_positions")
            if braked_positions is None or braked_positions.empty:
                logger.info("No positions generated")
                return {"status": "success", "orders": [], "executed": [], "n_orders": 0, "n_executed": 0, "n_skipped": 0}

            target_positions = braked_positions
            if as_of_timestamp is not None:
                index_as_datetime = pd.to_datetime(braked_positions.index, errors="coerce")
                if index_as_datetime.tz is not None:
                    cutoff_date = pd.Timestamp(as_of_timestamp)
                    if cutoff_date.tzinfo is None:
                        cutoff_date = cutoff_date.tz_localize(index_as_datetime.tz)
                    else:
                        cutoff_date = cutoff_date.tz_convert(index_as_datetime.tz)
                    cutoff_date = cutoff_date.normalize()
                else:
                    cutoff_date = pd.Timestamp(as_of_timestamp).tz_localize(None).normalize()

                eligible_mask = (~index_as_datetime.isna()) & (index_as_datetime <= cutoff_date)
                if not eligible_mask.any():
                    logger.info("No portfolio-constructor positions available at as_of=%s", as_of_timestamp)
                    return {
                        "status": "success",
                        "orders": [],
                        "executed": [],
                        "n_orders": 0,
                        "n_executed": 0,
                        "n_skipped": 0,
                    }
                target_positions = braked_positions.loc[eligible_mask]

            latest_positions = target_positions.iloc[-1].fillna(0.0)
            signals: Dict[str, Dict[str, float | str]] = {
                ticker: {
                    "position": float(max(0.0, latest_positions.get(ticker, 0.0))),
                    "reason": "portfolio_constructor",
                }
                for ticker in braked_positions.columns
            }

            self._accrue_daily_cash_return_once(as_of_timestamp)

            logger.info("Generating orders")
            orders = self._generate_orders_strict(signals)

            if not orders:
                logger.info("No orders generated")
                return {"status": "success", "orders": [], "executed": [], "n_orders": 0, "n_executed": 0, "n_skipped": 0}

            logger.info("Executing %s orders", len(orders))
            executed = execute_paper(orders, self.trading_state, prices=current_prices)
            n_filled = sum(1 for item in executed if item.get("status") == "FILLED_PAPER")
            n_skipped = len(executed) - n_filled

            # Deduct explicit turnover-based costs from cash/equity for filled orders.
            for item in executed:
                if item.get("status") != "FILLED_PAPER":
                    continue
                ticker = item.get("ticker")
                delta = float(item.get("delta", 0.0))
                cost_per_unit = self.config.total_cost_bps(ticker) / 10000.0
                trade_cost = abs(delta) * cost_per_unit * self.trading_state.equity * 0.5
                if trade_cost > 0:
                    self.trading_state.cash -= trade_cost
                    self.trading_state.equity -= trade_cost

            self.trading_state.last_run = datetime.now().isoformat()
            self.trading_state.peak_equity = max(self.trading_state.peak_equity, self.trading_state.equity)

            logger.info("Execution complete: filled=%s, skipped=%s", n_filled, n_skipped)

            return {
                "status": "success",
                "timestamp": datetime.now().isoformat(),
                "orders": orders,
                "executed": executed,
                "n_orders": len(orders),
                "n_executed": n_filled,
                "n_skipped": n_skipped,
            }

        except Exception as e:
            logger.error(f"Error executing daily trades: {e}")
            return {"status": "error", "message": str(e)}

    def should_execute_trades(self) -> bool:
        """
        Check if it's time to execute trades.

        Returns:
            True if trades should be executed now
        """
        now = datetime.now()
        current_date = now.strftime("%Y-%m-%d")
        current_time = now.time()

        return (
            self._last_trade_date != current_date
            and current_time >= self.trading_time
            and self._is_trading_day(now)
        )

    async def force_rebalance(
        self,
        current_prices: Optional[Dict[str, float]] = None,
        as_of_timestamp: Optional[datetime] = None,
    ) -> Dict:
        """
        Force immediate rebalancing (for testing/manual triggers).

        Args:
            current_prices: Optional dict of current prices

        Returns:
            Dict with execution results
        """
        logger.info("Forcing immediate rebalance")
        dedupe_key = self._build_forced_dedupe_key()
        return await self._enqueue_trigger(
            dedupe_key=dedupe_key,
            trigger_payload={
                "trigger_type": "forced",
                "current_prices": current_prices,
                "as_of_timestamp": as_of_timestamp,
            },
        )

    def is_running(self) -> bool:
        """Check if rebalancer is running."""
        return self._running