"""
pipeline.py — Full Pipeline Orchestration for Market Regime Classifier.

Executes per asset:
    1. Data acquisition (yfinance, per-group date ranges)
    2. Feature engineering
    3. Full-sample HMM fit (exploratory)
    4. HMM Walk-Forward Optimization (unbiased, in-fold regime selection)
    5. Evaluation (stability, financial, filter value)
    6. Save results

Usage:
    # Via console script:
    regime-pipeline

    # Or programmatically:
    from regime.cli.pipeline import main
    from regime.config import config_multi_asset
    main(config_multi_asset())
"""

import sys
import json
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
from datetime import datetime
from typing import Dict
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import partial

import yfinance as yf

from regime.config import MasterConfig, AssetGroup
from regime.core import (
    FeatureEngineer,
    HMMRegimeClassifier,
    WalkForwardEngine,
    RegimeEvaluator,
    smooth_regimes,
)
from regime.viz import RegimeVisualizer
from regime.utils.data import fetch_group_data, fetch_all_data

# Parallel processing configuration
MAX_WORKERS = None  # None = use all available CPU cores


# =============================================================================
# EVALUATION HELPER
# =============================================================================


def print_filter_metrics(metrics: Dict, label: str = ""):
    print(
        f"\n  --- Filter Value{' (' + label + ')' if label else ''}: "
        f"Regime-Filtered vs Buy-and-Hold (UNBIASED) ---"
    )
    print(f"  Favorable regimes:  {metrics.get('favorable_regimes', [])}")
    print(f"  % Time invested:    {metrics['pct_time_invested']:.1f}%")
    print(f"  Regime switches:    {metrics['total_regime_switches']}")
    print(f"  Switching cost:     {metrics['total_switching_cost_bps']:.1f} bps total")
    print()
    print(f"  {'Metric':<25} {'Filtered':>12} {'Buy&Hold':>12} {'Delta':>12}")
    print(f"  {'-' * 61}")
    for metric in [
        "sharpe",
        "sortino",
        "annual_return",
        "annual_vol",
        "max_drawdown",
        "calmar",
    ]:
        f_val = metrics.get(f"filtered_{metric}", 0)
        b_val = metrics.get(f"bnh_{metric}", 0)
        delta = f_val - b_val
        if "return" in metric or "vol" in metric or "drawdown" in metric:
            print(f"  {metric:<25} {f_val:>11.2%} {b_val:>11.2%} {delta:>+11.2%}")
        else:
            print(f"  {metric:<25} {f_val:>12.3f} {b_val:>12.3f} {delta:>+12.3f}")


# =============================================================================
# SINGLE-ASSET PIPELINE
# =============================================================================


def _process_single_asset_wrapper(
    ticker: str,
    ohlcv: pd.DataFrame,
    benchmark_returns: pd.Series,
    config: MasterConfig,
    output_dir: Path,
    spillover_data: Dict = None,
) -> Dict:
    """Wrapper for parallel processing - captures exceptions."""
    try:
        return run_single_asset_pipeline(
            ticker, ohlcv, benchmark_returns, config, output_dir, spillover_data
        )
    except Exception as e:
        print(f"\n  PIPELINE FAILED for {ticker}: {e}")
        import traceback
        traceback.print_exc()
        return None


