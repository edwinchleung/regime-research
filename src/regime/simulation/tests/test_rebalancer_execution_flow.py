"""Regression tests for scheduled rebalancer execution flow."""

import asyncio
from contextlib import suppress
from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pandas as pd

from regime.simulation.rebalancer import DEDUPE_WINDOW_MS, DailyRebalancer


class _State:
    def __init__(self) -> None:
        self.positions = {}
        self.equity = 100000.0
        self.peak_equity = 100000.0
        self.last_run = ""


class _PortfolioConfig:
    pass


def _config() -> SimpleNamespace:
    return SimpleNamespace(data=SimpleNamespace(all_tickers=["SPY", "MSFT"]))


def _new_rebalancer() -> DailyRebalancer:
    return DailyRebalancer(
        config=_config(),
        portfolio_config=_PortfolioConfig(),
        trading_state=_State(),
        trading_schedule="09:30",
    )


def _new_cash_rebalancer() -> DailyRebalancer:
    class _CashConfig:
        class data:
            all_tickers = ["SPY", "MSFT"]

        class evaluation:
            risk_free_rate = 0.04
            trading_days_per_year = 252

    rebalancer = DailyRebalancer(
        config=_CashConfig(),
        portfolio_config=SimpleNamespace(apply_cash_return=True),
        trading_state=_State(),
        trading_schedule="09:30",
    )
    return rebalancer


def test_dedupe_window_constant_is_2000ms() -> None:
    rebalancer = _new_rebalancer()

    assert DEDUPE_WINDOW_MS == 2000
    assert rebalancer._dedupe_window_ms == 2000


def test_scheduled_dedupe_key_format_is_expected() -> None:
    rebalancer = _new_rebalancer()

    dedupe_key = rebalancer._build_scheduled_dedupe_key("2026-03-25")

    assert dedupe_key == "scheduled:2026-03-25:09:30"


def test_forced_dedupe_key_format_is_expected() -> None:
    rebalancer = _new_rebalancer()

    dedupe_key = rebalancer._build_forced_dedupe_key(epoch_ms=6100)

    assert dedupe_key == "forced:3"


def test_cash_accrual_applies_once_per_rebalance_day() -> None:
    rebalancer = _new_cash_rebalancer()
    rebalancer.trading_state.positions = {"SPY": 0.5}
    rebalancer.trading_state.equity = 100000.0
    rebalancer.trading_state.cash = 100000.0

    rebalancer._accrue_daily_cash_return_once(datetime(2020, 1, 2, 9, 30))
    after_first = rebalancer.trading_state.cash
    rebalancer._accrue_daily_cash_return_once(datetime(2020, 1, 2, 15, 59))

    n_assets = 2
    total_exposure = 0.5
    cash_fraction = 1.0 - (total_exposure / n_assets)
    expected_increment = 100000.0 * cash_fraction * (0.04 / 252)

    assert after_first == 100000.0 + expected_increment
    assert rebalancer.trading_state.cash == after_first


def test_cash_accrual_rolls_over_on_new_rebalance_day() -> None:
    rebalancer = _new_cash_rebalancer()
    rebalancer.trading_state.positions = {"SPY": 0.5}
    rebalancer.trading_state.equity = 100000.0
    rebalancer.trading_state.cash = 100000.0

    rebalancer._accrue_daily_cash_return_once(datetime(2020, 1, 2, 9, 30))
    first_day_cash = rebalancer.trading_state.cash
    rebalancer._accrue_daily_cash_return_once(datetime(2020, 1, 3, 9, 30))

    assert rebalancer.trading_state.cash > first_day_cash


def test_generate_orders_strict_does_not_apply_live_deadband() -> None:
    rebalancer = _new_rebalancer()
    rebalancer.trading_state.positions = {"SPY": 0.0}
    rebalancer.trading_state.equity = 100000.0

    class _Config:
        @staticmethod
        def total_cost_bps(_ticker):
            return 10.0

    rebalancer.config = _Config()

    orders = rebalancer._generate_orders_strict(
        {"SPY": {"position": 0.01, "reason": "portfolio_constructor"}}
    )

    assert len(orders) == 1
    assert orders[0]["ticker"] == "SPY"
    assert orders[0]["target_position"] == 0.01


