"""Cross-asset spillover features + data fetching."""

import numpy as np
import pandas as pd
from typing import Dict, List


def compute_spillover_features(
    asset_ohlcv: pd.DataFrame,
    spillover_data: Dict[str, pd.DataFrame],
    index: pd.DatetimeIndex,
) -> pd.DataFrame:
    """
    Compute cross-asset leading indicator features.

    These features detect regime shifts in correlated markets BEFORE
    they show up in the target asset's own price action.

    Features generated:
        - vix_level: VIX index level (fear gauge)
        - vix_zscore: VIX relative to its 63-day mean
        - vix_term_structure: Not directly available, approximated by VIX trend
        - credit_spread: HYG/LQD ratio (widens before equity crashes)
        - credit_spread_zscore: Spread relative to 63-day mean
        - yield_curve_slope: Approximated by TLT momentum (bonds rally when curve flattens)

    All features are backward-looking — no future information.
    """
    features = pd.DataFrame(index=index)

    # VIX features
    if "^VIX" in spillover_data:
        vix = spillover_data["^VIX"]["Close"].reindex(index).ffill()
        features["vix_level"] = vix
        vix_ma = vix.rolling(63, min_periods=21).mean()
        vix_std = vix.rolling(63, min_periods=21).std()
        features["vix_zscore"] = (vix - vix_ma) / (vix_std + 1e-12)
        # VIX momentum (rising VIX = increasing fear)
        features["vix_momentum_5d"] = vix.pct_change(5)
        features["vix_momentum_21d"] = vix.pct_change(21)

    # Credit spread features (HYG/LQD ratio)
    if "HYG" in spillover_data and "LQD" in spillover_data:
        hyg = spillover_data["HYG"]["Close"].reindex(index).ffill()
        lqd = spillover_data["LQD"]["Close"].reindex(index).ffill()
        spread = hyg / (lqd + 1e-12)
        features["credit_spread"] = spread
        spread_ma = spread.rolling(63, min_periods=21).mean()
        spread_std = spread.rolling(63, min_periods=21).std()
        features["credit_spread_zscore"] = (spread - spread_ma) / (spread_std + 1e-12)
        features["credit_spread_momentum"] = spread.pct_change(21)

    # Yield curve / bond features (TLT as proxy)
    if "TLT" in spillover_data:
        tlt = spillover_data["TLT"]["Close"].reindex(index).ffill()
        tlt_ret = np.log(tlt / tlt.shift(1))
        features["bond_momentum_21d"] = tlt.pct_change(21)
        features["bond_momentum_63d"] = tlt.pct_change(63)
        features["bond_vol_21d"] = tlt_ret.rolling(21, min_periods=10).std() * np.sqrt(
            252
        )

    return features


def fetch_spillover_data(
    tickers: List[str], start_date: str = "2005-01-01", end_date: str = "2026-03-15"
) -> Dict[str, pd.DataFrame]:
    """Fetch OHLCV data for spillover indicators."""
    import yfinance as yf

    data = {}
    for ticker in tickers:
        try:
            df = yf.download(
                ticker, start=start_date, end=end_date, progress=False, auto_adjust=True
            )
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if len(df) > 100:
                data[ticker] = df
        except Exception:
            pass
    return data
