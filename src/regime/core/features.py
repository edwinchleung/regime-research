"""
Feature Engineering for Market Regime Classification.

Generates a rich, multiscale feature matrix from OHLCV data.
All features are computed using ONLY past data (rolling windows)
to prevent look-ahead bias.
"""

import warnings
import numpy as np
import pandas as pd
from typing import Dict, Optional, Tuple

from regime.config import FeatureConfig

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)


class FeatureEngineer:
    """
    Generates a rich, multiscale feature matrix from OHLCV data.

    All features are computed using ONLY past data (rolling windows)
    to prevent look-ahead bias. Features are organized into categories:
        A) Trend & Persistence
        B) Volatility & Dispersion
        C) Momentum & Mean-Reversion
        D) Cross-Asset & Structural
    """

    def __init__(self, config: FeatureConfig):
        self.cfg = config

    def compute_all_features(
        self,
        df: pd.DataFrame,
        benchmark_returns: Optional[pd.Series] = None,
        spillover_data: Optional[Dict[str, pd.DataFrame]] = None,
    ) -> pd.DataFrame:
        """
        Master feature generation method.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV data with columns: Open, High, Low, Close, Volume.
            Index must be DatetimeIndex.
        benchmark_returns : pd.Series, optional
            Daily log returns of the benchmark for cross-asset features.

        Returns
        -------
        pd.DataFrame
            Feature matrix aligned to df's index. NaN rows from warmup
            periods are NOT dropped (caller decides).
        """
        features = pd.DataFrame(index=df.index)

        close = df["Close"].astype(float)
        high = df["High"].astype(float)
        low = df["Low"].astype(float)
        volume = df["Volume"].astype(float)
        log_returns = np.log(close / close.shift(1))

        # --- Category A: Trend & Persistence ---
        features["hurst"] = self._rolling_hurst(close)
        features["adx"] = self._adx(high, low, close)
        macd_line, macd_signal, macd_hist = self._macd(close)
        features["macd_hist"] = macd_hist
        features["macd_line"] = macd_line

        for w in [
            self.cfg.windows_short,
            self.cfg.windows_medium,
            self.cfg.windows_long,
        ]:
            ema = close.ewm(span=w, adjust=False).mean()
            features[f"ma_spread_{w}d"] = (close - ema) / close

        # --- Category B: Volatility & Dispersion ---
        features["bb_width"] = self._bollinger_band_width(close)
        features["atr"] = self._atr(high, low, close)
        features["atr_norm"] = features["atr"] / close  # Normalized ATR

        for w in [
            self.cfg.windows_short,
            self.cfg.windows_medium,
            self.cfg.windows_long,
        ]:
            rv = log_returns.rolling(w).std() * np.sqrt(252)
            features[f"realized_vol_{w}d"] = rv

        # Vol-of-Vol: standard deviation of the 21d realized vol
        features["vol_of_vol"] = (
            features["realized_vol_21d"].rolling(self.cfg.windows_long).std()
        )

        # --- Category C: Momentum & Mean-Reversion ---
        features["rsi"] = self._rsi(close)
        features["zscore"] = self._zscore(close)

        for w in [
            self.cfg.windows_short,
            self.cfg.windows_medium,
            self.cfg.windows_long,
        ]:
            features[f"return_autocorr_{w}d"] = self._rolling_autocorr(
                log_returns, window=w, lag=self.cfg.autocorr_lag
            )

        # Cumulative returns at multiple horizons
        for w in [
            self.cfg.windows_short,
            self.cfg.windows_medium,
            self.cfg.windows_long,
        ]:
            features[f"cum_return_{w}d"] = close.pct_change(w)

        # --- Category D: Cross-Asset & Structural ---
        if volume is not None and volume.sum() > 0:
            vol_ma = volume.rolling(self.cfg.volume_ma_period).mean()
            features["volume_ratio"] = volume / vol_ma

        if benchmark_returns is not None:
            aligned_bench = benchmark_returns.reindex(df.index)
            features["corr_to_benchmark"] = log_returns.rolling(
                self.cfg.correlation_window
            ).corr(aligned_bench)

        # --- Category E: Cross-Asset Spillover (Leading Indicators) ---
        if self.cfg.enable_spillover and spillover_data:
            try:
                from regime.enhancements.spillover import compute_spillover_features

                spillover_feats = compute_spillover_features(
                    df, spillover_data, df.index
                )
                for col in spillover_feats.columns:
                    features[f"spillover_{col}"] = spillover_feats[col]
                print(f"  Spillover features added: {list(spillover_feats.columns)}")
            except Exception as e:
                print(f"  Spillover feature computation failed: {e}")

        # Store log returns for downstream use (not a feature per se)
        features["log_returns"] = log_returns

        # --- NaN Diagnostic Report ---
        feature_cols = [c for c in features.columns if c != "log_returns"]
        nan_report = features[feature_cols].isna().sum()
        worst_features = nan_report[nan_report > 0].sort_values(ascending=False)
        if len(worst_features) > 0:
            warmup_end = features[feature_cols].dropna(how="any").index
            first_valid = warmup_end[0] if len(warmup_end) > 0 else "NONE"
            print(f"  NaN diagnostic — first fully-valid row: {first_valid}")
            print(f"  Top NaN features: {dict(worst_features.head(5).items())}")

        return features

    # --- Hurst Exponent via Rescaled Range (R/S) Analysis ---
    def _rolling_hurst(self, prices: pd.Series) -> pd.Series:
        """
        Compute rolling Hurst Exponent using R/S analysis.

        H > 0.5 → persistent (trending)
        H = 0.5 → random walk
        H < 0.5 → anti-persistent (mean-reverting)
        """
        log_returns = np.log(prices / prices.shift(1))
        window = self.cfg.hurst_window
        min_w = self.cfg.hurst_min_window

        # Pre-allocate result aligned to the ORIGINAL prices index
        hurst_values = np.full(len(prices), np.nan)

        # Work on the returns array (first element is NaN from shift)
        returns_arr = log_returns.values

        for i in range(window + 1, len(returns_arr)):
            segment = returns_arr[i - window : i]
            # Skip if segment contains NaN
            if np.any(np.isnan(segment)):
                continue
            h = self._compute_hurst_rs(segment, min_w)
            hurst_values[i] = h

        return pd.Series(hurst_values, index=prices.index, name="hurst")

    @staticmethod
    def _compute_hurst_rs(ts: np.ndarray, min_window: int = 8) -> float:
        """
        Hurst exponent from R/S analysis on a single segment.

        Uses logarithmically-spaced sub-window sizes (not just powers of 2)
        so it works with moderate window lengths (~100-250).
        Fits log(R/S) vs log(n) via OLS regression; slope = H.
        """
        N = len(ts)
        if N < min_window * 2:
            return np.nan

        # Generate logarithmically-spaced sub-window sizes from min_window to N//2
        max_n = N // 2
        if max_n < min_window:
            return np.nan

        # Create ~8-12 logarithmically spaced window sizes
        log_min = np.log2(min_window)
        log_max = np.log2(max_n)
        n_points = min(12, int(log_max - log_min) + 4)
        if n_points < 3:
            return np.nan

        ns_raw = np.logspace(log_min, log_max, num=n_points, base=2)
        ns = sorted(
            set(int(round(n)) for n in ns_raw if min_window <= int(round(n)) <= max_n)
        )

        if len(ns) < 3:
            return np.nan

        rs_values = []
        valid_ns = []
        for n in ns:
            n_blocks = N // n
            if n_blocks < 1:
                continue
            rs_block = []
            for b in range(n_blocks):
                block = ts[b * n : (b + 1) * n]
                mean_block = np.mean(block)
                cumdev = np.cumsum(block - mean_block)
                R = np.max(cumdev) - np.min(cumdev)
                S = np.std(block, ddof=1)
                if S > 1e-12:
                    rs_block.append(R / S)
            if rs_block:
                rs_values.append(np.mean(rs_block))
                valid_ns.append(n)

        if len(valid_ns) < 3:
            return np.nan

        # Fit log(R/S) = H * log(n) + c
        log_n = np.log(valid_ns)
        log_rs = np.log(rs_values)
        coeffs = np.polyfit(log_n, log_rs, 1)

        hurst = np.clip(coeffs[0], 0.01, 0.99)
        return hurst

    # --- ADX (Average Directional Index) ---
    def _adx(self, high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
        """
        ADX measures trend STRENGTH regardless of direction.
        ADX > 25 → strong trend; ADX < 20 → weak/ranging
        """
        period = self.cfg.adx_period
        plus_dm = high.diff()
        minus_dm = -low.diff()

        plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
        minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

        tr = pd.DataFrame(
            {
                "hl": high - low,
                "hc": (high - close.shift(1)).abs(),
                "lc": (low - close.shift(1)).abs(),
            }
        ).max(axis=1)

        atr = tr.ewm(alpha=1 / period, adjust=False).mean()
        plus_di = 100 * (plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr)
        minus_di = 100 * (minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr)

        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di + 1e-12)
        adx = dx.ewm(alpha=1 / period, adjust=False).mean()
        return adx

    # --- MACD ---
    def _macd(self, close: pd.Series) -> Tuple[pd.Series, pd.Series, pd.Series]:
        ema_fast = close.ewm(span=self.cfg.macd_fast, adjust=False).mean()
        ema_slow = close.ewm(span=self.cfg.macd_slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=self.cfg.macd_signal, adjust=False).mean()
        histogram = macd_line - signal_line
        return macd_line, signal_line, histogram

    # --- Bollinger Band Width ---
    def _bollinger_band_width(self, close: pd.Series) -> pd.Series:
        ma = close.rolling(self.cfg.bb_period).mean()
        std = close.rolling(self.cfg.bb_period).std()
        upper = ma + self.cfg.bb_std * std
        lower = ma - self.cfg.bb_std * std
        width = (upper - lower) / ma
        return width

    # --- ATR ---
    def _atr(self, high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
        tr = pd.DataFrame(
            {
                "hl": high - low,
                "hc": (high - close.shift(1)).abs(),
                "lc": (low - close.shift(1)).abs(),
            }
        ).max(axis=1)
        return tr.rolling(self.cfg.atr_period).mean()

    # --- RSI ---
    def _rsi(self, close: pd.Series) -> pd.Series:
        delta = close.diff()
        gain = delta.where(delta > 0, 0.0)
        loss = (-delta).where(delta < 0, 0.0)
        avg_gain = gain.ewm(alpha=1 / self.cfg.rsi_period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1 / self.cfg.rsi_period, adjust=False).mean()
        rs = avg_gain / (avg_loss + 1e-12)
        return 100 - (100 / (1 + rs))

    # --- Z-Score ---
    def _zscore(self, close: pd.Series) -> pd.Series:
        ma = close.rolling(self.cfg.zscore_window).mean()
        std = close.rolling(self.cfg.zscore_window).std()
        return (close - ma) / (std + 1e-12)

    # --- Rolling Autocorrelation (vectorized, safe) ---
    @staticmethod
    def _rolling_autocorr(series: pd.Series, window: int, lag: int = 1) -> pd.Series:
        """
        Compute rolling autocorrelation using numpy correlation.
        Much faster and more NaN-robust than pandas rolling().apply().
        """
        result = pd.Series(index=series.index, dtype=float)
        vals = series.values

        for i in range(window + lag, len(vals)):
            chunk = vals[i - window : i]
            # Need enough non-NaN values
            valid = ~np.isnan(chunk)
            if valid.sum() < max(window // 2, lag + 2):
                continue
            x = chunk[lag:]
            y = chunk[:-lag]
            # Remove pairs where either is NaN
            mask = ~(np.isnan(x) | np.isnan(y))
            if mask.sum() < lag + 2:
                continue
            x_clean, y_clean = x[mask], y[mask]
            if np.std(x_clean) < 1e-12 or np.std(y_clean) < 1e-12:
                continue
            corr = np.corrcoef(x_clean, y_clean)[0, 1]
            result.iloc[i] = corr

        return result
