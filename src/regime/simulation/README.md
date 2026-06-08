# Real-Time Trading Simulation

Real-time portfolio monitoring and paper trading system for the HMM regime strategy.

## Features

- **Real-time portfolio valuation**: Continuous equity, PnL, and drawdown monitoring
- **Daily HMM-based rebalancing**: Scheduled trading decisions using existing regime classification
- **Multiple data modes**: Historical replay, live data feeds, or backtesting
- **Configurable execution**: Simple to advanced realism levels
- **CLI interface**: Command-line monitoring and control
- **Web dashboard**: Real-time visualization (coming soon)

## Quick Start

```bash
# Install package
uv pip install -e ".[dev]"

# Run simulation in replay mode (historical data at real-time speed)
regime-simulate --mode replay --config multi

# Run with live data
regime-simulate --mode live --config multi

# Run historical backtest
regime-simulate --mode historical --backtest-start 2023-01-01 --backtest-end 2024-01-01
```

## Usage

### Basic Commands

```bash
# Replay mode with default settings
regime-simulate --mode replay

# Live mode with specific tickers
regime-simulate --mode live --tickers AAPL MSFT GOOGL

# Historical mode with custom date range
regime-simulate --mode historical \\
    --backtest-start 2022-01-01 \\
    --backtest-end 2023-12-31 \\
    --replay-speed 10.0  # 10x speed

# Custom trading schedule (execute at market close)
regime-simulate --mode replay --trading-schedule 16:00

# Advanced execution realism
regime-simulate --mode replay --realism advanced
```

### Configuration Options

```
--mode              Simulation mode: historical | live | replay
--config            Asset universe: equities | multi
--capital           Initial capital (default: 100000)
--update-interval   Market data update interval in seconds (default: 60)
--trading-schedule  Daily trading time HH:MM in ET (default: 09:30)
--realism           Execution realism: simple | basic | advanced
--quiet             Suppress CLI output
```

## Architecture

### Components

1. **MarketDataEngine**: Fetches minute-bar data from various sources
2. **PriceCache**: Thread-safe storage for latest prices and history
3. **PortfolioValuator**: Real-time equity and PnL calculations (throttled)
4. **DailyRebalancer**: Scheduled HMM-based trading decisions
5. **SimulationEngine**: Main orchestrator coordinating all components

### Data Flow

```
MarketDataEngine (every minute)
    ↓
PriceCache (thread-safe storage)
    ↓
PortfolioValuator (throttled, max 2x/second)
    ↓
CLI/Web UI (real-time updates)

DailyRebalancer (scheduled, e.g., 9:30 AM)
    ↓
HMM Signals → Orders → Execute → Update Positions
```

## Integration with Existing System

The simulation extends the existing trading system:

- **Reuses** `TradingState` for persistence
- **Reuses** `compute_daily_signals()` for HMM regime classification
- **Reuses** `generate_orders()` and `execute_paper()` for trading logic
- **Extends** with real-time portfolio monitoring

## Examples

### Monitor Portfolio in Real-Time

```bash
# Start simulation and watch portfolio updates
regime-simulate --mode replay --config multi

# Output shows:
# - Current equity and PnL
# - Drawdown percentage
# - Active positions
# - Top holdings
```

### Backtest with Historical Data

```bash
# Run full year backtest at 10x speed
regime-simulate \\
    --mode historical \\
    --backtest-start 2023-01-01 \\
    --backtest-end 2023-12-31 \\
    --replay-speed 10.0
```

### Paper Trading with Live Data

```bash
# Connect to live market data
regime-simulate --mode live --config multi

# Trades execute at 9:30 AM ET daily
# Portfolio updates every minute
```

## Development

### Running Tests

```bash
pytest src/regime/simulation/tests/
```

### Adding New Data Sources

Extend `MarketDataEngine._fetch_live_price()` to support additional providers:

```python
async def _fetch_live_price(self, ticker: str) -> Optional[Dict]:
    if self.data_source == "alphavantage":
        # Implement Alpha Vantage fetching
        pass
    elif self.data_source == "custom":
        # Implement custom data source
        pass
```

## Troubleshooting

### No Data Loading

- Check internet connection for live mode
- Verify ticker symbols are valid
- For historical mode, yfinance limits minute data to last 7-30 days

### Kill Switch Triggered

- Drawdown exceeded 20% threshold
- Review positions and risk management
- Manually reset state file to continue

### High Memory Usage

- Reduce `max_history` in PriceCache (default: 1000 bars)
- Use fewer tickers
- Clear cache periodically

## Future Enhancements

- [ ] WebSocket integration for web dashboard
- [ ] Advanced execution models (slippage, market impact)
- [ ] Multiple data source support (Alpha Vantage, IEX, etc.)
- [ ] Holiday calendar for trading days
- [ ] Performance analytics and reporting
- [ ] Multi-timeframe regime updates

## See Also

- [Design Document](../../REAL_TIME_SIMULATION_DESIGN.md) - Complete architecture and design decisions
- [Main README](../../README.md) - Overall project documentation
- [Trading Module](../trading/) - Existing batch trading system