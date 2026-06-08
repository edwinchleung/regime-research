"""Alpha enhancements — spillover, multi-timeframe, momentum."""

from regime.enhancements.config import EnhancementConfig
from regime.enhancements.pipeline import apply_enhancements
from regime.enhancements.report import print_enhancement_report
from regime.enhancements.spillover import compute_spillover_features, fetch_spillover_data
from regime.enhancements.multi_timeframe import (
    compute_weekly_regime_signal,
    apply_multi_timeframe_stacking,
)
from regime.enhancements.momentum import (
    compute_momentum_scores,
    apply_momentum_overlay,
)

__all__ = [
    "EnhancementConfig",
    "apply_enhancements",
    "print_enhancement_report",
    "compute_spillover_features",
    "fetch_spillover_data",
    "compute_weekly_regime_signal",
    "apply_multi_timeframe_stacking",
    "compute_momentum_scores",
    "apply_momentum_overlay",
]
