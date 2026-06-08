# Stock Backtest Strategy Summary (One Page)

This is the compact summary of `regime-stock-backtest` behavior in `src/regime/cli/stock_backtest.py`.

## Purpose

Evaluate whether stock-level HMM regime filtering improves risk-adjusted portfolio performance versus simpler baselines, using a survivorship-adjusted universe.

## Inputs

From prior `regime-pipeline` run per ticker:

- `output/<ticker>/oos_regime_predictions.csv`
- `output/<ticker>/online_folds.json`

Loaded by `load_asset_data()` in `src/regime/utils/data.py`:

- Online state probabilities (`online_prob_state_*`)
- Online state path (`online_state`)
- Fold favorable regime sets (`train_favorable_regimes`)
- Fresh price series -> log returns

## Universe

`config_survivorship_adjusted()` from `src/regime/config.py`:

- SPY + 38 large-cap winners + 12 known underperformers
- Costs override: transaction 5 bps, slippage 5 bps

## Execution Graph

```mermaid
flowchart TD
    A[Load config + ticker universe] --> B[Load online OOS probs/folds/states + returns]
    B --> C[Stage 1: Probability sizing]
    C --> D[Stage 2: Vol targeting]
    D --> E[Stage 3: Alpha scoring + alpha-weighted allocation]
    E --> F[Stage 3.5: Position smoothing]
    F --> G[Stage 3.7: Momentum overlay]
    G --> H[Stage 3.8: Total exposure cap]
    H --> I[Stage 4: Cost-aware portfolio returns]
    I --> J[Stage 5: Cash return on unused capital]
    J --> K[Stage 6: Drawdown brake]
    K --> L[Metrics + alpha analysis + feasibility verdict]
```

## Key Formulas

### 1) Favorable-probability position

For asset `i` on day `t`:

- `p_fav(i,t) = sum_s P(state=s | data_t)` over fold-specific favorable states
- `pos_prob(i,t) = p_fav(i,t)` if `p_fav(i,t) >= prob_floor`, else `0`

Default `prob_floor = 0.10`.

### 2) Vol targeting

- `realized_vol(i,t) = rolling_std(returns, lookback) * sqrt(ann_factor)`
- `vol_scalar(i,t) = target_vol / clip(realized_vol, vol_floor, vol_cap)`
- `pos_vol(i,t) = clip(pos_prob(i,t) * vol_scalar(i,t), 0, max_leverage)`

### 3) Regime alpha score (per asset)

Approximate Sharpe of probability-weighted returns:

- `r_weighted(i,t) = pos_prob(i,t) * r(i,t)`
- `alpha_i = max( Sharpe(r_weighted - rf_daily * pos_prob), 0 )`

Assets below threshold are disabled.

### 4) Alpha-weighted allocation

- `w_i ∝ (alpha_i ^ alpha_power)` for `alpha_i >= alpha_threshold`
- Normalize weights, apply min active weight floor
- Multiply by exposure budget (auto based on active asset count)

### 5) Momentum overlay (enabled in this run)

- Rank active assets by trailing return
- Convert rank to score in `[-1, 1]`
- `pos_mom(i,t) = pos_base(i,t) * clip(1 + momentum_tilt * score(i,t), 0.5, 1.5)`

### 6) Cost-aware asset contribution

- `cost_per_unit = total_cost_bps(i) / 10000`
- `turnover(i,t) = |pos(i,t) - pos(i,t-1)|`
- `cost(i,t) = turnover(i,t) * cost_per_unit * 0.5`
- `contrib(i,t) = pos(i,t) * r(i,t) - cost(i,t)`

### 7) Cash return

- `cash_fraction(t) = max(1 - total_exposure(t)/n_assets, 0)`
- `cash_return(t) = cash_fraction(t) * rf_daily`

### 8) Drawdown brake scalar

Exposure scalar from portfolio drawdown:

- DD < 10% -> 1.0
- 10%-20% -> linearly down to 0.6
- 20%-30% -> linearly down to min exposure
- >30% -> min exposure floor

## Run Settings in `stock_backtest.py`

`PortfolioConfig` used:

- `position_ema_alpha = 1.0` (effectively no smoothing)
- `enable_momentum = True`
- `enable_multi_timeframe = False`
- `alpha_threshold = 0.3`

## Feasibility Verdict Rules

`stock_backtest.py` passes/fails on:

1. At least 10 assets with `alpha >= 0.3`
2. Portfolio Sharpe > 1.0
3. Max drawdown better than -20%

## Where favorable regimes come from

From walk-forward training-only logic in `src/regime/core/walk_forward.py`:

- Compute per-state Sharpe on train slice
- Threshold = `max(0, median state Sharpe)`
- Favorable states = states above threshold
- Fallback: best single state if none pass

That fold-specific favorable set is persisted and later consumed by this backtest.
