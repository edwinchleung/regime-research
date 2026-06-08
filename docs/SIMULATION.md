# Real-Time Simulation Guide

## Overview

The real-time simulation system transforms your HMM regime strategy from a daily batch process into a continuous monitoring and trading platform. It provides minute-by-minute portfolio updates, scheduled rebalancing, and live risk management.

## Core Concepts

### Simulation Modes

| Mode | Data Source | Use Case | Market Hours Required |
|------|-------------|----------|----------------------|
| `historical` | Historical data | Fast backtesting | No |
| `replay` | Historical data at real-time speed | Strategy validation | No |
| `live` | Live market feeds | Paper trading | Yes |

### Data Flow

```
Market Data (1-minute bars)
     ↓
Price Cache (thread-safe storage)
     ↓
Portfolio Valuator (throttled updates)
     ↓
Real-time Display (CLI/WebSocket)

Daily at 9:30 AM:
HMM Models → Signal Generation → Order Creation → Paper Execution
```

## Getting Started

### Prerequisites

1. **Trained Models**: Run `regime-pipeline` first to train HMM models
2. **Package Installation**: `uv pip install -e ".[dev]"`
3. **Market Data**: Historical data for replay mode, live data for live mode

### Basic Usage

```bash
# Start real-time replay simulation
regime-simulate --mode replay --config multi

# Paper trade with live data (during market hours)
regime-simulate --mode live --config multi

# Fast historical backtest
regime-simulate --mode historical \
    --backtest-start 2023-01-01 \
    --backtest-end 2023-12-31 \
    --replay-speed 10.0
```

## Simulation Modes

### Historical Mode

**Purpose**: Fast backtesting over historical date ranges.

```bash
regime-simulate --mode historical \
    --backtest-start 2022-01-01 \
    --backtest-end 2023-12-31 \
    --config survivorship
```

**Features**:
- Process historical data as fast as possible
- No real-time delays or waiting
- Ideal for parameter testing and optimization
- Complete backtest in seconds/minutes

**Limitations**:
- No real-time experience
- Limited to available historical data
- May not reflect live trading conditions

### Replay Mode

**Purpose**: Historical data replayed at real-time speed for realistic simulation.

```bash
regime-simulate --mode replay \
    --config multi \
    --replay-speed 1.0 \
    --trading-schedule 09:30
```

**Features**:
- Realistic timing experience
- Configurable speed (1.0 = real-time, 2.0 = 2x speed)
- Scheduled daily rebalancing
- Continuous portfolio monitoring
- Perfect for strategy validation

**Use Cases**:
- Test strategy behavior during specific market conditions
- Validate real-time monitoring systems
- Training for live trading
- Demo presentations

### Live Mode

**Purpose**: Real-time trading simulation with live market data.

```bash
regime-simulate --mode live \
    --config equities \
    --capital 50000
```

**Features**:
- Live market data from Yahoo Finance
- Real-time portfolio valuation
- Actual market timing and gaps
- True paper trading experience

**Requirements**:
- Market hours (typically 9:30 AM - 4:00 PM ET)
- Internet connection
- Active market data feeds

## Configuration Options

### Asset Selection

```bash
# Use predefined configuration
regime-simulate --mode replay --config multi

# Custom ticker list
regime-simulate --mode replay \
    --tickers AAPL MSFT GOOGL NVDA TSLA

# Mixed approach
regime-simulate --mode replay \
    --config equities \
    --additional-tickers AMZN META
```

### Timing Parameters

```bash
# Custom trading schedule
regime-simulate --mode replay \
    --trading-schedule 16:00  # Execute at market close

# Custom replay speed
regime-simulate --mode replay \
    --replay-speed 5.0  # 5x faster than real-time

# Custom date range for historical mode
regime-simulate --mode historical \
    --backtest-start 2020-03-01 \
    --backtest-end 2020-06-01  # COVID crash period
```

### Portfolio Settings

```bash
# Custom starting capital
regime-simulate --mode replay \
    --capital 250000

# Advanced settings (via config modification)
# Edit configuration files for:
# - Volatility targeting
# - Risk management parameters
# - HMM model parameters
```

## Real-Time Monitoring

### CLI Display

The simulation provides continuous terminal updates:

```
============================================================
Real-Time Portfolio Status - 14:30:15
============================================================
Equity:        $   105,432.10  (+5.43%)
Cash:          $    25,000.00
Market Value:  $    80,432.10
Unrealized:    $     5,432.10
Total PnL:     $     5,432.10
Drawdown:           3.25%
Positions:              12
Exposure:            0.95x

Regime Distribution:
  Bull    : 8 assets  (67%)
  Range   : 3 assets  (25%)
  Crisis  : 1 assets  (8%)

Top Positions:
  AAPL   $   15,234 ( 15.2%)  🟢
  MSFT   $   12,890 ( 12.9%)  🟢
  GOOGL  $   10,543 ( 10.5%)  🟡

Recent Activity:
  14:30 - Portfolio revaluation complete
  09:30 - Daily rebalance executed
  09:29 - HMM signals generated
```

### Update Frequency

- **Price Updates**: Every minute during market hours
- **Portfolio Valuation**: Throttled to 2x per second maximum
- **Display Refresh**: Every 5 seconds
- **Trading Decisions**: Once daily at scheduled time

## Daily Rebalancing

### Process Flow

```
Daily at 9:30 AM (configurable):

1. Load Trained Models
   - HMM models for each asset
   - Feature engineering parameters
   - Portfolio optimization settings

2. Generate Signals
   - Compute latest features from price data
   - Run HMM forward algorithm for regime probabilities
   - Calculate regime-based alpha scores

3. Construct Portfolio
   - Probability-based position sizing
   - Volatility targeting and risk parity
   - Cross-sectional momentum overlay
   - Apply drawdown protection rules

4. Execute Trades
   - Generate buy/sell orders
   - Paper execution with realistic fills
   - Update position state
   - Log all transactions
```

