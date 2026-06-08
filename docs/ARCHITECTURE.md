# System Architecture

## Overview

The HMM Regime Trading System is a modular quantitative trading platform that uses Hidden Markov Models to classify market regimes and make allocation decisions. The system is built with Python 3.12+ and provides both CLI and web interfaces.

## High-Level Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Data Layer    │    │  Strategy Core  │    │   Interface     │
│                 │    │                 │    │                 │
│ • Market Data   │───▶│ • HMM Classifier│───▶│ • CLI Commands  │
│ • Price Cache   │    │ • Walk Forward  │    │ • Web Dashboard │
│ • Feature Eng   │    │ • Portfolio Opt │    │ • Real-time API │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Persistence   │    │   Execution     │    │   Monitoring    │
│                 │    │                 │    │                 │
│ • State Files   │    │ • Paper Trading │    │ • Visualizations│
│ • Model Cache   │    │ • Order Mgmt    │    │ • Metrics       │
│ • Results Store │    │ • Risk Controls │    │ • Alerts        │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## Core Modules

### 1. Data Layer (`src/regime/utils/`)

**Purpose**: Market data acquisition, processing, and feature engineering.

**Key Components**:
- `data.py` - Data loading with MiniFold pattern and yfinance integration
- `features.py` - 35 technical indicators and regime features
- Market data validation and cleaning

**Data Flow**:
```
Raw OHLCV → Feature Engineering → Technical Indicators → HMM Features
```

### 2. Strategy Core (`src/regime/core/`)

**Purpose**: HMM training, regime classification, and portfolio optimization.

**Key Components**:
- `classifier.py` - 3-state Gaussian HMM regime classifier
- `walk_forward.py` - Time series cross-validation with no look-ahead bias
- `evaluator.py` - Performance metrics and model validation
- `smoothing.py` - Regime transition smoothing

**Architecture**:
```
Historical Data
     ↓
Walk-Forward Validation
     ↓
HMM Training (1008d window)
     ↓
Regime Classification
     ↓
Portfolio Construction
```

### 3. Portfolio Management (`src/regime/portfolio/`)

**Purpose**: Position sizing, allocation, and risk management.

**Pipeline Stages**:
1. **Probability Sizing** - Position = P(bull_regime) × vol_scalar
2. **Volatility Targeting** - 10% annualized volatility per asset
3. **Alpha Weighting** - Cross-sectional regime alpha scores
4. **Risk Parity** - Inverse volatility weighting
5. **Momentum Overlay** - 63-day cross-sectional momentum
6. **Drawdown Protection** - 3-tier brake system (10%/20%/30%)

### 4. Trading Engine (`src/regime/trading/`)

**Purpose**: Live trading, paper execution, and state management.

**Components**:
- `signals.py` - Daily signal generation from HMM models
- `orders.py` - Order creation and sizing logic
- `execution.py` - Paper trading with realistic execution
- `monitoring.py` - Kill switches and portfolio health
- `state.py` - Persistent trading state across sessions

### 5. Real-Time Simulation (`src/regime/simulation/`)

**Purpose**: Real-time portfolio monitoring and continuous market data updates.

**Architecture**:
```
Market Data Engine (every minute)
     ↓
Price Cache (thread-safe)
     ↓
Portfolio Valuator (throttled 2x/sec)
     ↓
WebSocket Broadcast → Web Dashboard
CLI Display ← State Updates
```

### 6. Web API (`src/regime/api/`)

**Purpose**: FastAPI backend for web dashboard.

**Endpoints**:
- `/api/simulation/run` - Start simulations
- `/api/portfolio` - Portfolio data and metrics
- `/api/assets/{ticker}/` - Asset-specific data
- `/api/trades` - Trade history
- `/ws/simulation/{id}` - WebSocket for real-time updates

### 7. Frontend Dashboard (`dashboard/`)

**Purpose**: React-based web interface for interactive analysis.

**Features**:
- Simulation configuration and execution
- Real-time portfolio monitoring
- Regime visualization and heatmaps
- Position tracking and trade history
- Performance metrics and charts

## Data Flow

### Backtesting Pipeline

