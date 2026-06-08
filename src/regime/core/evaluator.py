"""Regime Evaluation — stability, financial, and filter-value metrics."""

import numpy as np
import pandas as pd
from typing import Any, Dict, List, Optional

from regime.config import MasterConfig


class RegimeEvaluator:
    """
    Comprehensive evaluation of regime classification quality.

    Computes:
        A) Classification metrics (when ground truth is available)
        B) Regime stability metrics (always available)
        C) Financial metrics: conditional returns per regime
        D) Strategy-value metrics: Sharpe improvement with vs. without filter
    """

    def __init__(self, config: MasterConfig, ticker: Optional[str] = None):
        self.cfg = config
        self.eval_cfg = config.evaluation
        self.ticker = ticker
        # Resolve per-asset annualization and costs
        self._ann = config.trading_days(ticker)
        self._rf_daily = config.evaluation.risk_free_rate / self._ann
        self._cost_per_switch = config.total_cost_bps(ticker) / 10000

    def evaluate_stability(
        self, states: pd.Series, regime_labels: Dict[int, str]
    ) -> Dict[str, Any]:
        """
        Assess how stable and actionable the regime predictions are.

        Excessive regime switching is a hallmark of overfitting.
        """
        runs = (states != states.shift()).cumsum()
        regime_runs = states.groupby(runs).agg(["first", "count"])

        metrics = {
            "total_predictions": len(states),
            "unique_states": states.nunique(),
            "total_transitions": (states != states.shift()).sum() - 1,
            "transition_rate": ((states != states.shift()).sum() - 1) / len(states),
        }

        for s in sorted(states.unique()):
            label = regime_labels.get(s, f"State_{s}")
            s_runs = regime_runs[regime_runs["first"] == s]["count"]
            metrics[f"{label}_count"] = (states == s).sum()
            metrics[f"{label}_pct"] = (states == s).mean() * 100
            metrics[f"{label}_avg_duration"] = s_runs.mean() if len(s_runs) > 0 else 0
            metrics[f"{label}_median_duration"] = (
                s_runs.median() if len(s_runs) > 0 else 0
            )
            metrics[f"{label}_max_duration"] = s_runs.max() if len(s_runs) > 0 else 0
            metrics[f"{label}_min_duration"] = s_runs.min() if len(s_runs) > 0 else 0

        return metrics

    def evaluate_financial(
        self, states: pd.Series, returns: pd.Series, regime_labels: Dict[int, str]
    ) -> Dict[str, Any]:
        """
        Compute financial metrics conditional on each regime.

        This is the TRUE test of the classifier: do the identified
        regimes correspond to meaningfully different return distributions?
        """
        aligned = pd.DataFrame({"state": states, "returns": returns}).dropna()

        ann = self._ann
        rf_daily = self._rf_daily

        metrics = {}

        # Unconditional (full sample) metrics
        metrics["unconditional_sharpe"] = self._sharpe(
            aligned["returns"], rf_daily, ann
        )
        metrics["unconditional_sortino"] = self._sortino(
            aligned["returns"], rf_daily, ann
        )
        metrics["unconditional_annual_return"] = aligned["returns"].mean() * ann
        metrics["unconditional_annual_vol"] = aligned["returns"].std() * np.sqrt(ann)
        metrics["unconditional_max_drawdown"] = self._max_drawdown(aligned["returns"])

        # Per-regime metrics
        for s in sorted(aligned["state"].unique()):
            label = regime_labels.get(s, f"State_{s}")
            r = aligned.loc[aligned["state"] == s, "returns"]

            if len(r) < 10:
                continue

            metrics[f"{label}_sharpe"] = self._sharpe(r, rf_daily, ann)
            metrics[f"{label}_sortino"] = self._sortino(r, rf_daily, ann)
            metrics[f"{label}_annual_return"] = r.mean() * ann
            metrics[f"{label}_annual_vol"] = r.std() * np.sqrt(ann)
            metrics[f"{label}_max_drawdown"] = self._max_drawdown(r)
            metrics[f"{label}_skewness"] = r.skew()
            metrics[f"{label}_kurtosis"] = r.kurtosis()
            metrics[f"{label}_pct_positive_days"] = (r > 0).mean() * 100
            metrics[f"{label}_mean_daily_return_bps"] = r.mean() * 10000

        # Regime separation score: ratio of inter-regime return variance
        # to intra-regime return variance (higher = better separation)
        regime_means = aligned.groupby("state")["returns"].mean()
        overall_mean = aligned["returns"].mean()
        between_var = sum(
            (aligned["state"] == s).sum() * (regime_means[s] - overall_mean) ** 2
            for s in aligned["state"].unique()
        ) / len(aligned)
        within_var = aligned.groupby("state")["returns"].var().mean()
        metrics["regime_separation_ratio"] = between_var / (within_var + 1e-12)

        return metrics

    def evaluate_filter_value(
        self,
        states: pd.Series,
        returns: pd.Series,
        regime_labels: Dict[int, str],
        favorable_regimes: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """
        The ultimate test: compare strategy performance WITH vs WITHOUT
        the regime filter.

        Simulates a simple strategy:
            - When in a 'favorable' regime: fully invested (long)
            - When in an 'unfavorable' regime: flat (cash)
            - Account for transaction costs on regime transitions

        Parameters
        ----------
        favorable_regimes : list of int
            State IDs that are considered favorable for being long.
            If None, auto-selects regimes with positive mean returns.
        """
        aligned = pd.DataFrame({"state": states, "returns": returns}).dropna()

        ann = self._ann
        rf_daily = self._rf_daily
        cost_per_switch = self._cost_per_switch

        # Auto-select favorable regimes if not specified
        if favorable_regimes is None:
            # Rank regimes by risk-adjusted returns (Sharpe-like ratio)
            # Select regimes whose Sharpe exceeds the unconditional Sharpe
            regime_sharpes = {}
            for s in aligned["state"].unique():
                r = aligned.loc[aligned["state"] == s, "returns"]
                if len(r) > 10:
                    regime_sharpes[s] = self._sharpe(r, rf_daily, ann)
                else:
                    regime_sharpes[s] = -999

            unconditional_sharpe = self._sharpe(aligned["returns"], rf_daily, ann)

            # Favorable = regimes with above-median Sharpe, and at minimum
            # regimes with Sharpe > 0. If all are negative, pick the best one.
            median_sharpe = np.median(list(regime_sharpes.values()))
            threshold = max(0.0, median_sharpe)

            favorable_regimes = [
                s for s, sh in regime_sharpes.items() if sh > threshold
            ]
            # Fallback: if nothing passes, pick the single best regime
            if not favorable_regimes:
                best = max(regime_sharpes, key=regime_sharpes.get)
                favorable_regimes = [best]

        # Build position series: 1 = invested, 0 = cash
        position = aligned["state"].isin(favorable_regimes).astype(float)

        # Compute switching costs
        switches = (position != position.shift()).fillna(False).astype(float)
        cost_series = switches * cost_per_switch

        # Filtered returns
        filtered_returns = position * aligned["returns"] - cost_series

        # Buy-and-hold returns (benchmark)
        bnh_returns = aligned["returns"]

        metrics = {
            "favorable_regimes": [
                regime_labels.get(s, f"State_{s}") for s in favorable_regimes
            ],
            "pct_time_invested": position.mean() * 100,
            "total_regime_switches": int(switches.sum()),
            "total_switching_cost_bps": switches.sum() * cost_per_switch * 10000,
            # Filtered strategy metrics
            "filtered_sharpe": self._sharpe(filtered_returns, rf_daily, ann),
            "filtered_sortino": self._sortino(filtered_returns, rf_daily, ann),
            "filtered_annual_return": filtered_returns.mean() * ann,
            "filtered_annual_vol": filtered_returns.std() * np.sqrt(ann),
            "filtered_max_drawdown": self._max_drawdown(filtered_returns),
            "filtered_calmar": self._calmar(filtered_returns, ann),
            # Buy-and-hold benchmark
            "bnh_sharpe": self._sharpe(bnh_returns, rf_daily, ann),
            "bnh_sortino": self._sortino(bnh_returns, rf_daily, ann),
            "bnh_annual_return": bnh_returns.mean() * ann,
            "bnh_annual_vol": bnh_returns.std() * np.sqrt(ann),
            "bnh_max_drawdown": self._max_drawdown(bnh_returns),
            "bnh_calmar": self._calmar(bnh_returns, ann),
        }

        # Improvement metrics
        metrics["sharpe_improvement"] = (
            metrics["filtered_sharpe"] - metrics["bnh_sharpe"]
        )
        metrics["drawdown_improvement"] = (
            metrics["bnh_max_drawdown"] - metrics["filtered_max_drawdown"]
        )

        # Cumulative return series for plotting
        metrics["_filtered_cumulative"] = (1 + filtered_returns).cumprod()
        metrics["_bnh_cumulative"] = (1 + bnh_returns).cumprod()

        return metrics

    def evaluate_filter_value_unbiased(
        self,
        oos_favorable: pd.Series,
        returns: pd.Series,
        regime_labels: Dict[int, str],
        states: pd.Series,
    ) -> Dict[str, Any]:
        """
        THE HONEST TEST: regime-filtered vs buy-and-hold using ONLY
        in-fold favorable regime decisions (zero look-ahead).

        Parameters
        ----------
        oos_favorable : pd.Series of bool
            Per-day mask: True = the fold's training data determined this
            day's regime was favorable. Created by WalkForwardEngine.
        returns : pd.Series
            Log returns of the asset.
        regime_labels : dict
            Regime label mapping.
        states : pd.Series
            Regime state predictions (for reporting).
        """
        aligned = pd.DataFrame(
            {"favorable": oos_favorable, "returns": returns, "state": states}
        ).dropna()

        ann = self._ann
        rf_daily = self._rf_daily
        cost_per_switch = self._cost_per_switch

        position = aligned["favorable"].astype(float)
        switches = (position != position.shift()).fillna(False).astype(float)
        cost_series = switches * cost_per_switch
        filtered_returns = position * aligned["returns"] - cost_series
        bnh_returns = aligned["returns"]

        # Determine which regimes ended up being favorable (for reporting)
        favorable_states = aligned.loc[aligned["favorable"], "state"].unique()
        favorable_names = [regime_labels.get(s, f"State_{s}") for s in favorable_states]

        metrics = {
            "favorable_regimes": favorable_names,
            "pct_time_invested": position.mean() * 100,
            "total_regime_switches": int(switches.sum()),
            "total_switching_cost_bps": switches.sum() * cost_per_switch * 10000,
            "filtered_sharpe": self._sharpe(filtered_returns, rf_daily, ann),
            "filtered_sortino": self._sortino(filtered_returns, rf_daily, ann),
            "filtered_annual_return": filtered_returns.mean() * ann,
            "filtered_annual_vol": filtered_returns.std() * np.sqrt(ann),
            "filtered_max_drawdown": self._max_drawdown(filtered_returns),
            "filtered_calmar": self._calmar(filtered_returns, ann),
            "bnh_sharpe": self._sharpe(bnh_returns, rf_daily, ann),
            "bnh_sortino": self._sortino(bnh_returns, rf_daily, ann),
            "bnh_annual_return": bnh_returns.mean() * ann,
            "bnh_annual_vol": bnh_returns.std() * np.sqrt(ann),
            "bnh_max_drawdown": self._max_drawdown(bnh_returns),
            "bnh_calmar": self._calmar(bnh_returns, ann),
        }

        metrics["sharpe_improvement"] = (
            metrics["filtered_sharpe"] - metrics["bnh_sharpe"]
        )
        metrics["drawdown_improvement"] = (
            metrics["bnh_max_drawdown"] - metrics["filtered_max_drawdown"]
        )
        metrics["_filtered_cumulative"] = (1 + filtered_returns).cumprod()
        metrics["_bnh_cumulative"] = (1 + bnh_returns).cumprod()

        return metrics

    # --- Helper methods ---

    @staticmethod
    def _sharpe(returns: pd.Series, rf_daily: float, ann_factor: int) -> float:
        excess = returns - rf_daily
        if excess.std() < 1e-12:
            return 0.0
        return (excess.mean() / excess.std()) * np.sqrt(ann_factor)

    @staticmethod
    def _sortino(returns: pd.Series, rf_daily: float, ann_factor: int) -> float:
        excess = returns - rf_daily
        downside = excess[excess < 0]
        if len(downside) == 0 or downside.std() < 1e-12:
            return 0.0
        return (excess.mean() / downside.std()) * np.sqrt(ann_factor)

    @staticmethod
    def _max_drawdown(returns: pd.Series) -> float:
        cumulative = (1 + returns).cumprod()
        running_max = cumulative.cummax()
        drawdown = (cumulative - running_max) / running_max
        return drawdown.min()

    @staticmethod
    def _calmar(returns: pd.Series, ann_factor: int) -> float:
        annual_ret = returns.mean() * ann_factor
        cum = (1 + returns).cumprod()
        running_max = cum.cummax()
        dd = ((cum - running_max) / running_max).min()
        if abs(dd) < 1e-12:
            return 0.0
        return annual_ret / abs(dd)