def test_duplicate_trigger_returns_prior_summary_without_mutation(monkeypatch) -> None:
    async def _run() -> None:
        rebalancer = _new_rebalancer()
        mutation_counter = {"count": 0}

        async def fake_execute_daily_trades(current_prices=None, as_of_timestamp=None):
            mutation_counter["count"] += 1
            return {
                "status": "success",
                "mutation_id": mutation_counter["count"],
                "current_prices": current_prices,
            }

        monkeypatch.setattr(rebalancer, "execute_daily_trades", fake_execute_daily_trades)

        rebalancer._running = True
        worker = asyncio.create_task(rebalancer._drain_trigger_queue())

        try:
            first = await rebalancer._enqueue_trigger(
                dedupe_key="forced:100",
                trigger_payload={"trigger_type": "forced", "current_prices": {"SPY": 500.0}},
            )
            second = await rebalancer._enqueue_trigger(
                dedupe_key="forced:100",
                trigger_payload={"trigger_type": "forced", "current_prices": {"SPY": 501.0}},
            )
        finally:
            rebalancer._running = False
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

        assert mutation_counter["count"] == 1
        assert first == second
        assert first["mutation_id"] == 1

    asyncio.run(_run())


def test_forced_trigger_dedupes_across_bucket_boundaries_within_window(monkeypatch) -> None:
    async def _run() -> None:
        rebalancer = _new_rebalancer()
        mutation_counter = {"count": 0}

        async def fake_execute_daily_trades(current_prices=None, as_of_timestamp=None):
            mutation_counter["count"] += 1
            return {"status": "success", "mutation_id": mutation_counter["count"]}

        monkeypatch.setattr(rebalancer, "execute_daily_trades", fake_execute_daily_trades)

        rebalancer._running = True
        worker = asyncio.create_task(rebalancer._drain_trigger_queue())

        try:
            loop = asyncio.get_running_loop()
            first_future = loop.create_future()
            second_future = loop.create_future()

            # Two different forced dedupe keys (bucket rollover), but only 1ms apart.
            await rebalancer._trigger_queue.put(
                (
                    1000.0,
                    0,
                    "forced:500",
                    {"trigger_type": "forced", "current_prices": {"SPY": 500.0}},
                    first_future,
                )
            )
            await rebalancer._trigger_queue.put(
                (
                    1000.001,
                    1,
                    "forced:501",
                    {"trigger_type": "forced", "current_prices": {"SPY": 501.0}},
                    second_future,
                )
            )

            first, second = await asyncio.gather(first_future, second_future)
        finally:
            rebalancer._running = False
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

        assert mutation_counter["count"] == 1
        assert first == second
        assert first["mutation_id"] == 1

    asyncio.run(_run())


def test_fifo_uses_monotonic_enqueue_order(monkeypatch) -> None:
    async def _run() -> None:
        rebalancer = _new_rebalancer()
        execution_order = []

        async def fake_execute_daily_trades(current_prices=None, as_of_timestamp=None):
            execution_order.append(current_prices["id"])
            return {"status": "success", "id": current_prices["id"]}

        monkeypatch.setattr(rebalancer, "execute_daily_trades", fake_execute_daily_trades)

        rebalancer._running = True
        worker = asyncio.create_task(rebalancer._drain_trigger_queue())

        loop = asyncio.get_running_loop()
        first = loop.create_future()
        second = loop.create_future()
        third = loop.create_future()

        # Insert out of order and validate queue processes by monotonic timestamp.
        await rebalancer._trigger_queue.put(
            (30.0, 0, "scheduled:2026-03-25:09:30", {"trigger_type": "scheduled", "date": "2026-03-25", "current_prices": {"id": "third"}}, third)
        )
        await rebalancer._trigger_queue.put(
            (10.0, 1, "scheduled:2026-03-24:09:30", {"trigger_type": "scheduled", "date": "2026-03-24", "current_prices": {"id": "first"}}, first)
        )
        await rebalancer._trigger_queue.put(
            (20.0, 2, "scheduled:2026-03-26:09:30", {"trigger_type": "scheduled", "date": "2026-03-26", "current_prices": {"id": "second"}}, second)
        )

        try:
            results = await asyncio.gather(first, second, third)
        finally:
            rebalancer._running = False
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

        assert execution_order == ["first", "second", "third"]
        assert [result["id"] for result in results] == ["first", "second", "third"]

    asyncio.run(_run())