def run_single_asset_pipeline(
    ticker: str,
    ohlcv: pd.DataFrame,
    benchmark_returns: pd.Series,
    config: MasterConfig,
    output_dir: Path,
    spillover_data: Dict = None,
) -> Dict:
    group = config.data.get_group_for_ticker(ticker)
    ann_days = config.trading_days(ticker)
    cost_bps = config.total_cost_bps(ticker)

    print(f"\n{'=' * 70}")
    print(f" ASSET: {ticker}  [{group.name}]")
    print(f" Cost: {cost_bps:.0f} bps RT | Ann days: {ann_days}")
    if config.features.enable_spillover:
        print(f" Spillover: ENABLED")
    print(f"{'=' * 70}")

    asset_dir = output_dir / ticker.replace("=", "_").replace("^", "_")
    asset_dir.mkdir(parents=True, exist_ok=True)

    log_returns = np.log(ohlcv["Close"] / ohlcv["Close"].shift(1))

    # ------------------------------------------------------------------
    # STEP 1: Feature Engineering
    # ------------------------------------------------------------------
    print("\n[1/5] Feature Engineering...")
    fe = FeatureEngineer(config.features)
    features = fe.compute_all_features(
        ohlcv, benchmark_returns, spillover_data=spillover_data
    )

    n_total = len(features)
    n_valid = features.drop(columns=["log_returns"], errors="ignore").dropna().shape[0]
    print(
        f"  Total rows: {n_total} | Valid: {n_valid} | Features: {len(features.columns)}"
    )

    # ------------------------------------------------------------------
    # STEP 2: Full-Sample HMM (exploratory)
    # ------------------------------------------------------------------
    print("\n[2/5] Full-Sample HMM Fit (exploratory)...")
    classifier = HMMRegimeClassifier(config)
    full_result = classifier.fit(features)

    print(f"  States: {config.hmm.n_states} | Labels: {full_result.regime_labels}")
    cols = ["label", "count", "pct_of_total", "avg_duration_days"]
    for c in ["mean_hurst", "mean_adx", "mean_realized_vol_21d"]:
        if c in full_result.regime_stats.columns:
            cols.append(c)
    print(f"\n{full_result.regime_stats[cols].to_string(index=False)}")

    fig = RegimeVisualizer.plot_regime_overlay(
        ohlcv["Close"],
        full_result.states,
        full_result.regime_labels,
        title=f"{ticker} — Full-Sample Regimes",
        save_path=str(asset_dir / "full_sample_regimes.png"),
    )
    plt.close(fig)

    fig = RegimeVisualizer.plot_state_probabilities(
        full_result.state_probabilities,
        full_result.regime_labels,
        title=f"{ticker} — Regime Probabilities",
        save_path=str(asset_dir / "full_sample_probabilities.png"),
    )
    plt.close(fig)

    fig = RegimeVisualizer.plot_regime_stats_heatmap(
        full_result.regime_stats,
        save_path=str(asset_dir / "regime_feature_heatmap.png"),
    )
    plt.close(fig)
    print("  [Saved] full_sample_regimes.png, probabilities.png, heatmap.png")

    # ------------------------------------------------------------------
    # STEP 3: Walk-Forward — Viterbi (standard backtest)
    # ------------------------------------------------------------------
    print("\n[3/6] HMM Walk-Forward — Viterbi (standard)...")
    wf_viterbi = WalkForwardEngine(config)
    vit_states, vit_probs, vit_favorable, vit_folds = wf_viterbi.run(
        features, returns_series=log_returns, ticker=ticker, online_mode=False
    )

    vit_smooth = smooth_regimes(vit_states, config.evaluation.min_regime_duration)
    vit_fav_smooth = pd.Series(False, index=vit_smooth.index)
    for fold in vit_folds:
        m = (vit_smooth.index >= fold.test_start) & (vit_smooth.index <= fold.test_end)
        vit_fav_smooth.loc[m] = vit_smooth.loc[m].isin(fold.train_favorable_regimes)

    labels = wf_viterbi.aligned_labels or full_result.regime_labels

    fig = RegimeVisualizer.plot_regime_overlay(
        ohlcv["Close"],
        vit_smooth,
        labels,
        title=f"{ticker} — Viterbi WFO Regimes",
        save_path=str(asset_dir / "wfo_viterbi_regimes.png"),
    )
    plt.close(fig)

    # ------------------------------------------------------------------
    # STEP 4: Walk-Forward — Online (real-time simulation)
    # ------------------------------------------------------------------
    print(f"\n[4/6] HMM Walk-Forward — Online (real-time)...")
    wf_online = WalkForwardEngine(config)
    onl_states, onl_probs, onl_favorable, onl_folds = wf_online.run(
        features, returns_series=log_returns, ticker=ticker, online_mode=True
    )

    onl_smooth = smooth_regimes(onl_states, config.evaluation.min_regime_duration)
    onl_fav_smooth = pd.Series(False, index=onl_smooth.index)
    for fold in onl_folds:
        m = (onl_smooth.index >= fold.test_start) & (onl_smooth.index <= fold.test_end)
        onl_fav_smooth.loc[m] = onl_smooth.loc[m].isin(fold.train_favorable_regimes)

    fig = RegimeVisualizer.plot_regime_overlay(
        ohlcv["Close"],
        onl_smooth,
        labels,
        title=f"{ticker} — Online (Causal) WFO Regimes",
        save_path=str(asset_dir / "wfo_online_regimes.png"),
    )
    plt.close(fig)

    # ------------------------------------------------------------------
    # STEP 5: Evaluation — both modes + comparison
    # ------------------------------------------------------------------
    print(f"\n[5/6] Evaluation...")
    evaluator = RegimeEvaluator(config, ticker=ticker)

    stability = evaluator.evaluate_stability(vit_smooth, labels)
    print(
        f"\n  Stability (Viterbi): OOS={stability['total_predictions']}d | "
        f"Transitions={stability['total_transitions']} | "
        f"Rate={stability['transition_rate']:.4f}"
    )
    for key, val in stability.items():
        if "avg_duration" in key:
            print(f"  {key}: {val:.1f} days")

    financial = evaluator.evaluate_financial(vit_smooth, log_returns, labels)
    print(f"\n  Regime Separation Ratio: {financial['regime_separation_ratio']:.6f}")
    for key, val in financial.items():
        if key.startswith("_") or "unconditional" in key or "separation" in key:
            continue
        if isinstance(val, float):
            if "sharpe" in key or "sortino" in key:
                print(f"  {key}: {val:.3f}")
            elif "return" in key or "vol" in key or "drawdown" in key:
                print(f"  {key}: {val:.2%}")

    # Viterbi filter
    vit_filter = evaluator.evaluate_filter_value_unbiased(
        vit_fav_smooth, log_returns, labels, vit_smooth
    )
    print_filter_metrics(vit_filter, f"{ticker} Viterbi")
    fig = RegimeVisualizer.plot_cumulative_comparison(
        vit_filter,
        title=f"{ticker} — Viterbi Filtered vs BnH",
        save_path=str(asset_dir / "cumulative_viterbi.png"),
    )
    plt.close(fig)

    # Online filter
    onl_filter = evaluator.evaluate_filter_value_unbiased(
        onl_fav_smooth, log_returns, labels, onl_smooth
    )
    print_filter_metrics(onl_filter, f"{ticker} Online (Real-Time)")
    fig = RegimeVisualizer.plot_cumulative_comparison(
        onl_filter,
        title=f"{ticker} — Online Filtered vs BnH",
        save_path=str(asset_dir / "cumulative_online.png"),
    )
    plt.close(fig)

    # Head-to-head comparison
    print(f"\n  --- Viterbi vs Online (Timing Degradation) ---")
    print(f"  {'Metric':<25} {'Viterbi':>12} {'Online':>12} {'Degradation':>12}")
    print(f"  {'-' * 61}")
    for m in [
        "filtered_sharpe",
        "filtered_sortino",
        "filtered_annual_return",
        "filtered_annual_vol",
        "filtered_max_drawdown",
        "filtered_calmar",
    ]:
        v = vit_filter.get(m, 0)
        o = onl_filter.get(m, 0)
        delta = o - v
        name = m.replace("filtered_", "")
        if "return" in m or "vol" in m or "drawdown" in m:
            print(f"  {name:<25} {v:>11.2%} {o:>11.2%} {delta:>+11.2%}")
        else:
            print(f"  {name:<25} {v:>12.3f} {o:>12.3f} {delta:>+12.3f}")

    # ------------------------------------------------------------------
    # STEP 6: Save Results
    # ------------------------------------------------------------------
    print(f"\n[6/6] Saving results...")

    # Save OOS predictions (both modes)
    oos_output = pd.DataFrame(
        {
            "date": vit_smooth.index,
            "viterbi_state": vit_smooth.values,
            "viterbi_label": vit_smooth.map(labels).values,
            "viterbi_favorable": vit_fav_smooth.reindex(vit_smooth.index).values,
            "online_state": onl_smooth.reindex(vit_smooth.index).values,
            "online_favorable": onl_fav_smooth.reindex(vit_smooth.index).values,
        }
    )
    for col in vit_probs.columns:
        oos_output[f"viterbi_{col}"] = vit_probs[col].reindex(vit_smooth.index).values
    for col in onl_probs.columns:
        oos_output[f"online_{col}"] = onl_probs[col].reindex(vit_smooth.index).values
    oos_output.to_csv(asset_dir / "oos_regime_predictions.csv", index=False)

    # Save fold data for fast portfolio-only reruns
    import json as _json

    fold_records = []
    for fold in onl_folds:
        fold_records.append(
            {
                "test_start": str(fold.test_start),
                "test_end": str(fold.test_end),
                "train_favorable_regimes": [
                    int(s) for s in fold.train_favorable_regimes
                ],
            }
        )
    with open(asset_dir / "online_folds.json", "w") as f:
        _json.dump(fold_records, f, indent=2)

    # Save trained HMM model for live deployment
    import pickle as _pickle

    try:
        deploy_classifier = HMMRegimeClassifier(config)
        feature_cols = [c for c in features.columns if c != "log_returns"]
        train_data = (
            features[feature_cols].dropna().iloc[-config.walk_forward.train_window :]
        )
        deploy_result = deploy_classifier.fit(train_data)

        model_save = {
            "hmm_model": deploy_classifier.model,
            "scaler": deploy_classifier.scaler,
            "feature_names": deploy_classifier.feature_names,
            "n_states": config.hmm.n_states,
            "favorable_regimes": [int(s) for s in onl_folds[-1].train_favorable_regimes]
            if onl_folds
            else [0],
        }
        with open(asset_dir / "hmm_model.pkl", "wb") as f:
            _pickle.dump(model_save, f)
        print(f"  [Model saved for live deployment]")
    except Exception as e:
        print(f"  [Model save failed: {e}]")

    # Save metrics
    serializable = {}
    for name, d in [
        ("viterbi_filter", vit_filter),
        ("online_filter", onl_filter),
        ("stability", stability),
        ("financial", financial),
    ]:
        serializable[name] = {
            k: (
                float(v)
                if isinstance(v, (np.floating, np.integer))
                else v.tolist()
                if isinstance(v, np.ndarray)
                else v
            )
            for k, v in d.items()
            if not k.startswith("_")
        }
    serializable["asset_group"] = group.name
    serializable["cost_bps_rt"] = cost_bps
    with open(asset_dir / "evaluation_metrics.json", "w") as f:
        json.dump(serializable, f, indent=2, default=str)

    full_result.regime_stats.to_csv(asset_dir / "regime_statistics.csv", index=False)
    print(f"  [Saved] oos_regime_predictions.csv, evaluation_metrics.json")

    return {
        "ticker": ticker,
        "group": group.name,
        "n_folds": len(vit_folds),
        "n_oos_days": len(vit_smooth),
        "cost_bps": cost_bps,
        "viterbi": {k: v for k, v in vit_filter.items() if not k.startswith("_")},
        "online": {k: v for k, v in onl_filter.items() if not k.startswith("_")},
        # Raw time series for portfolio module
        "_log_returns": log_returns,
        "_onl_probs": onl_probs,
        "_onl_states": onl_smooth,
        "_onl_folds": onl_folds,
        "_features": features,
        "_labels": labels,
    }


