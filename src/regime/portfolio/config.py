"""Portfolio-level configuration."""

from dataclasses import dataclass


@dataclass
class PortfolioConfig:
    """Portfolio-level parameters."""

    # Vol targeting
    target_vol: float = 0.10
    vol_lookback: int = 21
    vol_floor: float = 0.03
    vol_cap: float = 0.80
    max_leverage: float = 1.5

    # Risk parity
    rp_vol_lookback: int = 63
    min_weight: float = 0.02  # 2% minimum weight per active asset
    alpha_weight_power: float = 1.0  # How aggressively to tilt toward alpha
    alpha_threshold: float = 0.3  # Min alpha to include asset
    exposure_budget: float = 0.0  # 0 = auto (min(n_active, 4.0))
    max_total_exposure: float = 0.0  # 0 = auto (max_leverage × n_active × 0.6)

    # Drawdown brake
    dd_threshold_1: float = 0.10  # Start scaling at 10% drawdown
    dd_threshold_2: float = 0.20  # Moderate scaling at 20%
    dd_threshold_3: float = 0.30  # Aggressive scaling at 30%
    dd_min_exposure: float = 0.30  # Never go below 30% of target exposure

    # Cash return
    apply_cash_return: bool = True

    # Position smoothing
    position_ema_alpha: float = (
        0.3  # 0.3 = moderate smoothing (0=no change, 1=no smoothing)
    )

    # Probability
    prob_floor: float = 0.10

    # Alpha enhancements (Tier 1)
    enable_multi_timeframe: bool = False
    enable_momentum: bool = True
    # Spillover requires full pipeline rerun — controlled separately
