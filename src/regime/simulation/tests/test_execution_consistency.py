"""Regression tests for execution/valuation consistency."""

import asyncio
import math
from datetime import datetime

import pytest

from regime.simulation.rebalancer import DailyRebalancer
from regime.simulation.valuator import PortfolioValuator
from regime.trading.execution import execute_paper
from regime.trading.state import TradingState


CLI_PARITY_NUMERIC_TOLERANCE = 1e-9


def test_missing_price_does_not_mutate_positions_or_shares() -> None:
    """Unavailable or invalid prices must not mutate holdings state."""
    state = TradingState(
        positions={"RTX": 0.5, "IBM": 0.4},
        shares={"RTX": 100.0, "IBM": 50.0},
        cash=10000.0,
        equity=100000.0,
        peak_equity=100000.0,
        entry_prices={"RTX": 100.0, "IBM": 200.0},
    )

    orders = [
        {
            "ticker": "RTX",
            "target_position": 0.0,
            "current_position": 0.5,
            "action": "SELL",
            "delta": -0.5,
        },
        {
            "ticker": "IBM",
            "target_position": 0.0,
            "current_position": 0.4,
            "action": "SELL",
            "delta": -0.4,
        },
    ]

    original_positions = dict(state.positions)
    original_shares = dict(state.shares)
    original_cash = state.cash
    original_entry_prices = dict(state.entry_prices)
    original_total_trades = state.total_trades

    executed = execute_paper(
        orders,
        state,
        prices={"RTX": math.nan, "IBM": None},
    )

    assert all(item["status"] == "SKIPPED_NO_PRICE" for item in executed)
    assert state.positions == original_positions
    assert state.shares == original_shares
    assert state.cash == original_cash
    assert state.entry_prices == original_entry_prices
    assert state.total_trades == original_total_trades


def test_execution_summary_counts_only_filled_orders() -> None:
    """Execution summary n_executed should count only FILLED_PAPER entries."""
    state = TradingState(
        positions={"RTX": 0.5, "IBM": 0.4},
        shares={"RTX": 100.0, "IBM": 50.0},
        cash=10000.0,
        equity=100000.0,
        peak_equity=100000.0,
        entry_prices={"RTX": 100.0, "IBM": 200.0},
    )

    orders = [
        {
            "ticker": "RTX",
            "target_position": 0.0,
            "current_position": 0.5,
            "action": "SELL",
            "delta": -0.5,
        },
        {
            "ticker": "IBM",
            "target_position": 0.0,
            "current_position": 0.4,
            "action": "SELL",
            "delta": -0.4,
        },
    ]

    # Rebalancer summary logic should count only filled orders.
    rebalancer = object.__new__(DailyRebalancer)
    rebalancer._models = {"loaded": True}

    class _Config:
        @staticmethod
        def total_cost_bps(_ticker):
            return 10.0

    rebalancer.config = _Config()
    rebalancer.portfolio_config = object()
    rebalancer.trading_state = state

    rebalancer._pipeline_data_loaded = True
    rebalancer._returns = {"RTX": [], "IBM": []}
    rebalancer._state_probs = {"RTX": [], "IBM": []}
    rebalancer._folds_per_asset = {"RTX": [], "IBM": []}
    rebalancer._states = {"RTX": [], "IBM": []}

    class _FakeConstructor:
        def __init__(self, *_args, **_kwargs):
            pass

        @staticmethod
        def construct(**_kwargs):
            return {
                "braked_positions": pytest.importorskip("pandas").DataFrame(
                    {"RTX": [0.0], "IBM": [0.0]},
                    index=pytest.importorskip("pandas").to_datetime(["2020-01-02"]),
                )
            }

    from regime.simulation import rebalancer as rebalancer_module

    original_constructor = rebalancer_module.PortfolioConstructor
    try:
        rebalancer_module.PortfolioConstructor = _FakeConstructor
        rebalancer._generate_orders_strict = lambda *_args, **_kwargs: orders
        summary = asyncio.run(
            DailyRebalancer.execute_daily_trades(
                rebalancer,
                current_prices={"RTX": 110.0, "IBM": None},
            )
        )
    finally:
        rebalancer_module.PortfolioConstructor = original_constructor

    assert summary["status"] == "success"
    assert summary["n_orders"] == 2
    assert summary["n_executed"] == 1
    assert summary["n_skipped"] == 1
    assert [item["status"] for item in summary["executed"]] == [
        "FILLED_PAPER",
        "SKIPPED_NO_PRICE",
    ]