### Customization

```bash
# Change rebalancing time
regime-simulate --mode replay --trading-schedule 16:00

# Multiple rebalancing times (requires code modification)
# Edit src/regime/simulation/rebalancer.py
```

## Risk Management

### Real-Time Risk Controls

1. **Continuous Drawdown Monitoring**
   - Real-time drawdown calculation
   - Automatic exposure reduction at thresholds
   - Kill switch at 20% drawdown

2. **Position Limits**
   - Maximum allocation per asset
   - Leverage constraints
   - Concentration limits

3. **Data Quality Checks**
   - Stale price detection
   - Missing data handling
   - Outlier filtering

### Drawdown Protection

| Drawdown Level | Action | Exposure |
|----------------|--------|----------|
| < 10% | Normal operation | 100% |
| 10-20% | Reduce risk | 90% |
| 20-30% | Defensive mode | 50% |
| > 30% | Emergency mode | 10% |

### Kill Switch

Automatic trading halt conditions:
- Portfolio drawdown exceeds 20%
- Data feed interruption > 30 minutes
- Model confidence below threshold
- System error or exception

## State Persistence

### Automatic State Saving

The simulation automatically saves state to ensure continuity:

```bash
output/
├── simulation_state.json    # Portfolio positions and cash
├── trading_state.json      # Trading system state
├── price_cache.json        # Recent price history
└── simulation_log.txt      # Execution log
```

### Recovery Process

On restart, the simulation:
1. Loads previous state from JSON files
2. Validates data integrity
3. Resumes from last known position
4. Continues monitoring and trading

### Manual State Management

```bash
# Clear state for fresh start
rm output/simulation_state.json

# Backup current state
cp output/simulation_state.json backup/state_$(date +%Y%m%d).json

# View current state
cat output/simulation_state.json | jq .
```

## Performance Monitoring

### Resource Usage

Typical resource consumption:

| Component | Memory | CPU | Disk I/O |
|-----------|--------|-----|----------|
| Price Cache | 50-100MB | Minimal | Low |
| Portfolio Valuation | 20-50MB | Low | None |
| HMM Inference | 10-20MB | Medium | None |
| WebSocket/CLI | 10-20MB | Minimal | Low |

### Optimization Tips

1. **Reduce Asset Count**: Start with 10-20 assets, scale up gradually
2. **Adjust Cache Size**: Modify `max_history` parameter for memory constraints
3. **Throttle Updates**: Increase update intervals if performance is slow
4. **Close Unused Apps**: Free up system resources for optimal performance

## Integration with Web Dashboard

### WebSocket Integration

The simulation can broadcast real-time updates to the web dashboard:

```bash
# Start dashboard backend (includes simulation)
regime-dashboard

# Access live simulation page
# http://localhost:5173/live
```

### Real-Time Features

- **Live Portfolio Updates**: Equity, P&L, drawdown in web interface
- **Position Monitoring**: Real-time allocation changes
- **System Status**: Connection health and data freshness
- **Manual Controls**: Force rebalance, emergency stop

## Troubleshooting

### Common Issues

**No Market Data**:
```bash
# Check internet connection
ping finance.yahoo.com

# Verify ticker symbols
regime-simulate --mode replay --tickers AAPL --verbose

# Try different data mode
regime-simulate --mode historical --backtest-start 2023-01-01
```

**Models Not Found**:
```bash
# Train models first
regime-pipeline --config multi

# Verify model files exist
ls output/models/
```

**High Memory Usage**:
```bash
# Reduce number of assets
regime-simulate --mode replay --tickers AAPL MSFT GOOGL

# Reduce history window (code modification required)
# Edit max_history in src/regime/simulation/engine.py
```

**Slow Performance**:
```bash
# Increase replay speed
regime-simulate --mode replay --replay-speed 5.0

# Use historical mode for fastest backtesting
regime-simulate --mode historical
```

### Debug Mode

```bash
# Enable verbose logging
regime-simulate --mode replay --config multi --verbose

# Check log files
tail -f logs/simulation.log

# Monitor resource usage
top -p $(pgrep -f regime-simulate)
```

## Advanced Usage

### Custom Data Sources

Modify `src/regime/simulation/market_data.py` to add new data providers:

```python
class CustomDataEngine(MarketDataEngine):
    async def fetch_live_data(self, symbols: List[str]) -> pd.DataFrame:
        # Implement custom data source
        pass
```

### Multiple Simulations

Run multiple simulations with different configurations:

```bash
# Terminal 1
regime-simulate --mode replay --config equities --port 8001

# Terminal 2
regime-simulate --mode replay --config multi --port 8002
```

### Custom Strategies

Extend the rebalancer for custom trading logic:

```python
class CustomRebalancer(DailyRebalancer):
    async def generate_custom_signals(self):
        # Implement custom strategy logic
        pass
```

## Future Enhancements

### Planned Features

1. **Advanced Execution Models**
   - Market impact simulation
   - Slippage modeling
   - Partial fill handling

2. **Multiple Data Sources**
   - Alpha Vantage integration
   - Real-time news feeds
   - Alternative data sources

3. **Enhanced Risk Management**
   - VaR-based position sizing
   - Stress testing
   - Scenario analysis

4. **Multi-Strategy Support**
   - Run multiple strategies simultaneously
   - Strategy performance comparison
   - Dynamic allocation between strategies