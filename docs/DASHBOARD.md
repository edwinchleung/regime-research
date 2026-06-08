# Dashboard Guide

## Overview

The Regime Trading Dashboard is a modern React-based web interface for interactive analysis, simulation management, and real-time portfolio monitoring. It provides an intuitive way to configure strategies, run backtests, and monitor live trading performance.

## Getting Started

### Launch the Dashboard

```bash
# Terminal 1: Start API server
regime-dashboard            # http://localhost:8001

# Terminal 2: Start frontend
cd dashboard
npm run dev                 # http://localhost:5173
```

Access the dashboard at: **http://localhost:5173**

## Dashboard Pages

### 1. Simulation Page

**Purpose**: Configure and run strategy backtests with real-time progress monitoring.

**Features**:
- **Configuration Editor**: Adjust HMM parameters, portfolio settings, and asset selection
- **Preset Configurations**: Quick access to `equities`, `multi`, and `survivorship` configs
- **Real-time Execution**: WebSocket-powered progress updates during simulation
- **Result Preview**: Key metrics displayed immediately upon completion

**Workflow**:
1. Select or customize configuration parameters
2. Click "Run Simulation" to start backtest
3. Monitor progress in real-time
4. Review results in other dashboard pages

**Configuration Options**:
```yaml
# Asset Selection
tickers: [AAPL, MSFT, GOOGL, ...]
start_date: "2020-01-01"
end_date: "2024-12-31"

# HMM Parameters
n_states: 3
train_window: 1008  # ~4 years
test_window: 126    # ~6 months
embargo_days: 5

# Portfolio Settings
initial_capital: 100000
vol_target: 0.10
max_leverage: 1.5
alpha_weight: 0.5
momentum_window: 63
```

### 2. Portfolio Page

**Purpose**: Analyze portfolio performance with detailed metrics and visualizations.

**Key Metrics Cards**:
- **Total Return**: Cumulative performance vs benchmark
- **Sharpe Ratio**: Risk-adjusted return measure
- **Maximum Drawdown**: Worst peak-to-trough decline
- **Volatility**: Annualized return standard deviation
- **Calmar Ratio**: Return/max_drawdown ratio
- **Sortino Ratio**: Downside-adjusted Sharpe

**Visualizations**:
- **Equity Curve**: Portfolio value over time with regime overlays
- **Drawdown Chart**: Running drawdown with brake tier indicators
- **Return Distribution**: Histogram of daily returns
- **Rolling Metrics**: 252-day rolling Sharpe and volatility

**Interactive Features**:
- Toggle between portfolio, benchmark, and alpha (portfolio - benchmark)
- Zoom into specific time periods
- Export charts and data

### 3. Regime Page

**Purpose**: Visualize market regime classification and model outputs.

**Components**:
- **Asset Regime Charts**: Individual price charts with regime band overlays
- **State Probability Charts**: HMM posterior probabilities over time
- **Regime Heatmap**: Multi-asset regime state visualization
- **Transition Matrix**: Regime switching probabilities

**Regime States**:
- 🟢 **Bull Market**: Positive trend, low volatility
- 🟡 **Ranging Market**: Sideways movement, moderate volatility
- 🔴 **Crisis Market**: Negative trend, high volatility

**Analysis Features**:
- Filter by date range and specific assets
- Compare regime classifications across different assets
- Export regime data for external analysis

### 4. Positions Page

**Purpose**: Monitor current and historical position allocations.

**Position Table**:
- **Ticker**: Asset symbol and company name
- **Allocation**: Percentage of portfolio allocated
- **Market Value**: Current position value
- **Regime State**: Current regime classification
- **Alpha Score**: Cross-sectional regime performance score
- **Momentum**: 63-day momentum rank

**Features**:
- Sort by any column (allocation, alpha, momentum)
- Color coding by regime state
- Export position data
- Drill-down to individual asset analysis

### 5. Trades Page

**Purpose**: Review trade history and execution details.

**Trade Log**:
- **Date**: Execution date
- **Ticker**: Asset traded
- **Action**: Buy/Sell/Rebalance
- **Quantity**: Shares/units traded
- **Price**: Execution price
- **Total Value**: Trade size
- **Regime**: Regime state at execution

**Analytics**:
- Trade frequency analysis
- Execution timing distribution
- Regime-based trade performance
- Transaction cost analysis (when applicable)

### 6. Live Simulation (Real-Time)

**Purpose**: Real-time portfolio monitoring during market hours.

**Real-Time Updates**:
- **Portfolio Equity**: Updates every minute
- **Unrealized P&L**: Continuous profit/loss calculation
- **Position Values**: Live market value updates
- **Drawdown**: Real-time risk monitoring

**Control Panel**:
- **Force Rebalance**: Manually trigger HMM-based rebalancing
- **System Status**: Engine health and data connectivity
- **Kill Switch**: Emergency portfolio liquidation
- **Cache Statistics**: Market data freshness

### Live API Contracts and Profile Behavior

Live simulation status/config endpoints use `/api/simulation/...` and return backend-effective metadata:

- `GET /api/simulation/status`
- `POST /api/simulation/update-config`

Status payload contract includes:
- `active_profile` (`cli_parity` or `non_cli_mode`)
- `effective_config` (server-applied runtime config)
- `normalization_warnings` (deterministically ordered by field/code)
- `rejected_or_ignored_params` (field names from warnings)

`update-config` behavior:
- Request schema is strict: unknown fields are rejected with `UNKNOWN_FIELD`.
- `profile` defaults to `cli_parity` when omitted.
- Success responses return `active_profile`, `effective_config`, `normalization_warnings`, and `rejected_or_ignored_params`.
- Error responses return `success=false` with `errors` plus any `normalization_warnings`, and no engine restart is performed.

