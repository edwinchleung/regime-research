"""Multi-timeframe regime stacking."""

import pandas as pd
from typing import Dict

from regime.enhancements.config import EnhancementConfig


def compute_weekly_regime_signal(
    returns: Dict[str, pd.Series], config: EnhancementConfig
) -> Dict[str, pd.Series]:
    """
    Compute a weekly-timeframe regime signal for each asset.

    Instead of running a full HMM on weekly data (which would require
    a separate WFO pipeline), we use a simple but effective heuristic:

    Weekly regime score = f(weekly_momentum, weekly_vol_trend)

    Score > 0: Weekly timeframe confirms bullish regime
    Score < 0: Weekly timeframe suggests caution
    Score ≈ 0: Ambiguous

    The score is normalized to [-1, 1] and used to scale daily positions.

    This captures the macro regime structure that the daily HMM might
    miss because its features are computed on shorter windows.
    """
    weekly_signals = {}

    for ticker, ret in returns.items():
        # Resample to weekly returns
        weekly_ret = ret.resample("W-FRI").sum()

        if len(weekly_ret) < config.weekly_lookback:
            # Not enough data — neutral signal
            weekly_signals[ticker] = pd.Series(0.0, index=ret.index, name=ticker)
            continue

        # Weekly momentum: positive = trending up
        weekly_mom = weekly_ret.rolling(
            config.weekly_momentum_window, min_periods=4
        ).mean()
        weekly_mom_z = (weekly_mom - weekly_mom.rolling(52, min_periods=13).mean()) / (
            weekly_mom.rolling(52, min_periods=13).std() + 1e-12
        )

        # Weekly vol trend: declining vol = favorable, rising vol = caution
        weekly_vol = weekly_ret.rolling(config.weekly_vol_window, min_periods=4).std()
        weekly_vol_z = (weekly_vol - weekly_vol.rolling(52, min_periods=13).mean()) / (
            weekly_vol.rolling(52, min_periods=13).std() + 1e-12
        )

        # Combined weekly score: momentum positive + vol declining = bullish
        weekly_score = weekly_mom_z * 0.6 - weekly_vol_z * 0.4

        # Normalize to [-1, 1]
        weekly_score = weekly_score.clip(-3, 3) / 3.0

        # Resample back to daily frequency (forward-fill weekly signal)
        daily_signal = weekly_score.reindex(ret.index, method="ffill")

        weekly_signals[ticker] = daily_signal

    return weekly_signals


def apply_multi_timeframe_stacking(
    positions: pd.DataFrame,
    weekly_signals: Dict[str, pd.Series],
    weight: float = 0.3,
    threshold: float = 0.0,
) -> pd.DataFrame:
    """
    Scale daily positions by weekly regime confirmation.

    adjusted_position = daily_position × (1 + weight × weekly_signal)

    When weekly confirms daily (signal > 0): position increases
    When weekly disagrees (signal < 0): position decreases
    When weekly is neutral (signal ≈ 0): position unchanged

    The weight parameter controls how much influence the weekly
    signal has. weight=0.3 means ±30% adjustment.
    """
    adjusted = positions.copy()

    for ticker in positions.columns:
        if ticker not in weekly_signals:
            continue

        ws = weekly_signals[ticker].reindex(positions.index).fillna(0)

        # Apply threshold: ignore weak weekly signals
        ws = ws.where(ws.abs() > threshold, 0.0)

        # Scale: daily_pos × (1 + weight × weekly_signal)
        scale = 1.0 + weight * ws
        scale = scale.clip(0.3, 1.5)  # Don't go below 30% or above 150% of daily

        adjusted[ticker] = positions[ticker] * scale

    return adjusted
