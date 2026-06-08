- Train HMM regime classifiers for each asset
- Run walk-forward validation
- Generate portfolio backtest results
- Create visualizations in `output/` directory

Results will show performance metrics like Sharpe ratio, annual return, and maximum drawdown.

### Launch the Dashboard

```bash
# Terminal 1: Start API server
regime-dashboard            # Runs on http://localhost:8001

# Terminal 2: Start frontend
cd dashboard
npm run dev                 # Runs on http://localhost:5173
```

Open http://localhost:5173 in your browser to access the interactive dashboard.

### Run Real-Time Simulation

```bash
# Replay historical data at real-time speed
regime-simulate --mode replay --config multi

# Paper trading with live data (during market hours)
regime-simulate --mode live --config multi
```

### Live Dashboard API Defaults

When using `regime-dashboard`, live simulation config/status endpoints are:

- `GET /api/simulation/status`
- `POST /api/simulation/update-config`

By default, live dashboard updates run in `cli_parity` mode:
- `profile` defaults to `cli_parity` when omitted.
- Effective live config is normalized to CLI-aligned behavior.
- `mode`, `config_name`, and `realism_level` have parity constraints.
- `throttle_interval`, backtest fields, and replay controls follow parity normalization/ignore semantics with explicit warnings.

To run outside parity behavior, set `profile=non_cli_mode` explicitly in update-config requests. In this mode, global validation bounds apply and invalid inputs return deterministic validation errors.

## Configuration Presets

The system includes three built-in configurations:

| Preset | Assets | Description |
|--------|--------|-------------|
| `equities` | 10 | Large-cap tech and consumer stocks |
| `multi` | 20 | Diversified across sectors |
| `survivorship` | 49 | Includes winners + known underperformers |

Use any preset with the `--config` flag:

```bash
regime-pipeline --config equities
```

## Next Steps

- **[CLI Reference](CLI_REFERENCE.md)** - Learn all available commands
- **[Dashboard Guide](DASHBOARD.md)** - Explore the web interface
- **[Simulation Guide](SIMULATION.md)** - Set up real-time monitoring
- **[Architecture](ARCHITECTURE.md)** - Understand the system design

## Troubleshooting

### Command Not Found

If CLI commands aren't recognized after installation:

```bash
# Reinstall package
uv pip install -e ".[dev]"

# Or use module syntax
python -m regime.cli.pipeline --help
```

### Data Download Issues

If yfinance fails to download data:

```bash
# Try with fewer assets
regime-pipeline --config equities

# Or specify custom tickers
regime-pipeline --tickers AAPL MSFT GOOGL
```

### Memory Issues

For systems with limited RAM:

```bash
# Use smaller configuration
regime-pipeline --config equities

# Or reduce walk-forward window (requires code modification)
```