Default profile semantics:
- `cli_parity` is the default for live dashboard runtime.
- In `cli_parity`, backend enforces `mode=live`, `config_name=survivorship`, `realism_level=simple`.
- In `cli_parity`, `throttle_interval` is fixed at `0.5`; non-default request values are ignored with `IGNORED_IN_PARITY` warnings.
- In `cli_parity`, `backtest_start`, `backtest_end`, and `replay_speed` are ignored in live mode and surfaced in warnings when provided.

Explicit non-CLI behavior:
- Users must explicitly set `profile=non_cli_mode` to allow non-parity experimentation.
- `non_cli_mode` applies global bounds validation (`update_interval`, `throttle_interval`, `replay_speed`, backtest date window rules) instead of parity locks.
- Expected warnings in non-CLI mode are only normalization/coercion warnings when a request actually requires them.

**Display Sections**:
```
Portfolio Summary:
- Equity: $105,432.10
- Cash: $25,000.00
- Market Value: $80,432.10
- Unrealized P&L: $5,432.10
- Drawdown: 3.25%

Top Positions:
- AAPL: $15,234 (15.2%)
- MSFT: $12,890 (12.9%)
- GOOGL: $10,543 (10.5%)
```

## Navigation & UI Components

### Layout

- **Top Navigation**: Page tabs with active state indicators
- **Sidebar**: Configuration shortcuts and quick actions
- **Main Content**: Dynamic page content with responsive design
- **Status Bar**: System status and connection indicators

### Interactive Elements

- **Configuration Editor**: JSON-based configuration with syntax highlighting
- **Chart Controls**: Zoom, pan, toggle series, export options
- **Data Tables**: Sorting, filtering, pagination
- **Real-Time Indicators**: Connection status, data freshness, update timestamps

### Responsive Design

- **Desktop**: Full feature set with multi-column layouts
- **Tablet**: Adapted layouts with collapsible sections
- **Mobile**: Streamlined interface with essential features

## WebSocket Integration

### Real-Time Features

The dashboard uses WebSocket connections for real-time updates:

- **Simulation Progress**: Live execution status and completion percentage
- **Portfolio Updates**: Minute-by-minute equity and position changes
- **System Health**: Connection status and data freshness
- **Alert System**: Real-time risk alerts and notifications

### Connection Management

- **Auto-Reconnection**: Automatic reconnection on connection loss
- **Heartbeat**: Regular ping/pong to maintain connection
- **Error Handling**: Graceful degradation when real-time features unavailable
- **Connection Status**: Visual indicators for connection health

## Customization

### Themes

- **Light Mode**: Clean, professional appearance for day use
- **Dark Mode**: Reduced eye strain for extended use
- **Custom Themes**: Configurable via CSS variables

### Chart Preferences

- **Color Schemes**: Multiple palettes for different visualizations
- **Time Zones**: Local time zone support
- **Number Formatting**: Currency, percentage, decimal precision options

### Dashboard Layout

- **Widget Configuration**: Show/hide dashboard components
- **Chart Preferences**: Default time ranges, series selections
- **Table Settings**: Column visibility, default sorting

## Data Export

### Supported Formats

- **CSV**: Raw data for spreadsheet analysis
- **JSON**: Structured data for programmatic use
- **PNG/SVG**: Chart exports for presentations
- **PDF**: Formatted reports (future feature)

### Export Options

- **Full Dataset**: Complete historical data
- **Filtered Data**: Date range and asset-specific exports
- **Chart Exports**: High-resolution visualizations
- **Configuration Backup**: Save/restore dashboard settings

## Troubleshooting

### Common Issues

**Dashboard Won't Load**:
```bash
# Check if backend is running
curl http://localhost:8001/health

# Restart API server
regime-dashboard

# Check frontend server
cd dashboard && npm run dev
```

**Real-Time Updates Not Working**:
- Verify WebSocket connection in browser dev tools
- Check API server logs for connection errors
- Restart both frontend and backend

**Charts Not Displaying**:
- Ensure simulation has been run and data exists
- Check browser console for JavaScript errors
- Verify output/ directory contains results

**Slow Performance**:
- Reduce number of assets in configuration
- Limit historical data range
- Close unused browser tabs

### Browser Support

**Recommended**: Chrome 90+, Firefox 90+, Safari 14+, Edge 90+

**WebSocket Support**: All modern browsers
**Chart Rendering**: Hardware acceleration recommended
**Memory Usage**: 50-200MB depending on data size

## API Endpoints

### REST Endpoints

- `GET /api/config` - Get current configuration
- `POST /api/config` - Update configuration
- `POST /api/simulation/run` - Start simulation
- `GET /api/portfolio` - Portfolio data
- `GET /api/assets/{ticker}/prices` - Asset price history
- `GET /api/assets/{ticker}/regime` - Asset regime data
- `GET /api/trades` - Trade history

### WebSocket Endpoints

- `ws://localhost:8001/ws/simulation/{id}` - Simulation progress
- `ws://localhost:8001/ws/portfolio/live` - Real-time portfolio updates

## Development Mode

### Hot Reload

```bash
# Frontend development with auto-reload
cd dashboard
npm run dev

# Backend development with auto-reload
regime-dashboard --reload
```

### Debug Mode

- **Browser DevTools**: Console logs, network monitoring, WebSocket inspection
- **React DevTools**: Component state and props inspection
- **Backend Logs**: API request/response logging with `--verbose` flag

### Build for Production

```bash
cd dashboard
npm run build
npm run preview  # Test production build locally
```