```
1. Data Acquisition
   yfinance → OHLCV data → Validation → Storage

2. Feature Engineering
   OHLCV → 35 Technical Features → Normalization → Feature Matrix

3. Walk-Forward Validation
   Split Data → Train HMM → Test Predictions → Aggregate Results
   ├── Train Window: 1008 days (expanding)
   ├── Test Window: 126 days
   ├── Embargo: 5 days
   └── Step: 63 days

4. Portfolio Construction
   Regime Probabilities → Position Sizing → Risk Management → Final Positions

5. Performance Evaluation
   Positions → Returns → Metrics → Visualization
```

### Real-Time Trading

```
1. Market Data Updates
   Live Prices → Price Cache → Portfolio Valuation

2. Daily Rebalancing (9:30 AM)
   Load Models → Generate Signals → Create Orders → Execute Trades

3. Continuous Monitoring
   Portfolio State → Risk Checks → Kill Switches → Alerts
```

## Configuration System

### MasterConfig (`src/regime/config.py`)

Central configuration with validation using Pydantic:

```python
@dataclass
class MasterConfig:
    # Data settings
    tickers: List[str]
    start_date: str
    end_date: str

    # HMM parameters
    n_states: int = 3
    train_window: int = 1008
    test_window: int = 126

    # Portfolio settings
    initial_capital: float = 100000
    vol_target: float = 0.10
    max_leverage: float = 1.5
```

### Configuration Presets

- **equities.yaml** - 10 large-cap stocks
- **multi.yaml** - 20 diversified assets
- **survivorship.yaml** - 49 assets including underperformers

## Performance Characteristics

### Computational Complexity

- **HMM Training**: O(T × N² × D) per asset
  - T: Time series length
  - N: Number of states (3)
  - D: Feature dimensions (35)

- **Walk-Forward**: O(n_splits × training_complexity)
- **Portfolio Construction**: O(n_assets × n_periods)

### Resource Requirements

| Component | Memory | CPU | Storage |
|-----------|--------|-----|---------|
| Feature Engineering | ~200MB | Low | Minimal |
| HMM Training | ~500MB | High | 1MB/model |
| Portfolio Backtest | ~100MB | Medium | 10-50MB |
| Real-time Simulation | ~150MB | Low | 1MB/day |

### Scalability Limits

- **Assets**: Tested with 50, can handle 100+
- **History**: 10+ years of daily data
- **Real-time**: Minute-level updates for 50+ assets
- **Concurrent Users**: Single-user focused

## Security & Risk Management

### Financial Risk Controls

1. **Drawdown Protection**
   - 10% exposure reduction at 10% drawdown
   - 50% exposure reduction at 20% drawdown
   - 90% exposure reduction at 30% drawdown

2. **Position Limits**
   - Maximum 1.5x leverage per asset
   - Maximum 20% allocation to single asset
   - Volatility targeting with risk budgeting

3. **Kill Switches**
   - Portfolio drawdown > 20%
   - Model confidence < threshold
   - Data quality issues

### Technical Security

- **No External Dependencies** for sensitive operations
- **Local Execution Only** - no cloud requirements
- **Paper Trading** - no real money at risk
- **State Validation** - comprehensive input checking

## Integration Points

### External APIs

- **yfinance** - Historical and real-time market data
- **FastAPI** - Web API framework
- **WebSocket** - Real-time communication

### File System

```
regime/
├── output/                 # Pipeline results
│   ├── models/            # Trained HMM models
│   ├── regime_results.csv # Main results
│   └── *.png              # Visualizations
├── logs/                  # Application logs
└── .regime_state/         # Trading state persistence
```

## Development Workflow

### Adding New Features

1. **Create Module** in appropriate subpackage
2. **Add Configuration** to MasterConfig if needed
3. **Write Tests** in corresponding test directory
4. **Update CLI** entry points if applicable
5. **Add Documentation** to relevant docs

### Testing Strategy

- **Unit Tests** - Individual component testing
- **Integration Tests** - End-to-end pipeline testing
- **Robustness Tests** - Stability across different conditions
- **Performance Tests** - Memory and speed validation

## Future Architectural Considerations

### Planned Enhancements

1. **Multi-Strategy Support**
   - Plugin architecture for strategy modules
   - Strategy performance comparison
   - Dynamic allocation between strategies

2. **Enhanced Data Sources**
   - Multiple data provider integration
   - Alternative data sources (sentiment, options)
   - Real-time news and events

3. **Production Trading**
   - Broker API integration (IBKR, Alpaca)
   - Live order management
   - Compliance and regulatory reporting

4. **Distributed Computing**
   - Multi-asset parallel processing
   - Cloud deployment options
   - Horizontal scaling patterns