def test_queue_shutdown_resolves_pending_futures_without_hanging(monkeypatch) -> None:
    async def _run() -> None:
        rebalancer = _new_rebalancer()

        async def fake_execute_daily_trades(current_prices=None, as_of_timestamp=None):
            await asyncio.sleep(0.05)
            return {"status": "success"}

        monkeypatch.setattr(rebalancer, "execute_daily_trades", fake_execute_daily_trades)

        rebalancer._running = True
        worker = asyncio.create_task(rebalancer._drain_trigger_queue())

        loop = asyncio.get_running_loop()
        first = loop.create_future()
        second = loop.create_future()

        await rebalancer._trigger_queue.put(
            (
                10.0,
                0,
                "scheduled:2026-03-25:09:30",
                {"trigger_type": "scheduled", "date": "2026-03-25", "current_prices": {"id": "first"}},
                first,
            )
        )
        await rebalancer._trigger_queue.put(
            (
                20.0,
                1,
                "scheduled:2026-03-26:09:30",
                {"trigger_type": "scheduled", "date": "2026-03-26", "current_prices": {"id": "second"}},
                second,
            )
        )

        # Let worker start processing first item, then shut down with one pending.
        await asyncio.sleep(0.01)
        rebalancer._running = False
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker

        first_result = await asyncio.wait_for(first, timeout=1.0)
        second_result = await asyncio.wait_for(second, timeout=1.0)

        assert first_result["status"] in {"success", "error", "cancelled"}
        assert second_result["status"] == "cancelled"

    asyncio.run(_run())


def test_schedule_loop_passes_current_prices_to_execute_daily_trades(monkeypatch) -> None:
    """Scheduled rebalancing should pass latest prices into queued trigger payload."""
    rebalancer = _new_rebalancer()

    captured = {"prices": None, "as_of_timestamp": None}

    async def fake_enqueue_trigger(*, dedupe_key, trigger_payload):
        captured["prices"] = trigger_payload["current_prices"]
        captured["as_of_timestamp"] = trigger_payload["as_of_timestamp"]
        rebalancer._running = False
        return {"status": "success", "dedupe_key": dedupe_key}

    monkeypatch.setattr(rebalancer, "_is_trading_day", lambda _dt: True)
    monkeypatch.setattr(rebalancer, "_enqueue_trigger", fake_enqueue_trigger)

    async def fake_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    async def fake_price_provider():
        return {"SPY": 500.0}

    rebalancer._running = True
    asyncio.run(rebalancer._schedule_loop(current_prices_provider=fake_price_provider))

    assert captured["prices"] == {"SPY": 500.0}
    assert isinstance(captured["as_of_timestamp"], datetime)


def test_execute_daily_trades_counts_only_filled_orders(monkeypatch) -> None:
    """Rebalancer summary should report filled order count, not all generated orders."""
    rebalancer = _new_rebalancer()
    rebalancer._models = {"SPY": {}}

    rebalancer._pipeline_data_loaded = True
    rebalancer._returns = {"SPY": []}
    rebalancer._state_probs = {"SPY": []}
    rebalancer._folds_per_asset = {"SPY": []}
    rebalancer._states = {"SPY": []}

    class _FakeConstructor:
        def __init__(self, *_args, **_kwargs):
            pass

        @staticmethod
        def construct(**_kwargs):
            return {
                "braked_positions": pd.DataFrame(
                    {"SPY": [0.5]},
                    index=pd.to_datetime(["2020-01-02"]),
                )
            }

    class _Config:
        @staticmethod
        def total_cost_bps(_ticker):
            return 10.0

    rebalancer.config = _Config()

    monkeypatch.setattr("regime.simulation.rebalancer.PortfolioConstructor", _FakeConstructor)
    monkeypatch.setattr(
        rebalancer,
        "_generate_orders_strict",
        lambda *args, **kwargs: [{"ticker": "SPY", "target_position": 0.5, "current_position": 0.0}],
    )
    monkeypatch.setattr(
        "regime.simulation.rebalancer.execute_paper",
        lambda *args, **kwargs: [{"status": "SKIPPED_NO_PRICE"}],
    )

    result = asyncio.run(rebalancer.execute_daily_trades(current_prices=None))

    assert result["n_orders"] == 1
    assert result["n_executed"] == 0