# =============================================================================
# CROSS-ASSET SUMMARY
# =============================================================================


def print_cross_asset_summary(results: list):
    print(f"\n{'=' * 95}")
    print(" CROSS-ASSET SUMMARY (UNBIASED — In-Fold Favorable Selection)")
    print(f"{'=' * 95}")

    header = (
        f"  {'Ticker':<12} {'Mode':<12} {'Sharpe':>8} {'BnH':>8} "
        f"{'MaxDD':>8} {'BnH DD':>8} {'%Inv':>6} {'Cost':>6}"
    )
    print(header)
    print(f"  {'-' * (len(header) - 2)}")

    for r in results:
        for mode_key, mode_name in [("viterbi", "Viterbi"), ("online", "Online")]:
            fv = r.get(mode_key)
            if fv is None:
                continue
            print(
                f"  {r['ticker']:<12} "
                f"{mode_name:<12} "
                f"{fv.get('filtered_sharpe', 0):>8.3f} "
                f"{fv.get('bnh_sharpe', 0):>8.3f} "
                f"{fv.get('filtered_max_drawdown', 0):>7.1%} "
                f"{fv.get('bnh_max_drawdown', 0):>7.1%} "
                f"{fv.get('pct_time_invested', 0):>5.1f}% "
                f"{r['cost_bps']:>5.0f}"
            )


