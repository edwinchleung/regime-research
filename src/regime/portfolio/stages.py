"""Portfolio pipeline stage functions.

Six-stage pipeline:
    1. PROBABILITY SIZING: HMM posteriors → continuous positions [0,1]
    2. VOLATILITY TARGETING: Scale by target_vol / realized_vol
    3. ALPHA-WEIGHTED RISK PARITY: Weight by (regime_alpha / vol)
    4. DRAWDOWN BRAKE: Scale all positions down when portfolio equity drops
    5. CASH RETURN: Uninvested capital earns the risk-free rate
    6. POSITION SMOOTHING: EMA filter on positions to reduce turnover
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple


def compute_probability_positions(
    state_probs: Dict[str, pd.DataFrame],
    folds_per_asset: Dict[str, list],
    prob_floor: float = 0.10,
) -> pd.DataFrame:
    """HMM posteriors → continuous position sizes [0, 1] per asset."""
    positions = {}

    for ticker in state_probs.keys():
        probs = state_probs[ticker]
        folds = folds_per_asset.get(ticker, [])

        if len(probs) == 0 or len(folds) == 0:
            continue

        daily_fav_prob = pd.Series(0.0, index=probs.index, name=ticker)

        for fold in folds:
            fav_states = fold.train_favorable_regimes
            if not fav_states:
                continue

            mask = (probs.index >= fold.test_start) & (probs.index <= fold.test_end)
            fold_dates = probs.index[mask]

            for date in fold_dates:
                if date not in probs.index:
                    continue
                total_fav_prob = 0.0
                for s in fav_states:
                    col = f"prob_state_{int(s)}"
                    if col in probs.columns:
                        total_fav_prob += probs.loc[date, col]
                daily_fav_prob.loc[date] = min(total_fav_prob, 1.0)

        daily_fav_prob = daily_fav_prob.where(daily_fav_prob >= prob_floor, 0.0)
        positions[ticker] = daily_fav_prob

    return pd.DataFrame(positions)


def apply_vol_targeting(
    positions: pd.DataFrame,
    returns: Dict[str, pd.Series],
    target_vol: float = 0.10,
    vol_lookback: int = 21,
    vol_floor: float = 0.03,
    vol_cap: float = 0.80,
    max_leverage: float = 1.5,
    ann_factor: int = 252,
) -> pd.DataFrame:
    """Scale each position by target_vol / realized_vol."""
    vol_scaled = positions.copy()

    for ticker in positions.columns:
        if ticker not in returns:
            continue

        ret = returns[ticker]
        realized_vol = ret.rolling(
            vol_lookback, min_periods=max(5, vol_lookback // 2)
        ).std() * np.sqrt(ann_factor)
        realized_vol = realized_vol.clip(lower=vol_floor, upper=vol_cap)
        vol_scalar = target_vol / realized_vol

        common_idx = positions.index.intersection(vol_scalar.dropna().index)
        base_pos = positions.loc[common_idx, ticker]
        scalar = vol_scalar.reindex(common_idx)
        vol_scaled.loc[common_idx, ticker] = (base_pos * scalar).clip(0, max_leverage)

    return vol_scaled


def compute_regime_alpha_scores(
    prob_positions: pd.DataFrame,
    returns: Dict[str, pd.Series],
    lookback: int = 252,
    ann_factor: int = 252,
    rf_daily: float = 0.0,
) -> Dict[str, float]:
    """
    Estimate each asset's regime filter alpha quality.

    Computes an in-sample Sharpe-like score for the probability-weighted
    returns of each asset. Assets where the regime filter adds more value
    get higher alpha scores.
    """
    alpha_scores = {}

    for ticker in prob_positions.columns:
        if ticker not in returns:
            alpha_scores[ticker] = 0.0
            continue

        ret = returns[ticker].reindex(prob_positions.index).fillna(0)
        pos = prob_positions[ticker].fillna(0)

        weighted_ret = pos * ret

        valid = weighted_ret.dropna()
        if len(valid) < lookback:
            excess = weighted_ret - rf_daily * pos
            if excess.std() > 1e-12 and len(excess) > 20:
                score = (excess.mean() / excess.std()) * np.sqrt(ann_factor)
            else:
                score = 0.0
        else:
            recent = weighted_ret.iloc[-lookback:]
            recent_pos = pos.iloc[-lookback:]
            excess = recent - rf_daily * recent_pos
            if excess.std() > 1e-12:
                score = (excess.mean() / excess.std()) * np.sqrt(ann_factor)
            else:
                score = 0.0

        alpha_scores[ticker] = max(score, 0.0)

    return alpha_scores


def apply_alpha_weighted_risk_parity(
    positions: pd.DataFrame,
    returns: Dict[str, pd.Series],
    alpha_scores: Dict[str, float],
    vol_lookback: int = 63,
    ann_factor: int = 252,
    min_weight: float = 0.02,
    alpha_power: float = 1.0,
    alpha_threshold: float = 0.3,
    exposure_budget: float = 0.0,
) -> Tuple[pd.DataFrame, Optional[pd.DataFrame]]:
    """
    Weight assets by regime alpha quality.

    IMPORTANT: Vol targeting (Stage 2) already normalized each asset's
    risk contribution. This stage allocates the RISK BUDGET based on
    alpha quality only — no inverse-vol here (that would double-count).
    """
    tickers = list(positions.columns)
    n_assets = len(tickers)

    if n_assets <= 1:
        return positions, None

    alpha_array = pd.Series({t: alpha_scores.get(t, 0.0) for t in tickers})
    alpha_array = alpha_array.where(alpha_array >= alpha_threshold, 0.0)

    if alpha_array.sum() < 1e-12:
        alpha_array[:] = 1.0

    raw_weight = alpha_array**alpha_power
    weights_static = raw_weight / raw_weight.sum()

    if min_weight > 0:
        active = weights_static > 0
        weights_static[active] = weights_static[active].clip(lower=min_weight)
        weights_static = weights_static / weights_static.sum()

    weights = pd.DataFrame(
        {t: weights_static[t] for t in tickers}, index=positions.index
    )

    n_active = (alpha_array > 0).sum()
    if exposure_budget > 0:
        target_budget = exposure_budget
    else:
        target_budget = min(max(n_active, 1), 4.0)
    weighted = positions * weights * target_budget

    return weighted, weights


def apply_drawdown_brake(
    portfolio_returns: pd.Series,
    positions: pd.DataFrame,
    dd_threshold_1: float = 0.05,
    dd_threshold_2: float = 0.10,
    dd_threshold_3: float = 0.15,
    min_exposure: float = 0.20,
) -> Tuple[pd.Series, pd.DataFrame]:
    """
    Reduce exposure when portfolio equity is in drawdown.

    Recomputes portfolio returns day-by-day with drawdown-dependent scaling.
    """
    n = len(portfolio_returns)
    scaled_returns = pd.Series(0.0, index=portfolio_returns.index)
    equity = 1.0
    peak = 1.0
    dd_scalars = pd.Series(1.0, index=portfolio_returns.index)

    for i in range(n):
        dd = (peak - equity) / peak if peak > 0 else 0.0

        if dd < dd_threshold_1:
            scalar = 1.0
        elif dd < dd_threshold_2:
            t = (dd - dd_threshold_1) / (dd_threshold_2 - dd_threshold_1)
            scalar = 1.0 - 0.4 * t
        elif dd < dd_threshold_3:
            t = (dd - dd_threshold_2) / (dd_threshold_3 - dd_threshold_2)
            scalar = 0.6 - (0.6 - min_exposure) * t
        else:
            scalar = min_exposure

        dd_scalars.iloc[i] = scalar
        day_return = portfolio_returns.iloc[i] * scalar
        scaled_returns.iloc[i] = day_return

        equity *= 1 + day_return
        peak = max(peak, equity)

    scaled_positions = positions.multiply(dd_scalars, axis=0)
    return scaled_returns, scaled_positions


def smooth_positions(positions: pd.DataFrame, alpha: float = 0.3) -> pd.DataFrame:
    """
    EMA smoothing on positions to reduce turnover.

    alpha = 1.0 → no smoothing (raw positions)
    alpha = 0.3 → moderate smoothing (~3-day half-life)
    alpha = 0.1 → heavy smoothing (~10-day half-life)
    """
    if alpha >= 1.0:
        return positions
    return positions.ewm(alpha=alpha, adjust=False).mean()