def test_execute_daily_trades_selects_positions_as_of_timestamp(monkeypatch) -> None:
    """As-of selection should use the latest braked position at or before cutoff date."""
    rebalancer = _new_rebalancer()
    rebalancer._models = {"SPY": {}}

    rebalancer._pipeline_data_loaded = True
    rebalancer._returns = {"SPY": []}
    rebalancer._state_probs = {"SPY": []}
    rebalancer._folds_per_asset = {"SPY": []}
    rebalancer._states = {"SPY": []}

    class _FakeConstructor:
        def __init__(self, *_args, **_kwargs):
            pass

        @staticmethod
        def construct(**_kwargs):
            return {
                "braked_positions": pd.DataFrame(
                    {"SPY": [0.10, 0.30]},
                    index=pd.to_datetime(["2020-01-01", "2020-01-02"]),
                )
            }

    captured = {"target_position": None}

    def fake_generate_orders_strict(signals):
        captured["target_position"] = signals["SPY"]["position"]
        return []

    monkeypatch.setattr("regime.simulation.rebalancer.PortfolioConstructor", _FakeConstructor)
    monkeypatch.setattr(rebalancer, "_generate_orders_strict", fake_generate_orders_strict)

    asyncio.run(
        rebalancer.execute_daily_trades(
            current_prices={"SPY": 500.0},
            as_of_timestamp=datetime(2020, 1, 1, 12, 0),
        )
    )

    assert captured["target_position"] == 0.10


def test_execute_daily_trades_returns_empty_when_as_of_precedes_all_positions(monkeypatch) -> None:
    """As-of selection should return no-op when cutoff precedes all constructor dates."""
    rebalancer = _new_rebalancer()
    rebalancer._models = {"SPY": {}}

    rebalancer._pipeline_data_loaded = True
    rebalancer._returns = {"SPY": []}
    rebalancer._state_probs = {"SPY": []}
    rebalancer._folds_per_asset = {"SPY": []}
    rebalancer._states = {"SPY": []}

    class _FakeConstructor:
        def __init__(self, *_args, **_kwargs):
            pass

        @staticmethod
        def construct(**_kwargs):
            return {
                "braked_positions": pd.DataFrame(
                    {"SPY": [0.10]},
                    index=pd.to_datetime(["2020-01-02"]),
                )
            }

    called = {"generate_orders": False}

    def fake_generate_orders_strict(*_args, **_kwargs):
        called["generate_orders"] = True
        return []

    monkeypatch.setattr("regime.simulation.rebalancer.PortfolioConstructor", _FakeConstructor)
    monkeypatch.setattr(rebalancer, "_generate_orders_strict", fake_generate_orders_strict)

    result = asyncio.run(
        rebalancer.execute_daily_trades(
            current_prices={"SPY": 500.0},
            as_of_timestamp=datetime(2020, 1, 1, 12, 0),
        )
    )

    assert result["status"] == "success"
    assert result["n_orders"] == 0
    assert result["n_executed"] == 0
    assert called["generate_orders"] is False


def test_execute_daily_trades_accepts_datetime64us_index_for_as_of_filter(monkeypatch) -> None:
    """As-of filtering should handle datetime64[us] constructor indices without comparison errors."""
    rebalancer = _new_rebalancer()
    rebalancer._models = {"SPY": {}}

    rebalancer._pipeline_data_loaded = True
    rebalancer._returns = {"SPY": []}
    rebalancer._state_probs = {"SPY": []}
    rebalancer._folds_per_asset = {"SPY": []}
    rebalancer._states = {"SPY": []}

    class _FakeConstructor:
        def __init__(self, *_args, **_kwargs):
            pass

        @staticmethod
        def construct(**_kwargs):
            return {
                "braked_positions": pd.DataFrame(
                    {"SPY": [0.10, 0.30]},
                    index=np.array([np.datetime64("2020-01-01T00:00:00.000000"), np.datetime64("2020-01-02T00:00:00.000000")], dtype="datetime64[us]"),
                )
            }

    captured = {"target_position": None}

    def fake_generate_orders_strict(signals):
        captured["target_position"] = signals["SPY"]["position"]
        return []

    monkeypatch.setattr("regime.simulation.rebalancer.PortfolioConstructor", _FakeConstructor)
    monkeypatch.setattr(rebalancer, "_generate_orders_strict", fake_generate_orders_strict)

    result = asyncio.run(
        rebalancer.execute_daily_trades(
            current_prices={"SPY": 500.0},
            as_of_timestamp=datetime(2020, 1, 1, 12, 0),
        )
    )

    assert result["status"] == "success"
    assert captured["target_position"] == 0.10


