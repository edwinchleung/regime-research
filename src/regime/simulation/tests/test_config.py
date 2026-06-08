"""
Tests for SimulationConfig.
"""

import pytest

from regime.simulation.config import SimulationConfig


def test_default_config():
    """Test default configuration values."""
    config = SimulationConfig()

    assert config.mode == "historical"
    assert config.data_source == "yahoo"
    assert config.update_interval == 60
    assert config.throttle_interval == 0.5
    assert config.trading_schedule == "09:30"
    assert config.realism_level == "simple"
    assert config.initial_capital == 100000.0


def test_config_validation():
    """Test configuration validation."""
    config = SimulationConfig()
    config.validate()  # Should not raise

    # Test invalid mode
    config.mode = "invalid"
    with pytest.raises(ValueError, match="Invalid mode"):
        config.validate()

    # Test invalid realism level
    config.mode = "historical"
    config.realism_level = "invalid"
    with pytest.raises(ValueError, match="Invalid realism_level"):
        config.validate()

    # Test invalid update interval
    config.realism_level = "simple"
    config.update_interval = 0
    with pytest.raises(ValueError, match="update_interval must be >= 1"):
        config.validate()

    # Test invalid throttle interval
    config.update_interval = 60
    config.throttle_interval = -0.1
    with pytest.raises(ValueError, match="throttle_interval must be between 0.0 and 10.0 seconds"):
        config.validate()

    # Test invalid drawdown threshold
    config.throttle_interval = 0.5
    config.max_drawdown_threshold = 1.5
    with pytest.raises(ValueError, match="max_drawdown_threshold must be between 0 and 1"):
        config.validate()


def test_custom_config():
    """Test custom configuration."""
    config = SimulationConfig(
        mode="live",
        data_source="alphavantage",
        tickers=["AAPL", "MSFT"],
        update_interval=30,
        trading_schedule="16:00",
        realism_level="advanced",
        initial_capital=50000.0,
    )

    assert config.mode == "live"
    assert config.data_source == "alphavantage"
    assert config.tickers == ["AAPL", "MSFT"]
    assert config.update_interval == 30
    assert config.trading_schedule == "16:00"
    assert config.realism_level == "advanced"
    assert config.initial_capital == 50000.0

    config.validate()  # Should not raise