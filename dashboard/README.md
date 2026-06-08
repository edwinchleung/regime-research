# Regime Trading Dashboard

React-based web interface for the HMM Regime Trading System, providing interactive portfolio analysis, real-time monitoring, and strategy configuration.

## Features

- **📊 Interactive Backtesting**: Configure and run strategy simulations
- **📈 Real-Time Monitoring**: Live portfolio tracking during market hours
- **🎯 Regime Visualization**: Market regime analysis and heatmaps
- **📋 Position Tracking**: Current allocations and performance metrics
- **📰 Trade History**: Complete execution log with filtering
- **⚙️ Configuration Management**: Strategy parameter tuning

## Quick Start

```bash
# Start API server
regime-dashboard            # Runs on :8001

# Start development server
npm run dev                 # Runs on :5173
```

Access at: **http://localhost:5173**

## Pages

- **Simulation**: Run backtests with real-time progress
- **Portfolio**: Analyze performance metrics and equity curves
- **Regime**: Visualize market state classification
- **Positions**: Monitor current allocations and alpha scores
- **Trades**: Review execution history
- **Live**: Real-time portfolio monitoring (WebSocket)

## Development

```bash
# Install dependencies
npm install

# Development server with hot reload
npm run dev

# Type checking
npm run type-check

# Build for production
npm run build

# Preview production build
npm run preview
```

## Tech Stack

- **React 18** with TypeScript
- **Vite** for fast development and building
- **Tailwind CSS** for styling
- **shadcn/ui** component library
- **Recharts** for data visualization
- **TanStack Query** for data fetching
- **Zustand** for state management

## API Integration

Connects to FastAPI backend at `http://localhost:8001`:

- REST endpoints for data and configuration
- WebSocket for real-time updates and progress
- Automatic reconnection handling
- Type-safe API client

For complete documentation, see [Dashboard Guide](../docs/DASHBOARD.md).