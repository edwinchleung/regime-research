from regime.simulation.config import SimulationConfig
from regime.simulation.engine import _prepare_trading_state_for_mode
from regime.trading.state import TradingState


def test_historical_mode_starts_from_flat_initial_capital_state() -> None:
    loaded = TradingState(
        positions={"AAPL": 0.5},
        shares={"AAPL": 100.0},
        entry_prices={"AAPL": 200.0},
        equity=0.0,
        cash=0.0,
        peak_equity=100000.0,
    )
    config = SimulationConfig(mode="historical", initial_capital=250000.0)

    prepared = _prepare_trading_state_for_mode(loaded, config)

    assert prepared.positions == {}
    assert prepared.shares == {}
    assert prepared.entry_prices == {}
    assert prepared.cash == 250000.0
    assert prepared.equity == 250000.0
    assert prepared.peak_equity == 250000.0


def test_live_mode_recovers_from_impossible_zero_equity_with_positions() -> None:
    loaded = TradingState(
        positions={"AAPL": 0.4},
        shares={"AAPL": 50.0},
        entry_prices={"AAPL": 150.0},
        equity=0.0,
        cash=0.0,
        peak_equity=100000.0,
    )
    config = SimulationConfig(mode="live", initial_capital=120000.0)

    prepared = _prepare_trading_state_for_mode(loaded, config)

    assert prepared.positions == {}
    assert prepared.shares == {}
    assert prepared.entry_prices == {}
    assert prepared.cash == 120000.0
    assert prepared.equity == 120000.0
    assert prepared.peak_equity == 120000.0
