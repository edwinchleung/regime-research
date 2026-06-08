# CLI Reference

## Overview

The regime trading system provides six main CLI commands for different workflows:

| Command | Purpose |
|---------|---------|
| `regime-pipeline` | Full HMM training and backtesting pipeline |
| `regime-portfolio` | Fast portfolio iteration (no HMM refit) |
| `regime-robustness` | Robustness validation suite |
| `regime-stock-backtest` | Individual stock regime analysis |
| `regime-trade` | Live/paper trading |
| `regime-simulate` | Real-time simulation and monitoring |
| `regime-dashboard` | Web dashboard API server |

## Command Details

### regime-pipeline

Train HMM models and run complete backtesting pipeline.

```bash
regime-pipeline [OPTIONS]
```

**Options:**
- `--config {equities,multi,survivorship}` - Configuration preset (default: survivorship)
- `--tickers SYMBOL [SYMBOL...]` - Custom ticker list
- `--start-date YYYY-MM-DD` - Data start date (default: 2012-01-01)
- `--end-date YYYY-MM-DD` - Data end date (default: today)

**Examples:**
```bash
# Full pipeline with survivorship bias testing
regime-pipeline --config survivorship

# Custom tickers
regime-pipeline --tickers AAPL MSFT GOOGL NVDA TSLA

# Specific date range
regime-pipeline --start-date 2020-01-01 --end-date 2023-12-31
```

### regime-portfolio

Fast portfolio construction without HMM retraining. Uses saved walk-forward optimization results.

```bash
regime-portfolio [OPTIONS]
```

**Options:**
- `--config {equities,multi,survivorship}` - Configuration preset
- `--alpha-weight FLOAT` - Alpha weighting factor (default: 0.5)
- `--momentum-window INT` - Momentum lookback days (default: 63)
- `--vol-target FLOAT` - Volatility target (default: 0.10)

**Examples:**
```bash
# Quick portfolio iteration
regime-portfolio --config multi

# Custom parameters
regime-portfolio --alpha-weight 0.7 --vol-target 0.12
```

### regime-robustness

Run robustness validation tests to ensure strategy stability.

```bash
regime-robustness [OPTIONS]
```

**Tests performed:**
1. **Stability test** - Multiple random seeds
2. **Noise test** - Add noise to price data
3. **Window test** - Vary training window size
4. **Cost sensitivity** - Transaction cost impact

**Options:**
- `--config CONFIG` - Configuration to test (default: multi)
- `--n-tests INT` - Number of stability tests (default: 5)

**Examples:**
```bash
# Standard robustness suite
regime-robustness

# Extended testing
regime-robustness --n-tests 10 --config survivorship
```

### regime-stock-backtest

Analyze individual stock performance with regime filtering.

```bash
regime-stock-backtest [OPTIONS]
```

**Options:**
- `--ticker SYMBOL` - Stock symbol to analyze
- `--start-date YYYY-MM-DD` - Analysis start date
- `--benchmark` - Compare to buy-and-hold

**Examples:**
```bash
# Single stock analysis
regime-stock-backtest --ticker AAPL

# With benchmark comparison
regime-stock-backtest --ticker MSFT --benchmark
```

### regime-trade

Live and paper trading system.

```bash
regime-trade --mode {dry,paper} [OPTIONS]
```

**Modes:**
- `dry` - Dry run (no state persistence)
- `paper` - Paper trading with full state tracking

**Options:**
- `--config CONFIG` - Configuration preset
- `--schedule TIME` - Trading time (default: 09:30)
- `--kill-switch FLOAT` - Drawdown kill switch (default: 0.20)

**Examples:**
```bash
# Dry run
regime-trade --mode dry --config multi

# Paper trading
regime-trade --mode paper --schedule 16:00
```

### regime-simulate

Real-time simulation and portfolio monitoring.

```bash
regime-simulate --mode {historical,replay,live} [OPTIONS]
```

**Modes:**
- `historical` - Backtest over date range
- `replay` - Historical data at real-time speed
- `live` - Live market data (market hours only)

**Options:**
- `--config CONFIG` - Configuration preset
- `--tickers SYMBOL [SYMBOL...]` - Custom ticker list
- `--capital FLOAT` - Starting capital (default: 100000)
- `--backtest-start YYYY-MM-DD` - Historical mode start date
- `--backtest-end YYYY-MM-DD` - Historical mode end date
- `--replay-speed FLOAT` - Replay speed multiplier (default: 1.0)
- `--trading-schedule TIME` - Daily rebalancing time (default: 09:30)

**Examples:**
```bash
# Real-time replay simulation
regime-simulate --mode replay --config multi

# Historical backtest
regime-simulate --mode historical \
    --backtest-start 2023-01-01 \
    --backtest-end 2023-12-31

# Live trading simulation
regime-simulate --mode live --capital 50000
```

### regime-dashboard

Launch FastAPI web dashboard server.

```bash
regime-dashboard [OPTIONS]
```

**Options:**
- `--host HOST` - Server host (default: localhost)
- `--port PORT` - Server port (default: 8001)
- `--reload` - Enable auto-reload for development

**Examples:**
```bash
# Standard dashboard
regime-dashboard

# Development mode with auto-reload
regime-dashboard --reload

# Custom host/port
regime-dashboard --host 0.0.0.0 --port 8080
```

### Live Simulation API Contract Notes

When running `regime-dashboard`, live simulation APIs are exposed under `/api/simulation/...`.

- `GET /api/simulation/status`
- `POST /api/simulation/update-config`

Default behavior is `cli_parity`:
- If `profile` is omitted in update requests, backend uses `cli_parity`.
- `cli_parity` enforces live CLI-aligned settings (`mode=live`, `config_name=survivorship`, `realism_level=simple`).
- `throttle_interval` is normalized to `0.5` in parity mode with `IGNORED_IN_PARITY` warning for non-default input.
- `replay_speed` and backtest range fields are ignored in parity live mode with warnings.

`non_cli_mode` behavior:
- Must be explicit via `profile=non_cli_mode`.
- Global bound checks are applied (`update_interval`, `throttle_interval`, `replay_speed`, and backtest date range ordering).
- Warnings are expected only when normalization/coercion occurs; invalid values return deterministic errors.

Update-config responses:
- Success returns canonical `active_profile`, `effective_config`, `normalization_warnings`, `rejected_or_ignored_params`.
- Validation failure returns `success=false` with deterministic `errors` and warning list; rejected updates do not restart simulation runtime.

## Global Options

All commands support these global options:

- `--help` - Show command help
- `--verbose` - Enable verbose logging
- `--log-file FILE` - Custom log file location
- `--output-dir DIR` - Custom output directory (default: output/)

## Configuration Files

Commands use YAML configuration files in `src/regime/config/`:

- `equities.yaml` - 10 large-cap stocks
- `multi.yaml` - 20 diversified assets
- `survivorship.yaml` - 49 assets with underperformers

You can create custom configuration files following the same structure.

## Output Files

Commands generate various output files in the `output/` directory:

- `regime_results.csv` - Main backtest results
- `portfolio_results.csv` - Portfolio-level metrics
- `positions.csv` - Historical position data
- `trades.csv` - Trade history
- `*.png` - Visualization plots
- `models/` - Trained HMM models
- `logs/` - Execution logs

## Environment Variables

- `REGIME_OUTPUT_DIR` - Override default output directory
- `REGIME_LOG_LEVEL` - Set logging level (DEBUG, INFO, WARNING, ERROR)
- `REGIME_CACHE_DIR` - Data cache directory