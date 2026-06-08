"""Unified enhancement pipeline — apply_enhancements() entry point."""

import pandas as pd
from typing import Dict, Tuple

from regime.enhancements.config import EnhancementConfig
from regime.enhancements.multi_timeframe import (
    compute_weekly_regime_signal,
    apply_multi_timeframe_stacking,
)
from regime.enhancements.momentum import (
    compute_momentum_scores,
    apply_momentum_overlay,
)


def apply_enhancements(
    positions: pd.DataFrame,
    returns: Dict[str, pd.Series],
    state_probs: Dict[str, pd.DataFrame],
    folds_per_asset: Dict[str, list],
    config: EnhancementConfig,
) -> Tuple[pd.DataFrame, Dict[str, any]]:
    """
    Apply all enabled enhancements to the position matrix.

    Called AFTER the base portfolio pipeline (prob sizing + vol target + risk parity)
    but BEFORE drawdown brake and returns computation.

    Parameters
    ----------
    positions : pd.DataFrame
        Base positions from the portfolio pipeline.
    returns : dict of {ticker: pd.Series}
    state_probs : dict of {ticker: pd.DataFrame}
    folds_per_asset : dict of {ticker: list of folds}
    config : EnhancementConfig

    Returns
    -------
    enhanced_positions : pd.DataFrame
    diagnostics : dict with per-enhancement info
    """
    enhanced = positions.copy()
    diagnostics = {
        "spillover_enabled": config.enable_spillover,
        "multi_timeframe_enabled": config.enable_multi_timeframe,
        "momentum_enabled": config.enable_momentum,
    }

    # --- Enhancement 1: Cross-asset spillover ---
    # NOTE: This modifies HMM features, not positions directly.
    # It must be applied at the feature engineering stage (main.py pipeline).
    # Here we just record that it was requested.
    if config.enable_spillover:
        diagnostics["spillover_note"] = (
            "Cross-asset spillover modifies HMM features. "
            "Requires full pipeline rerun with spillover_data passed to FeatureEngineer."
        )

    # --- Enhancement 2: Multi-timeframe stacking ---
    if config.enable_multi_timeframe:
        weekly_signals = compute_weekly_regime_signal(returns, config)
        enhanced = apply_multi_timeframe_stacking(
            enhanced,
            weekly_signals,
            weight=config.weekly_weight,
            threshold=config.weekly_threshold,
        )

        # Diagnostics
        avg_signals = {}
        for ticker, sig in weekly_signals.items():
            aligned = sig.reindex(positions.index).dropna()
            if len(aligned) > 0:
                avg_signals[ticker] = {
                    "mean": float(aligned.mean()),
                    "std": float(aligned.std()),
                    "pct_bullish": float((aligned > 0).mean() * 100),
                }
        diagnostics["weekly_signals"] = avg_signals

    # --- Enhancement 3: Momentum overlay ---
    if config.enable_momentum:
        momentum_scores = compute_momentum_scores(
            returns,
            positions,
            lookback=config.momentum_lookback,
            min_assets=config.momentum_min_assets,
        )
        enhanced = apply_momentum_overlay(
            enhanced, momentum_scores, tilt=config.momentum_tilt
        )

        # Diagnostics
        avg_mom = {}
        for ticker in positions.columns:
            if ticker in momentum_scores.columns:
                ms = momentum_scores[ticker].dropna()
                if len(ms) > 0:
                    avg_mom[ticker] = float(ms.mean())
        diagnostics["momentum_avg_scores"] = avg_mom

    # Position change summary
    if not positions.empty and not enhanced.empty:
        common = positions.index.intersection(enhanced.index)
        if len(common) > 0:
            orig_total = positions.loc[common].sum(axis=1).mean()
            enh_total = enhanced.loc[common].sum(axis=1).mean()
            diagnostics["avg_exposure_before"] = float(orig_total)
            diagnostics["avg_exposure_after"] = float(enh_total)
            diagnostics["exposure_change_pct"] = float(
                (enh_total / orig_total - 1) * 100 if orig_total > 0 else 0
            )

    return enhanced, diagnostics