# =============================================================================
# MAIN
# =============================================================================


def _parse_args():
    import argparse

    parser = argparse.ArgumentParser(
        prog="regime-pipeline",
        description="HMM-based Market Regime Classifier — full pipeline",
    )
    parser.add_argument(
        "--config",
        choices=[
            "equities", "multi", "crypto", "forex",
            "survivorship", "default",
        ],
        default="survivorship",
        help="Asset universe preset (default: survivorship)",
    )
    parser.add_argument(
        "--stock",
        type=str,
        default=None,
        help="Single stock deep-dive, e.g. --stock TSLA",
    )
    parser.add_argument(
        "--stocks",
        nargs="+",
        default=None,
        help="Custom stock list, e.g. --stocks AAPL MSFT NVDA",
    )
    return parser.parse_args()


def main(config: MasterConfig = None):
    if config is None:
        args = _parse_args()

        from regime.config import (
            config_equities_only,
            config_multi_asset,
            config_crypto,
            config_forex,
            config_single_stock,
            config_stocks,
            config_survivorship_adjusted,
        )

        if args.stock:
            config = config_single_stock(args.stock)
        elif args.stocks:
            config = config_stocks(args.stocks)
        else:
            presets = {
                "equities": config_equities_only,
                "multi": config_multi_asset,
                "crypto": config_crypto,
                "forex": config_forex,
                "survivorship": config_survivorship_adjusted,
                "default": MasterConfig,
            }
            config = presets[args.config]()

    print("=" * 70)
    print(" MARKET REGIME CLASSIFIER — HMM Pipeline")
    print(f" {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # Print universe
    print(f"\nAsset Universe:")
    for g in config.data.asset_groups:
        cost = config.total_cost_bps(g.tickers[0]) if g.tickers else 0
        print(f"  {g.name}: {g.tickers}")
        print(
            f"    Date: {g.start_date} -> {g.end_date} | "
            f"Benchmark: {g.benchmark} | Cost: {cost:.0f} bps RT"
        )

    print(
        f"\nHMM: {config.hmm.n_states} states | "
        f"WFO: {config.walk_forward.train_window}d train, "
        f"{config.walk_forward.test_window}d test, "
        f"{config.walk_forward.embargo_days}d embargo"
    )

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    # Fetch data
    print(f"\nFetching market data...")
    all_data = fetch_all_data(config)

    if not all_data:
        print("ERROR: No data fetched.")
        sys.exit(1)

    # Compute per-group benchmark returns
    benchmark_cache = {}
    for group in config.data.asset_groups:
        if group.benchmark in all_data and group.benchmark not in benchmark_cache:
            benchmark_cache[group.benchmark] = np.log(
                all_data[group.benchmark]["Close"]
                / all_data[group.benchmark]["Close"].shift(1)
            )

    # Fetch cross-asset spillover data (if enabled)
    spillover_data = None
    if config.features.enable_spillover:
        print(f"\nFetching spillover indicators: {config.features.spillover_tickers}")
        try:
            from regime.enhancements import fetch_spillover_data

            spillover_data = fetch_spillover_data(
                config.features.spillover_tickers,
                start_date="2004-01-01",
            )
            print(f"  Loaded: {list(spillover_data.keys())}")
        except Exception as e:
            print(f"  Spillover fetch failed: {e}")
            spillover_data = None

    # Run pipeline per asset with parallel processing
    all_results = []
    total_assets = len(all_data)
    completed = 0
    successful = 0
    failed = 0

    print(f"\nProcessing {total_assets} assets in parallel using {MAX_WORKERS or 'all'} workers...")

    # Prepare arguments for parallel processing
    process_args = []
    for ticker, ohlcv in all_data.items():
        group = config.data.get_group_for_ticker(ticker)
        bench_returns = benchmark_cache.get(group.benchmark)
        process_args.append((ticker, ohlcv, bench_returns, config, output_dir, spillover_data))

    # Parallel processing
    process_func = partial(_process_single_asset_wrapper)

    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
        # Submit all tasks
        future_to_ticker = {
            executor.submit(
                _process_single_asset_wrapper,
                ticker, ohlcv, bench_returns, config, output_dir, spillover_data
            ): ticker
            for ticker, ohlcv, bench_returns, _, _, _ in process_args
        }

        # Process results as they complete
        for future in as_completed(future_to_ticker):
            ticker = future_to_ticker[future]
            completed += 1

            try:
                result = future.result()
                if result:
                    all_results.append(result)
                    successful += 1
                    print(f"\n[{completed}/{total_assets}] ✓ {ticker} completed successfully ({successful} success, {failed} failed)")
                else:
                    failed += 1
                    print(f"\n[{completed}/{total_assets}] ✗ {ticker} failed ({successful} success, {failed} failed)")
            except Exception as e:
                failed += 1
                print(f"\n[{completed}/{total_assets}] ✗ {ticker} error: {e} ({successful} success, {failed} failed)")

    print(f"\n{'=' * 70}")
    print(f" Processing complete: {successful} successful, {failed} failed out of {total_assets} assets")
    print(f"{'=' * 70}")

    if all_results:
        print_cross_asset_summary(all_results)

        # === INTEGRATED PORTFOLIO ===
        if len(all_results) >= 1:
            try:
                from regime.portfolio import (
                    PortfolioConstructor,
                    PortfolioConfig,
                    print_portfolio_report,
                )

                # Collect per-asset data
                port_returns = {}
                port_probs = {}
                port_folds = {}
                port_states = {}
                port_features = {}

                for r in all_results:
                    t = r["ticker"]
                    if "_log_returns" in r and "_onl_probs" in r:
                        port_returns[t] = r["_log_returns"]
                        port_probs[t] = r["_onl_probs"]
                        port_folds[t] = r["_onl_folds"]
                        port_states[t] = r["_onl_states"]
                        port_features[t] = r["_features"]

                if port_returns:
                    pc = PortfolioConstructor(config, PortfolioConfig())
                    port_results = pc.construct(
                        returns=port_returns,
                        state_probs=port_probs,
                        folds_per_asset=port_folds,
                        states=port_states,
                        features=port_features,
                    )
                    print_portfolio_report(port_results)

                    # Save portfolio equity curve
                    port_df = pd.DataFrame(
                        {
                            "portfolio": port_results["portfolio_returns"],
                            "binary_filter": port_results["binary_returns"],
                            "buy_and_hold": port_results["bnh_returns"],
                        }
                    )
                    port_df["portfolio_cumulative"] = (
                        1 + port_df["portfolio"]
                    ).cumprod()
                    port_df["binary_cumulative"] = (
                        1 + port_df["binary_filter"]
                    ).cumprod()
                    port_df["bnh_cumulative"] = (1 + port_df["buy_and_hold"]).cumprod()
                    port_df.to_csv(output_dir / "portfolio_backtest.csv")
                    print(f"\n  [Saved] portfolio_backtest.csv")

            except Exception as e:
                print(f"\n  [Portfolio construction failed: {e}]")
                import traceback

                traceback.print_exc()

    print(f"\n{'=' * 70}")
    print(f" Pipeline complete. Results: {output_dir.resolve()}")
    print(f"{'=' * 70}")


# =============================================================================
# ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    main()
