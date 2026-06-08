"""PortfolioConstructor — thin orchestrator for the 6-stage pipeline."""

import numpy as np
import pandas as pd
from typing import Dict, Optional

from regime.config import MasterConfig
from regime.portfolio.config import PortfolioConfig
from regime.portfolio.stages import (
    compute_probability_positions,
    apply_vol_targeting,
    compute_regime_alpha_scores,
    apply_alpha_weighted_risk_parity,
    apply_drawdown_brake,
    smooth_positions,
)


class PortfolioConstructor:
    """Full pipeline: prob sizing → vol target → alpha risk parity → drawdown brake → cash return."""

    def __init__(self, config: MasterConfig, portfolio_config: PortfolioConfig = None):
        self.cfg = config
        self.pcfg = portfolio_config or PortfolioConfig()

    def construct(
        self,
        returns: Dict[str, pd.Series],
        state_probs: Dict[str, pd.DataFrame],
        folds_per_asset: Dict[str, list],
        states: Dict[str, pd.Series],
        features: Dict[str, pd.DataFrame],
        ann_factors: Dict[str, int] = None,
    ) -> Dict:
        tickers = list(returns.keys())
        n_assets = len(tickers)

        if n_assets == 0:
            raise ValueError("No assets provided")

        default_ann = self.cfg.evaluation.trading_days_per_year
        rf_daily = self.cfg.evaluation.risk_free_rate / default_ann
        if ann_factors is None:
            ann_factors = {t: self.cfg.trading_days(t) for t in tickers}

        # === Stage 1: Probability positions ===
        prob_positions = compute_probability_positions(
            state_probs=state_probs,
            folds_per_asset=folds_per_asset,
            prob_floor=self.pcfg.prob_floor,
        )
        if prob_positions.empty:
            raise ValueError("No probability positions computed")

        # === Stage 2: Vol targeting ===
        vol_positions = apply_vol_targeting(
            positions=prob_positions,
            returns=returns,
            target_vol=self.pcfg.target_vol,
            vol_lookback=self.pcfg.vol_lookback,
            vol_floor=self.pcfg.vol_floor,
            vol_cap=self.pcfg.vol_cap,
            max_leverage=self.pcfg.max_leverage,
            ann_factor=default_ann,
        )

        # === Stage 3: Alpha-weighted risk parity ===
        if n_assets > 1:
            alpha_scores = compute_regime_alpha_scores(
                prob_positions=prob_positions,
                returns=returns,
                lookback=252,
                ann_factor=default_ann,
                rf_daily=rf_daily,
            )
            final_positions, rp_weights = apply_alpha_weighted_risk_parity(
                positions=vol_positions,
                returns=returns,
                alpha_scores=alpha_scores,
                vol_lookback=self.pcfg.rp_vol_lookback,
                ann_factor=default_ann,
                min_weight=self.pcfg.min_weight,
                alpha_power=self.pcfg.alpha_weight_power,
                alpha_threshold=self.pcfg.alpha_threshold,
                exposure_budget=self.pcfg.exposure_budget,
            )
        else:
            final_positions = vol_positions
            alpha_scores = {tickers[0]: 1.0}
            rp_weights = None

        # === Stage 3.5: Position smoothing ===
        final_positions = smooth_positions(
            final_positions, alpha=self.pcfg.position_ema_alpha
        )

        # === Stage 3.7: Alpha enhancements (Tier 1) ===
        enhancement_diagnostics = {}
        if self.pcfg.enable_multi_timeframe or self.pcfg.enable_momentum:
            try:
                from regime.enhancements import (
                    EnhancementConfig,
                    apply_enhancements,
                )

                ecfg = EnhancementConfig(
                    enable_spillover=True,
                    enable_multi_timeframe=self.pcfg.enable_multi_timeframe,
                    enable_momentum=self.pcfg.enable_momentum,
                )
                final_positions, enhancement_diagnostics = apply_enhancements(
                    final_positions, returns, state_probs, folds_per_asset, ecfg
                )
            except Exception as e:
                print(f"  [Enhancement failed: {e}]")

        # === Stage 3.8: Total exposure cap ===
        if self.pcfg.max_total_exposure > 0:
            max_total_exp = self.pcfg.max_total_exposure
        else:
            n_active = sum(
                1 for a in alpha_scores.values() if a >= self.pcfg.alpha_threshold
            )
            max_total_exp = self.pcfg.max_leverage * max(n_active, 1) * 0.6
        daily_total = final_positions.sum(axis=1)
        over_exposed = daily_total > max_total_exp
        if over_exposed.any():
            scale_factor = max_total_exp / daily_total.where(
                over_exposed, max_total_exp
            )
            final_positions = final_positions.multiply(scale_factor, axis=0)

        # === Stage 4: Compute raw portfolio returns ===
        all_dates = final_positions.index
        raw_portfolio_returns = pd.Series(0.0, index=all_dates)
        asset_contributions = pd.DataFrame(0.0, index=all_dates, columns=tickers)

        binary_returns = pd.Series(0.0, index=all_dates)
        bnh_returns = pd.Series(0.0, index=all_dates)
        total_exposure = pd.Series(0.0, index=all_dates)

        for ticker in tickers:
            if ticker not in returns:
                continue

            ret = returns[ticker].reindex(all_dates).fillna(0)
            pos = (
                final_positions[ticker].reindex(all_dates).fillna(0)
                if ticker in final_positions.columns
                else pd.Series(0, index=all_dates)
            )

            cost_per_unit = self.cfg.total_cost_bps(ticker) / 10000
            pos_change = pos.diff().abs().fillna(0)
            costs = pos_change * cost_per_unit * 0.5
            costs.iloc[0] = 0

            contribution = pos * ret - costs
            asset_contributions[ticker] = contribution
            raw_portfolio_returns += contribution
            total_exposure += pos.abs()

            if ticker in prob_positions.columns:
                binary_pos = (
                    prob_positions[ticker].reindex(all_dates).fillna(0) > 0.5
                ).astype(float)
                binary_switches = (
                    (binary_pos != binary_pos.shift()).fillna(False).astype(float)
                )
                binary_cost = binary_switches * cost_per_unit
                binary_returns += (binary_pos * ret - binary_cost) / max(n_assets, 1)

            bnh_returns += ret / max(n_assets, 1)

        # === Stage 5: Cash return on uninvested capital ===
        if self.pcfg.apply_cash_return:
            cash_fraction = (1.0 - total_exposure / max(n_assets, 1)).clip(lower=0)
            cash_return = cash_fraction * rf_daily
            raw_portfolio_returns += cash_return

        # === Stage 6: Drawdown brake ===
        portfolio_returns, braked_positions = apply_drawdown_brake(
            raw_portfolio_returns,
            final_positions,
            dd_threshold_1=self.pcfg.dd_threshold_1,
            dd_threshold_2=self.pcfg.dd_threshold_2,
            dd_threshold_3=self.pcfg.dd_threshold_3,
            min_exposure=self.pcfg.dd_min_exposure,
        )

        # === Metrics ===
        def _sharpe(r):
            ex = r - rf_daily
            return (
                (ex.mean() / ex.std() * np.sqrt(default_ann)) if ex.std() > 1e-12 else 0
            )

        def _sortino(r):
            ex = r - rf_daily
            ds = ex[ex < 0]
            return (
                (ex.mean() / ds.std() * np.sqrt(default_ann))
                if (len(ds) > 0 and ds.std() > 1e-12)
                else 0
            )

        def _max_dd(r):
            cum = (1 + r).cumprod()
            return ((cum - cum.cummax()) / cum.cummax()).min()

        def _calmar(r):
            ar = r.mean() * default_ann
            dd = abs(_max_dd(r))
            return ar / dd if dd > 1e-12 else 0

        per_asset = {}
        for ticker in tickers:
            c = asset_contributions[ticker].dropna()
            if len(c) < 10:
                continue
            avg_pos = (
                final_positions[ticker].reindex(c.index).mean()
                if ticker in final_positions.columns
                else 0
            )

            if avg_pos > 0.01:
                per_unit = c / avg_pos
                asset_sharpe = _sharpe(per_unit)
            else:
                asset_sharpe = 0.0

            per_asset[ticker] = {
                "sharpe": asset_sharpe,
                "annual_return": c.mean() * ann_factors.get(ticker, default_ann),
                "annual_vol": c.std() * np.sqrt(ann_factors.get(ticker, default_ann)),
                "avg_position": avg_pos,
                "avg_prob_position": prob_positions[ticker].reindex(c.index).mean()
                if ticker in prob_positions.columns
                else 0,
                "alpha_score": alpha_scores.get(ticker, 0.0),
            }

        valid_port = portfolio_returns.dropna()
        valid_raw = raw_portfolio_returns.reindex(valid_port.index).fillna(0)
        valid_binary = binary_returns.reindex(valid_port.index).fillna(0)
        valid_bnh = bnh_returns.reindex(valid_port.index).fillna(0)

        metrics = {
            "portfolio_sharpe": _sharpe(valid_port),
            "portfolio_sortino": _sortino(valid_port),
            "portfolio_annual_return": valid_port.mean() * default_ann,
            "portfolio_annual_vol": valid_port.std() * np.sqrt(default_ann),
            "portfolio_max_drawdown": _max_dd(valid_port),
            "portfolio_calmar": _calmar(valid_port),
            "raw_sharpe": _sharpe(valid_raw),
            "raw_max_drawdown": _max_dd(valid_raw),
            "binary_sharpe": _sharpe(valid_binary),
            "binary_sortino": _sortino(valid_binary),
            "binary_annual_return": valid_binary.mean() * default_ann,
            "binary_annual_vol": valid_binary.std() * np.sqrt(default_ann),
            "binary_max_drawdown": _max_dd(valid_binary),
            "binary_calmar": _calmar(valid_binary),
            "bnh_sharpe": _sharpe(valid_bnh),
            "bnh_sortino": _sortino(valid_bnh),
            "bnh_annual_return": valid_bnh.mean() * default_ann,
            "bnh_annual_vol": valid_bnh.std() * np.sqrt(default_ann),
            "bnh_max_drawdown": _max_dd(valid_bnh),
            "bnh_calmar": _calmar(valid_bnh),
            "n_assets": n_assets,
            "alpha_scores": alpha_scores,
            "per_asset": per_asset,
            "enhancement_diagnostics": enhancement_diagnostics,
        }

        return {
            "metrics": metrics,
            "portfolio_returns": valid_port,
            "raw_returns": valid_raw,
            "binary_returns": valid_binary,
            "bnh_returns": valid_bnh,
            "positions": final_positions,
            "braked_positions": braked_positions,
            "prob_positions": prob_positions,
            "vol_positions": vol_positions,
            "rp_weights": rp_weights,
            "asset_contributions": asset_contributions,
        }
