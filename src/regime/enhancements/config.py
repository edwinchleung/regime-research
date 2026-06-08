"""Enhancement configuration."""

from dataclasses import dataclass, field
from typing import List


@dataclass
class EnhancementConfig:
    """Toggle and configure each enhancement independently."""

    # 1. Cross-asset spillover signals
    enable_spillover: bool = True  # Requires full pipeline rerun
    spillover_tickers: List[str] = field(
        default_factory=lambda: [
            "^VIX",  # VIX index (fear gauge)
            "HYG",  # High-yield corporate bonds (credit risk proxy)
            "LQD",  # Investment-grade corporate bonds
            "TLT",  # Long-term treasuries (yield curve proxy)
        ]
    )

    # 2. Multi-timeframe regime stacking
    enable_multi_timeframe: bool = True
    weekly_lookback: int = 52
    weekly_momentum_window: int = 13
    weekly_vol_window: int = 13
    weekly_weight: float = 0.3
    weekly_threshold: float = 0.0

    # 3. Momentum overlay
    enable_momentum: bool = True
    momentum_lookback: int = 21
    momentum_tilt: float = 0.3
    momentum_min_assets: int = 3
