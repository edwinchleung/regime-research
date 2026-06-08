# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a sophisticated quantitative trading platform that uses Hidden Markov Models (HMMs) to classify market regimes and make dynamic allocation decisions. The system provides both research tools for strategy development and production-ready infrastructure for live trading.

**Tech Stack**: Python 3.12+ backend with FastAPI, React/TypeScript frontend, scikit-learn/hmmlearn for ML

## Development Setup

```bash
# Python environment setup
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[dev]"

# Frontend setup (optional)
cd dashboard && npm install && cd ..

# Verify installation
regime-pipeline --help
```

## Key Commands

### Python CLI Commands
- `regime-pipeline --config survivorship` - Full backtesting pipeline with walk-forward validation
- `regime-portfolio --config multi` - Fast portfolio iteration (no HMM retraining)
- `regime-simulate --mode replay --config multi` - Real-time simulation with historical data
- `regime-dashboard` - Launch FastAPI backend (serves at http://localhost:8001)
- `regime-trade --mode paper` - Paper trading with live data
- `regime-robustness` - Robustness testing across different conditions
- `regime-stock-backtest` - Individual stock backtesting

### Frontend Commands (in dashboard/)
- `npm run dev` - Development server with hot reload
- `npm run build` - Production build
- `npm run lint` - ESLint code linting

### Testing & Quality
```bash
# Python testing
pytest                                    # Run all tests
pytest --cov=src/regime --cov-report=html # With coverage
pytest -v -m "not slow"                  # Fast tests only

# Python code quality
ruff check src/                          # Linting
mypy src/regime/                         # Type checking
```

## Architecture Overview

The system follows a modular 6-layer architecture:

### Core Modules

**Data Layer** (`src/regime/utils/`)
- `data.py` - Market data acquisition with yfinance integration
- `features.py` - 35 technical indicators for regime classification

**Strategy Core** (`src/regime/core/`)
- `classifier.py` - 3-state Gaussian HMM regime classifier
- `walk_forward.py` - Time series cross-validation (no look-ahead bias)
- `evaluator.py` - Performance metrics and model validation

**Portfolio Management** (`src/regime/portfolio/`)
- Position sizing based on regime probabilities
- Volatility targeting (10% annualized per asset)
- 3-tier drawdown protection (10%/20%/30%)

**Trading Engine** (`src/regime/trading/`)
- `signals.py` - Daily signal generation
- `execution.py` - Paper trading with realistic execution
- `state.py` - Persistent trading state across sessions

**Real-Time Simulation** (`src/regime/simulation/`)
- Minute-level market data updates
- WebSocket broadcasting to frontend
- Thread-safe price caching

**Web API** (`src/regime/api/`)
- FastAPI backend with WebSocket support
- Endpoints: `/api/simulation/run`, `/api/portfolio`, `/ws/simulation/{id}`

**Frontend Dashboard** (`dashboard/`)
- React/TypeScript with Tailwind CSS
- Real-time portfolio monitoring and regime visualization
- Zustand for state management, React Query for data fetching

### Configuration System

Central configuration in `src/regime/config.py` with Pydantic validation:
- Configuration presets: `equities.yaml`, `multi.yaml`, `survivorship.yaml`
- All parameters configurable (HMM states, train/test windows, risk limits)

### Data Flow

**Backtesting Pipeline**:
```
Market Data → Feature Engineering → HMM Training → Portfolio Construction → Performance Evaluation
```

**Real-Time Trading**:
```
Live Prices → Portfolio Valuation → Signal Generation → Order Execution → Risk Monitoring
```

## Development Guidelines

### Code Style
- **Python**: Use `ruff` for linting, `mypy` for type checking
- **TypeScript**: Follow React/TypeScript best practices
- **Naming**: `snake_case` for Python, `camelCase` for TypeScript
- **Type Hints**: Required for all Python functions

### Adding Features

1. **New CLI Commands**:
   - Create module in `src/regime/cli/`
   - Add entry point to `pyproject.toml` `[project.scripts]`
   - Include comprehensive error handling

2. **New API Endpoints**:
   - Create router in `src/regime/api/routers/`
   - Add schemas to `src/regime/api/schemas.py`
   - Register in `src/regime/api/main.py`

3. **Frontend Components**:
   - Use TypeScript interfaces for props
   - Follow React hooks patterns for state management
   - Leverage existing Tailwind design system

### Testing Strategy
- **Unit Tests**: Individual component testing with pytest
- **Integration Tests**: End-to-end pipeline testing
- **Performance Tests**: Marked with `@pytest.mark.slow`
- **Mock Data**: Use fixtures for consistent test data

### Important Patterns

**Configuration Loading**:
```python
from regime.config import load_config
config = load_config('multi')  # Loads multi.yaml preset
```

**Async Operations** (for real-time features):
```python
import asyncio
# Use async/await for I/O operations, WebSocket handling
```

**Error Handling**:
- Graceful degradation for data issues
- Comprehensive logging with structured data
- Clear error messages for CLI users

### Performance Considerations
- **HMM Training**: O(T × N² × D) complexity - cache models when possible
- **Real-time Updates**: Throttled to 2x/second for portfolio valuation
- **Memory Usage**: Monitor for large datasets (50+ assets tested)
- **Vectorization**: Use numpy/pandas for numerical operations

### Risk Management Code
The system includes multiple safety mechanisms:
- Portfolio drawdown limits with automatic exposure reduction
- Position size limits (max 20% per asset, 1.5x leverage cap)
- Kill switches for extreme drawdown scenarios
- Input validation throughout the pipeline

This is a research and paper trading system - no real money is at risk during development.