def test_schedule_loop_uses_simulated_datetime_for_replay_mode(monkeypatch) -> None:
    """Replay scheduling should use provided simulated datetime instead of wall clock date."""
    rebalancer = _new_rebalancer()

    captured = {"dedupe_key": None, "date": None, "as_of_timestamp": None}

    async def fake_enqueue_trigger(*, dedupe_key, trigger_payload):
        captured["dedupe_key"] = dedupe_key
        captured["date"] = trigger_payload["date"]
        captured["as_of_timestamp"] = trigger_payload["as_of_timestamp"]
        rebalancer._running = False
        return {"status": "success", "dedupe_key": dedupe_key}

    async def fake_sleep(_seconds: float) -> None:
        return None

    async def fake_price_provider():
        return {"SPY": 500.0}

    async def fake_trading_datetime_provider():
        return datetime(2020, 1, 2, 10, 0)

    monkeypatch.setattr(rebalancer, "_is_trading_day", lambda _dt: True)
    monkeypatch.setattr(rebalancer, "_enqueue_trigger", fake_enqueue_trigger)
    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    rebalancer._running = True
    asyncio.run(
        rebalancer._schedule_loop(
            current_prices_provider=fake_price_provider,
            trading_datetime_provider=fake_trading_datetime_provider,
        )
    )

    assert captured["dedupe_key"] == "scheduled:2020-01-02:09:30"
    assert captured["date"] == "2020-01-02"
    assert captured["as_of_timestamp"] == datetime(2020, 1, 2, 10, 0)


def test_schedule_loop_triggers_for_daily_replay_bars_before_schedule_time(monkeypatch) -> None:
    """Daily replay bars at midnight should still trigger one rebalance for that trading day."""
    rebalancer = _new_rebalancer()

    captured = {"dedupe_key": None, "date": None, "as_of_timestamp": None}

    async def fake_enqueue_trigger(*, dedupe_key, trigger_payload):
        captured["dedupe_key"] = dedupe_key
        captured["date"] = trigger_payload["date"]
        captured["as_of_timestamp"] = trigger_payload["as_of_timestamp"]
        return {"status": "success", "dedupe_key": dedupe_key}

    async def fake_price_provider():
        return {"SPY": 500.0}

    async def fake_trading_datetime_provider():
        return datetime(2020, 1, 2, 0, 0)

    monkeypatch.setattr(rebalancer, "_is_trading_day", lambda _dt: True)
    monkeypatch.setattr(rebalancer, "_enqueue_trigger", fake_enqueue_trigger)

    rebalancer._running = True

    async def run_once():
        task = asyncio.create_task(
            rebalancer._schedule_loop(
                current_prices_provider=fake_price_provider,
                trading_datetime_provider=fake_trading_datetime_provider,
            )
        )
        await asyncio.sleep(0.02)
        rebalancer._running = False
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    asyncio.run(run_once())

    assert captured["dedupe_key"] == "scheduled:2020-01-02:09:30"
    assert captured["date"] == "2020-01-02"
    assert captured["as_of_timestamp"] == datetime(2020, 1, 2, 0, 0)


def test_force_rebalance_returns_summary_contract_shape(monkeypatch) -> None:
    async def _run() -> None:
        rebalancer = _new_rebalancer()
        captured = {"as_of_timestamp": None}

        async def fake_execute_daily_trades(current_prices=None, as_of_timestamp=None):
            captured["as_of_timestamp"] = as_of_timestamp
            return {
                "status": "success",
                "n_orders": 2,
                "n_executed": 1,
                "n_skipped": 1,
                "executed": [
                    {"status": "FILLED_PAPER"},
                    {"status": "SKIPPED_NO_PRICE"},
                ],
            }

        monkeypatch.setattr(rebalancer, "execute_daily_trades", fake_execute_daily_trades)

        rebalancer._running = True
        worker = asyncio.create_task(rebalancer._drain_trigger_queue())
        try:
            as_of_timestamp = datetime(2020, 1, 2, 9, 31)
            summary = await rebalancer.force_rebalance(
                current_prices={"SPY": 500.0},
                as_of_timestamp=as_of_timestamp,
            )
        finally:
            rebalancer._running = False
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

        assert summary["status"] == "success"
        assert summary["n_orders"] == 2
        assert summary["n_executed"] == 1
        assert summary["n_skipped"] == 1
        assert [item["status"] for item in summary["executed"]] == [
            "FILLED_PAPER",
            "SKIPPED_NO_PRICE",
        ]
        assert captured["as_of_timestamp"] == datetime(2020, 1, 2, 9, 31)

    asyncio.run(_run())