def test_valuation_remains_consistent_after_unfilled_orders() -> None:
    """Unfilled orders should preserve existing shares for valuation."""
    state = TradingState(
        positions={"RTX": 0.5, "IBM": 0.4},
        shares={"RTX": 100.0, "IBM": 50.0},
        cash=10000.0,
        equity=100000.0,
        peak_equity=100000.0,
        entry_prices={"RTX": 100.0, "IBM": 200.0},
    )
    prices = {"RTX": 110.0, "IBM": 220.0}

    orders = [
        {
            "ticker": "RTX",
            "target_position": 0.0,
            "current_position": 0.5,
            "action": "SELL",
            "delta": -0.5,
        },
        {
            "ticker": "IBM",
            "target_position": 0.0,
            "current_position": 0.4,
            "action": "SELL",
            "delta": -0.4,
        },
    ]

    execute_paper(orders, state, prices={"RTX": None, "IBM": math.nan})

    valuator = PortfolioValuator(throttle_interval=0.0)
    portfolio_state = asyncio.run(
        valuator.calculate_portfolio_state(state, prices, force_update=True)
    )

    expected_equity = 10000.0 + (100.0 * 110.0) + (50.0 * 220.0)
    assert portfolio_state.equity == expected_equity


def test_execute_paper_accepts_real_numeric_scalar_prices() -> None:
    """Paper execution should accept real numeric scalar price types."""
    np = pytest.importorskip("numpy")
    state = TradingState(
        positions={"RTX": 0.0},
        shares={"RTX": 0.0},
        cash=10000.0,
        equity=100000.0,
        peak_equity=100000.0,
        entry_prices={},
    )

    orders = [
        {
            "ticker": "RTX",
            "target_position": 0.2,
            "current_position": 0.0,
            "action": "BUY",
            "delta": 0.2,
        }
    ]

    executed = execute_paper(orders, state, prices={"RTX": np.float64(100.0)})

    assert executed[0]["status"] == "FILLED_PAPER"
    assert state.positions["RTX"] == 0.2
    assert state.shares["RTX"] == 200.0


def test_valuator_uses_supplied_as_of_timestamp_for_snapshot_time() -> None:
    """Portfolio snapshots should use simulated as-of timestamps when provided."""
    state = TradingState(
        positions={"SPY": 0.5},
        shares={"SPY": 100.0},
        cash=10000.0,
        equity=100000.0,
        peak_equity=100000.0,
        entry_prices={"SPY": 100.0},
    )
    valuator = PortfolioValuator(throttle_interval=0.0)
    as_of_timestamp = datetime(2020, 1, 2, 9, 31)

    portfolio_state = asyncio.run(
        valuator.calculate_portfolio_state(
            state,
            {"SPY": 110.0},
            force_update=True,
            as_of_timestamp=as_of_timestamp,
        )
    )

    assert portfolio_state.timestamp == as_of_timestamp


def test_cli_parity_live_matches_cli_fixture_outputs() -> None:
    """Golden parity: live chain matches deterministic CLI fixture-style outputs."""
    state = TradingState(
        positions={"RTX": 0.2, "IBM": 0.1},
        shares={"RTX": 200.0, "IBM": 50.0},
        cash=70000.0,
        equity=100000.0,
        peak_equity=100000.0,
        entry_prices={"RTX": 95.0, "IBM": 180.0},
    )

    orders = [
        {
            "ticker": "RTX",
            "target_position": 0.3,
            "current_position": 0.2,
            "action": "BUY",
            "delta": 0.1,
        },
        {
            "ticker": "IBM",
            "target_position": 0.0,
            "current_position": 0.1,
            "action": "SELL",
            "delta": -0.1,
        },
        {
            "ticker": "TSLA",
            "target_position": 0.2,
            "current_position": 0.0,
            "action": "BUY",
            "delta": 0.2,
        },
    ]
    execution_prices = {"RTX": 110.0, "IBM": None, "TSLA": 200.0}

    executed = execute_paper(orders, state, prices=execution_prices)
    n_executed = sum(1 for item in executed if item["status"] == "FILLED_PAPER")
    n_skipped = len(executed) - n_executed

    # Fixed parity fixture for counts and statuses.
    assert [item["status"] for item in executed] == [
        "FILLED_PAPER",
        "SKIPPED_NO_PRICE",
        "FILLED_PAPER",
    ]
    assert n_executed == 2
    assert n_skipped == 1

    valuation_prices = {"RTX": 112.0, "IBM": 205.0, "TSLA": 198.0}
    portfolio_state = asyncio.run(
        PortfolioValuator(throttle_interval=0.0).calculate_portfolio_state(
            state,
            valuation_prices,
            force_update=True,
        )
    )

    # Fixed parity fixture for numeric outputs with explicit tolerance.
    expected = {
        "equity": 102595.45454545454,
        "cash": 42000.0,
        "market_value": 60595.454545454544,
        "total_pnl": 2595.454545454544,
    }
    assert portfolio_state.equity == pytest.approx(expected["equity"], abs=CLI_PARITY_NUMERIC_TOLERANCE)
    assert portfolio_state.cash == pytest.approx(expected["cash"], abs=CLI_PARITY_NUMERIC_TOLERANCE)
    assert portfolio_state.market_value == pytest.approx(expected["market_value"], abs=CLI_PARITY_NUMERIC_TOLERANCE)
    assert portfolio_state.total_pnl == pytest.approx(expected["total_pnl"], abs=CLI_PARITY_NUMERIC_TOLERANCE)
