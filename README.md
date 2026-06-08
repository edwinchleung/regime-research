# HMM Regime Trading System

A sophisticated quantitative trading platform that uses Hidden Markov Models to classify market regimes and make dynamic allocation decisions. The system provides both research tools for strategy development and production-ready infrastructure for live trading.

## 🚀 Quick Start

```bash
# Install
git clone https://github.com/kklmfao/regime.git
cd regime
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[dev]"

# Run backtest
regime-pipeline --config survivorship

# Launch dashboard
regime-dashboard & cd dashboard && npm run dev
```

## 📊 Performance Results

**Backtest (2012-2026, 49 assets, walk-forward validated, no look-ahead bias):**

| Metric | Portfolio | Binary Filter | Buy & Hold |
|--------|-----------|---------------|-------------|
| Sharpe | **2.183** | 1.961 | 0.567 |
| Annual Return | **25.57%** | 22.14% | 10.82% |
| Annual Vol | **9.88%** | — | — |
| Max Drawdown | **-10.14%** | — | — |
| Calmar | **2.521** | — | — |
| Sortino | **2.740** | — | — |

*Universe includes 39 winners + 10 known underperformers for survivorship bias testing.*

## ✨ Key Features

- **🧠 HMM Regime Classification**: 3-state Gaussian HMM with walk-forward validation
- **📈 Real-Time Monitoring**: Live portfolio tracking with minute-by-minute updates
- **🎯 Risk Management**: Multi-tier drawdown protection and volatility targeting
- **🌐 Web Dashboard**: Interactive React interface for analysis and monitoring
- **⚡ Fast Iteration**: Multiple CLI tools for different workflows
- **🔬 Research Tools**: Comprehensive backtesting and robustness validation

## 🎯 Strategy Overview

Markets alternate between persistent regimes (Bull, Range, Crisis) identifiable from price-derived features. The system dynamically allocates capital based on regime probabilities with sophisticated risk management.

**6-Stage Pipeline**:
1. Feature Engineering (35 technical indicators)
2. HMM Training (walk-forward, no look-ahead)
3. Regime Classification (online forward filtering)
4. Position Sizing (probability-based + vol targeting)
5. Portfolio Construction (alpha-weighted risk parity)
6. Risk Management (3-tier drawdown protection)

## 📚 Documentation

- **[Getting Started](docs/GETTING_STARTED.md)** - Installation and first steps
- **[CLI Reference](docs/CLI_REFERENCE.md)** - All command-line tools
- **[Dashboard Guide](docs/DASHBOARD.md)** - Web interface usage
- **[Simulation Guide](docs/SIMULATION.md)** - Real-time monitoring
- **[Architecture](docs/ARCHITECTURE.md)** - System design
- **[Development](docs/DEVELOPMENT.md)** - Contributing guide

## 🛠️ Installation & Setup

### Prerequisites
- Python 3.12+
- Node.js 18+
- [uv package manager](https://docs.astral.sh/uv/)

### Quick Install
```bash
# Clone and setup Python environment
git clone https://github.com/kklmfao/regime.git
cd regime
uv venv --python 3.12
source .venv/bin/activate   # Windows: .venv\Scripts\activate
uv pip install -e ".[dev]"

# Setup frontend (optional)
cd dashboard && npm install && cd ..
```

*Full setup guide: [Getting Started](docs/GETTING_STARTED.md)*

## 🚀 Quick Commands

```bash
# Full backtesting pipeline
regime-pipeline --config survivorship

# Fast portfolio iteration (no HMM retraining)
regime-portfolio --config multi

# Real-time simulation
regime-simulate --mode replay --config multi

# Launch web dashboard
regime-dashboard  # Then visit http://localhost:8001

# Paper trading
regime-trade --mode paper

# Robustness testing
regime-robustness
```

*Complete command reference: [CLI Reference](docs/CLI_REFERENCE.md)*

## 🏗️ System Architecture

```
Market Data → Feature Engineering → HMM Training → Portfolio Construction
     ↓              ↓                    ↓                ↓
Real-time Feeds → Live Monitoring → Signal Generation → Trade Execution
```

**Core Components**:
- **Data Layer**: Market data, features, persistence
- **Strategy Core**: HMM models, walk-forward validation
- **Portfolio Engine**: Allocation, risk management, execution
- **Interface Layer**: CLI tools, web dashboard, APIs

*Detailed architecture: [Architecture Guide](docs/ARCHITECTURE.md)*

## 🏆 Top Performing Assets

| Rank | Ticker | Alpha | Sharpe | Sector |
|------|--------|-------|--------|---------|
| 1 | JNJ | 2.94 | 1.093 | Healthcare |
| 2 | AVGO | 2.68 | 0.979 | Tech |
| 3 | CAT | 2.48 | 0.907 | Industrial |
| 4 | MRK | 2.28 | 0.834 | Healthcare |
| 5 | CVX | 2.28 | 0.834 | Energy |

*Alpha = composite score of regime filter improvement, hit rate, and consistency*

## 🛡️ Risk Management

- **3-Tier Drawdown Protection**: Reduces exposure at 10%, 20%, 30% drawdown
- **Volatility Targeting**: 10% annualized per asset with 1.5x leverage cap
- **Kill Switch**: Halts trading at 20% portfolio drawdown
- **Position Limits**: Maximum 20% allocation per asset
- **Cash Returns**: Risk-free rate during unfavorable regimes

## 🤝 Contributing

Contributions welcome! See [Development Guide](docs/DEVELOPMENT.md) for:
- Development setup
- Coding standards
- Testing guidelines
- Pull request process

## 📄 License

MIT License - see LICENSE file for details

## 🔗 Links

- **Documentation**: [docs/](docs/)
- **Issues**: [GitHub Issues](https://github.com/kklmfao/regime/issues)
- **Discussions**: [GitHub Discussions](https://github.com/kklmfao/regime/discussions)

---

**Built with**: Python 3.12, hmmlearn, scikit-learn, FastAPI, React, TypeScript, Tailwind CSS
