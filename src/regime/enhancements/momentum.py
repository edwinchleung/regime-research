"""Momentum overlay for cross-sectional momentum premium."""

import pandas as pd
from typing import Dict


def compute_momentum_scores(
    returns: Dict[str, pd.Series],
    positions: pd.DataFrame,
    lookback: int = 21,
    min_assets: int = 3,
) -> pd.DataFrame:
    """
    Compute cross-sectional momentum scores for active assets.

    For each day, rank active assets (position > 0) by their trailing
    `lookback`-day return. Normalize ranks to [-1, 1] centered at 0.

    Returns momentum tilt multipliers.
    """
    active_tickers = [
        t for t in positions.columns if t in returns and positions[t].mean() > 0.01
    ]

    if len(active_tickers) < min_assets:
        return pd.DataFrame(1.0, index=positions.index, columns=positions.columns)

    # Compute trailing returns for all assets
    trailing_returns = pd.DataFrame(index=positions.index)
    for ticker in active_tickers:
        ret = returns[ticker].reindex(positions.index)
        trailing_returns[ticker] = ret.rolling(
            lookback, min_periods=max(5, lookback // 2)
        ).sum()

    # Rank cross-sectionally each day (higher return = higher rank)
    ranks = trailing_returns.rank(axis=1, method="average", ascending=True)
    n_ranked = ranks.count(axis=1)

    # Normalize to [-1, 1]: rank 1 = -1 (worst), rank N = +1 (best)
    normalized = pd.DataFrame(0.0, index=positions.index, columns=positions.columns)
    for ticker in active_tickers:
        if ticker in ranks.columns:
            # Convert rank [1, N] to [-1, 1]
            normalized[ticker] = (
                2 * (ranks[ticker] - 1) / (n_ranked - 1).clip(lower=1) - 1
            )

    # For inactive tickers, neutral score
    for ticker in positions.columns:
        if ticker not in active_tickers:
            normalized[ticker] = 0.0

    return normalized


def apply_momentum_overlay(
    positions: pd.DataFrame, momentum_scores: pd.DataFrame, tilt: float = 0.3
) -> pd.DataFrame:
    """
    Tilt positions toward recent momentum winners.

    adjusted_position = position × (1 + tilt × momentum_score)

    For an asset ranked #1 of 4 (score = +1.0, tilt = 0.3):
        position × 1.3 (30% overweight)
    For an asset ranked #4 of 4 (score = -1.0, tilt = 0.3):
        position × 0.7 (30% underweight)

    Total portfolio exposure is approximately preserved since
    overweights and underweights roughly cancel.
    """
    adjusted = positions.copy()

    for ticker in positions.columns:
        if ticker in momentum_scores.columns:
            ms = momentum_scores[ticker].reindex(positions.index).fillna(0)
            scale = 1.0 + tilt * ms
            scale = scale.clip(0.5, 1.5)  # Safety bounds
            adjusted[ticker] = positions[ticker] * scale

    return adjusted
