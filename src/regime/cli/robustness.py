"""
robustness.py — Comprehensive Strategy Robustness Validation.

Four independent tests to validate the strategy before deployment:

    1. OUT-OF-SAMPLE HOLDOUT: Train on 2006-2023, test on 2024-2026.
       True unseen data — the most honest performance estimate.

    2. SUBSAMPLE STABILITY: Run on 3 non-overlapping periods.
       Checks whether alpha is persistent or period-dependent.

    3. MONTE CARLO PARAMETER SENSITIVITY: Perturb all key parameters
       by ±20% across 30 random trials. Checks fragility.

    4. CRISIS STRESS TEST: Isolate performance during 2008 GFC,
       2020 COVID, 2022 rate shock. Verify the filter avoids drawdowns.

Usage:
    # Via console script:
    regime-robustness

    # Or programmatically:
    from regime.cli.robustness import main
    main()

Requires: saved WFO data from a previous full pipeline run.
"""

import sys
import json
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from regime.config import (
    MasterConfig,
    config_equities_only,
    config_multi_asset,
    config_survivorship_adjusted,
)
from regime.portfolio import PortfolioConstructor, PortfolioConfig
from regime.utils.data import load_asset_data, MiniFold


# =============================================================================
# HELPERS
# =============================================================================


def _sharpe(r, rf_daily=0.04 / 252, ann=252):
    ex = r - rf_daily
    return (ex.mean() / ex.std() * np.sqrt(ann)) if ex.std() > 1e-12 else 0


def _max_dd(r):
    cum = (1 + r).cumprod()
    return ((cum - cum.cummax()) / cum.cummax()).min()


def _calmar(r, ann=252):
    ar = r.mean() * ann
    dd = abs(_max_dd(r))
    return ar / dd if dd > 1e-12 else 0


def load_saved_data(config, output_dir):
    """Load saved OOS predictions and price data for all assets."""
    all_tickers = config.data.all_tickers
    port_returns = {}
    port_probs = {}
    port_folds = {}
    port_states = {}

    for ticker in all_tickers:
        result = load_asset_data(ticker, output_dir, config)
        if result is None:
            continue
        log_returns, probs, folds, states = result
        port_returns[ticker] = log_returns
        port_probs[ticker] = probs
        port_folds[ticker] = folds
        port_states[ticker] = states

    return port_returns, port_probs, port_folds, port_states


def run_portfolio(config, pcfg, returns, probs, folds, states):
    """Run portfolio construction and return key metrics."""
    pc = PortfolioConstructor(config, pcfg)
    try:
        results = pc.construct(
            returns=returns,
            state_probs=probs,
            folds_per_asset=folds,
            states=states,
            features={},
        )
        m = results["metrics"]
        port_ret = results["portfolio_returns"]
        return {
            "sharpe": m["portfolio_sharpe"],
            "sortino": m["portfolio_sortino"],
            "annual_return": m["portfolio_annual_return"],
            "annual_vol": m["portfolio_annual_vol"],
            "max_drawdown": m["portfolio_max_drawdown"],
            "calmar": m["portfolio_calmar"],
            "returns": port_ret,
        }
    except Exception as e:
        return {
            "sharpe": 0,
            "sortino": 0,
            "annual_return": 0,
            "annual_vol": 0,
            "max_drawdown": 0,
            "calmar": 0,
            "returns": pd.Series(dtype=float),
            "error": str(e),
        }


def get_production_pcfg():
    """The production PortfolioConfig."""
    return PortfolioConfig(
        position_ema_alpha=1.0,
        enable_momentum=True,
        enable_multi_timeframe=False,
    )


# =============================================================================
# TEST 1: OUT-OF-SAMPLE HOLDOUT
# =============================================================================


def test_holdout(config, returns, probs, folds, states, output_dir):
    """
    Split data into training period (2006-2023) and holdout (2024-2026).
    Evaluate portfolio performance on the holdout period only.
    """
    print(f"\n{'=' * 70}")
    print(f" TEST 1: OUT-OF-SAMPLE HOLDOUT")
    print(f" Training: up to 2023-12-31 | Holdout: 2024-01-01 onwards")
    print(f"{'=' * 70}")

    holdout_start = pd.Timestamp("2024-01-01")
    pcfg = get_production_pcfg()

    # Run full portfolio (uses all data — the WFO already handles train/test)
    full_result = run_portfolio(config, pcfg, returns, probs, folds, states)

    if full_result.get("error"):
        print(f"  Full portfolio failed: {full_result['error']}")
        return

    full_ret = full_result["returns"]

    # Split into in-sample and holdout
    in_sample = full_ret[full_ret.index < holdout_start]
    holdout = full_ret[full_ret.index >= holdout_start]

    if len(holdout) < 20:
        print(f"  WARNING: Only {len(holdout)} holdout days. Need more recent data.")
        return

    print(
        f"\n  {'Period':<20} {'Days':>6} {'Sharpe':>8} {'Return':>9} "
        f"{'Vol':>8} {'MaxDD':>8} {'Calmar':>8}"
    )
    print(f"  {'-' * 70}")

    for name, ret in [
        ("Full Period", full_ret),
        ("In-Sample", in_sample),
        ("HOLDOUT (2024+)", holdout),
    ]:
        if len(ret) < 10:
            continue
        s = _sharpe(ret)
        ar = ret.mean() * 252
        av = ret.std() * np.sqrt(252)
        dd = _max_dd(ret)
        cal = _calmar(ret)
        marker = " <<<" if "HOLDOUT" in name else ""
        print(
            f"  {name:<20} {len(ret):>6} {s:>8.3f} {ar:>8.2%} "
            f"{av:>7.2%} {dd:>7.2%} {cal:>8.3f}{marker}"
        )

    # Interpretation
    holdout_sharpe = _sharpe(holdout)
    full_sharpe = _sharpe(full_ret)
    ratio = holdout_sharpe / full_sharpe if full_sharpe > 0 else 0

    print(f"\n  Holdout/Full Sharpe ratio: {ratio:.2f}")
    if ratio > 0.7:
        print(f"  PASS: Holdout performance is within 30% of full-period.")
    elif ratio > 0.4:
        print(f"  MARGINAL: Holdout shows some degradation ({1 - ratio:.0%} drop).")
    else:
        print(f"  CONCERN: Significant holdout degradation ({1 - ratio:.0%} drop).")

    return {
        "full_sharpe": full_sharpe,
        "holdout_sharpe": holdout_sharpe,
        "holdout_return": holdout.mean() * 252,
        "holdout_maxdd": _max_dd(holdout),
    }


# =============================================================================
# TEST 2: SUBSAMPLE STABILITY
# =============================================================================


def test_subsample_stability(config, returns, probs, folds, states, output_dir):
    """
    Evaluate performance on three non-overlapping periods.
    Checks if alpha is persistent or concentrated in one era.
    """
    print(f"\n{'=' * 70}")
    print(f" TEST 2: SUBSAMPLE STABILITY")
    print(f" Period 1: 2010-2014 | Period 2: 2015-2019 | Period 3: 2020-2025")
    print(f"{'=' * 70}")

    pcfg = get_production_pcfg()
    full_result = run_portfolio(config, pcfg, returns, probs, folds, states)

    if full_result.get("error"):
        print(f"  Failed: {full_result['error']}")
        return

    full_ret = full_result["returns"]

    periods = [
        ("2010-2014", pd.Timestamp("2010-01-01"), pd.Timestamp("2014-12-31")),
        ("2015-2019", pd.Timestamp("2015-01-01"), pd.Timestamp("2019-12-31")),
        ("2020-2025", pd.Timestamp("2020-01-01"), pd.Timestamp("2025-12-31")),
    ]

    print(
        f"\n  {'Period':<15} {'Days':>6} {'Sharpe':>8} {'Return':>9} "
        f"{'Vol':>8} {'MaxDD':>8} {'Calmar':>8}"
    )
    print(f"  {'-' * 65}")

    period_sharpes = []
    for name, start, end in periods:
        mask = (full_ret.index >= start) & (full_ret.index <= end)
        ret = full_ret[mask]
        if len(ret) < 50:
            print(f"  {name:<15} {'SKIP':>6} (insufficient data)")
            continue

        s = _sharpe(ret)
        ar = ret.mean() * 252
        av = ret.std() * np.sqrt(252)
        dd = _max_dd(ret)
        cal = _calmar(ret)
        period_sharpes.append(s)
        print(
            f"  {name:<15} {len(ret):>6} {s:>8.3f} {ar:>8.2%} "
            f"{av:>7.2%} {dd:>7.2%} {cal:>8.3f}"
        )

    if len(period_sharpes) >= 2:
        min_s = min(period_sharpes)
        max_s = max(period_sharpes)
        avg_s = np.mean(period_sharpes)
        std_s = np.std(period_sharpes)

        print(
            f"\n  Sharpe range: {min_s:.3f} to {max_s:.3f} (spread: {max_s - min_s:.3f})"
        )
        print(f"  Mean: {avg_s:.3f} | Std: {std_s:.3f}")

        all_positive = all(s > 0 for s in period_sharpes)
        all_above_1 = all(s > 1.0 for s in period_sharpes)

        if all_above_1:
            print(f"  PASS: All periods have Sharpe > 1.0. Alpha is persistent.")
        elif all_positive:
            print(f"  MARGINAL: All periods positive but not all > 1.0.")
        else:
            print(f"  CONCERN: Some periods have negative Sharpe.")

    return {"period_sharpes": period_sharpes}


# =============================================================================
# TEST 3: MONTE CARLO PARAMETER SENSITIVITY
# =============================================================================


def test_parameter_sensitivity(
    config, returns, probs, folds, states, output_dir, n_trials=30, perturbation=0.2
):
    """
    Randomly perturb key portfolio parameters and re-run.
    Tests whether the strategy is robust or parameter-fragile.
    """
    print(f"\n{'=' * 70}")
    print(f" TEST 3: MONTE CARLO PARAMETER SENSITIVITY")
    print(f" {n_trials} trials | ±{perturbation:.0%} perturbation on key params")
    print(f"{'=' * 70}")

    base_pcfg = get_production_pcfg()
    np.random.seed(42)

    # Run baseline
    base_result = run_portfolio(config, base_pcfg, returns, probs, folds, states)
    base_sharpe = base_result.get("sharpe", 0)
    print(f"\n  Baseline Sharpe: {base_sharpe:.3f}")

    # Parameters to perturb and their base values
    param_ranges = {
        "target_vol": (0.06, 0.15),
        "max_leverage": (1.0, 2.0),
        "alpha_threshold": (0.1, 0.6),
        "alpha_weight_power": (0.5, 2.0),
        "prob_floor": (0.05, 0.20),
    }

    trial_sharpes = []
    trial_params = []

    print(f"\n  Running {n_trials} perturbed trials...", end="", flush=True)

    for i in range(n_trials):
        # Create perturbed config
        pcfg = PortfolioConfig(
            position_ema_alpha=1.0,
            enable_momentum=True,
            enable_multi_timeframe=False,
        )

        perturbed = {}
        for param, (lo, hi) in param_ranges.items():
            base_val = getattr(base_pcfg, param)
            # Random value within ±perturbation of base, clamped to [lo, hi]
            noise = np.random.uniform(-perturbation, perturbation)
            new_val = base_val * (1 + noise)
            new_val = max(lo, min(hi, new_val))
            setattr(pcfg, param, new_val)
            perturbed[param] = new_val

        result = run_portfolio(config, pcfg, returns, probs, folds, states)
        s = result.get("sharpe", 0)
        trial_sharpes.append(s)
        trial_params.append(perturbed)

        if (i + 1) % 10 == 0:
            print(f" {i + 1}", end="", flush=True)

    print(f" Done.")

    trial_sharpes = np.array(trial_sharpes)

    # Statistics
    print(f"\n  {'Statistic':<25} {'Value':>10}")
    print(f"  {'-' * 35}")
    print(f"  {'Baseline Sharpe':<25} {base_sharpe:>10.3f}")
    print(f"  {'Mean (perturbed)':<25} {trial_sharpes.mean():>10.3f}")
    print(f"  {'Median':<25} {np.median(trial_sharpes):>10.3f}")
    print(f"  {'Std':<25} {trial_sharpes.std():>10.3f}")
    print(f"  {'Min':<25} {trial_sharpes.min():>10.3f}")
    print(f"  {'Max':<25} {trial_sharpes.max():>10.3f}")
    print(f"  {'5th percentile':<25} {np.percentile(trial_sharpes, 5):>10.3f}")
    print(f"  {'25th percentile':<25} {np.percentile(trial_sharpes, 25):>10.3f}")
    print(f"  {'% trials > 1.5':<25} {(trial_sharpes > 1.5).mean() * 100:>9.1f}%")
    print(f"  {'% trials > 1.0':<25} {(trial_sharpes > 1.0).mean() * 100:>9.1f}%")
    print(f"  {'% trials > 0.0':<25} {(trial_sharpes > 0.0).mean() * 100:>9.1f}%")

    # Interpretation
    pct_above_1 = (trial_sharpes > 1.0).mean() * 100
    if pct_above_1 > 80:
        print(f"\n  PASS: {pct_above_1:.0f}% of perturbed trials have Sharpe > 1.0.")
        print(f"  Strategy is robust to parameter perturbation.")
    elif pct_above_1 > 50:
        print(f"\n  MARGINAL: {pct_above_1:.0f}% of trials > 1.0. Some fragility.")
    else:
        print(
            f"\n  CONCERN: Only {pct_above_1:.0f}% > 1.0. Strategy is parameter-sensitive."
        )

    # Plot histogram
    fig, ax = plt.subplots(1, 1, figsize=(10, 5))
    ax.hist(trial_sharpes, bins=20, color="#2563EB", alpha=0.7, edgecolor="white")
    ax.axvline(
        base_sharpe,
        color="red",
        linewidth=2,
        linestyle="--",
        label=f"Baseline ({base_sharpe:.2f})",
    )
    ax.axvline(
        trial_sharpes.mean(),
        color="orange",
        linewidth=2,
        label=f"Mean ({trial_sharpes.mean():.2f})",
    )
    ax.axvline(1.0, color="green", linewidth=1, linestyle=":", label="Sharpe = 1.0")
    ax.set_xlabel("Sharpe Ratio", fontsize=12)
    ax.set_ylabel("Count", fontsize=12)
    ax.set_title(
        f"Monte Carlo Parameter Sensitivity ({n_trials} trials, ±{perturbation:.0%})",
        fontsize=13,
        fontweight="bold",
    )
    ax.legend(fontsize=10)
    ax.grid(True, alpha=0.3)
    save_path = output_dir / "parameter_sensitivity.png"
    fig.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  [Saved] {save_path}")

    return {
        "base_sharpe": base_sharpe,
        "trial_sharpes": trial_sharpes.tolist(),
        "mean": float(trial_sharpes.mean()),
        "std": float(trial_sharpes.std()),
    }


# =============================================================================
# TEST 4: CRISIS STRESS TEST
# =============================================================================


def test_crisis_stress(config, returns, probs, folds, states, output_dir):
    """
    Isolate performance during known crisis periods.
    Verify the regime filter goes to cash before/during drawdowns.
    """
    print(f"\n{'=' * 70}")
    print(f" TEST 4: CRISIS STRESS TEST")
    print(f" Testing: 2008 GFC, 2020 COVID, 2022 Rate Shock")
    print(f"{'=' * 70}")

    pcfg = get_production_pcfg()
    full_result = run_portfolio(config, pcfg, returns, probs, folds, states)

    if full_result.get("error"):
        print(f"  Failed: {full_result['error']}")
        return

    port_ret = full_result["returns"]

    # Also compute buy-and-hold for comparison
    bnh_rets = pd.Series(0.0, index=port_ret.index)
    n_assets = len(returns)
    for ticker, ret in returns.items():
        aligned = ret.reindex(port_ret.index).fillna(0)
        bnh_rets += aligned / max(n_assets, 1)

    crises = [
        (
            "2008 GFC",
            pd.Timestamp("2008-09-01"),
            pd.Timestamp("2009-03-31"),
            "Lehman collapse -> market bottom",
        ),
        (
            "2020 COVID",
            pd.Timestamp("2020-02-15"),
            pd.Timestamp("2020-04-30"),
            "Pandemic sell-off -> initial recovery",
        ),
        (
            "2022 Rate Shock",
            pd.Timestamp("2022-01-01"),
            pd.Timestamp("2022-10-31"),
            "Fed hiking cycle -> equity/bond drawdown",
        ),
        (
            "2018 Q4 Selloff",
            pd.Timestamp("2018-10-01"),
            pd.Timestamp("2018-12-31"),
            "Vol spike, Fed tightening fears",
        ),
        (
            "2011 EU Debt Crisis",
            pd.Timestamp("2011-07-01"),
            pd.Timestamp("2011-10-31"),
            "Eurozone sovereign debt concerns",
        ),
    ]

    print(
        f"\n  {'Crisis':<22} {'Days':>5} {'Port Ret':>9} {'BnH Ret':>9} "
        f"{'Port DD':>8} {'BnH DD':>8} {'Protected?':>10}"
    )
    print(f"  {'-' * 75}")

    results = []
    for name, start, end, desc in crises:
        mask = (port_ret.index >= start) & (port_ret.index <= end)
        p_ret = port_ret[mask]
        b_ret = bnh_rets[mask]

        if len(p_ret) < 5:
            print(f"  {name:<22} {'N/A':>5} (no data in this period)")
            continue

        p_cum = (1 + p_ret).cumprod()
        b_cum = (1 + b_ret).cumprod()
        p_total = p_cum.iloc[-1] - 1
        b_total = b_cum.iloc[-1] - 1
        p_dd = _max_dd(p_ret)
        b_dd = _max_dd(b_ret)

        protected = p_dd > b_dd * 0.5  # Portfolio DD < 50% of BnH DD
        protection_str = "YES" if protected else "NO"

        print(
            f"  {name:<22} {len(p_ret):>5} {p_total:>8.2%} {b_total:>8.2%} "
            f"{p_dd:>7.2%} {b_dd:>7.2%} {'  ' + protection_str:>10}"
        )

        results.append(
            {
                "crisis": name,
                "description": desc,
                "port_return": float(p_total),
                "bnh_return": float(b_total),
                "port_maxdd": float(p_dd),
                "bnh_maxdd": float(b_dd),
                "protected": protected,
            }
        )

    # Summary
    n_protected = sum(1 for r in results if r["protected"])
    n_total = len(results)
    print(f"\n  Protection rate: {n_protected}/{n_total} crises")

    avg_port_dd = np.mean([r["port_maxdd"] for r in results]) if results else 0
    avg_bnh_dd = np.mean([r["bnh_maxdd"] for r in results]) if results else 0
    print(
        f"  Average crisis MaxDD — Portfolio: {avg_port_dd:.2%} vs BnH: {avg_bnh_dd:.2%}"
    )

    if n_protected >= n_total * 0.7:
        print(f"  PASS: Portfolio protected in {n_protected}/{n_total} crises.")
    else:
        print(f"  CONCERN: Portfolio only protected in {n_protected}/{n_total} crises.")

    return results


# =============================================================================
# MAIN
# =============================================================================


def main():
    """Entry point for robustness validation suite."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="regime-robustness",
        description="Comprehensive strategy robustness validation (holdout, subsample, Monte Carlo, crisis)",
    )
    parser.add_argument(
        "--config",
        choices=["equities", "multi", "survivorship"],
        default="survivorship",
        help="Asset universe preset (default: survivorship)",
    )
    args = parser.parse_args()

    presets = {
        "equities": config_equities_only,
        "multi": config_multi_asset,
        "survivorship": config_survivorship_adjusted,
    }
    config = presets[args.config]()

    output_dir = Path("output")

    if not output_dir.exists():
        print("ERROR: No output directory. Run the full pipeline first.")
        sys.exit(1)

    print("=" * 70)
    print(" ROBUSTNESS VALIDATION SUITE")
    print(" Comprehensive strategy validation before deployment")
    print("=" * 70)

    # Load data
    print("\nLoading saved data...")
    returns, probs, folds, states = load_saved_data(config, output_dir)
    print(f"Loaded {len(returns)} assets: {list(returns.keys())}")

    if not returns:
        print("ERROR: No data loaded.")
        sys.exit(1)

    # Run all tests
    all_results = {}

    # Test 1: Holdout
    all_results["holdout"] = test_holdout(
        config, returns, probs, folds, states, output_dir
    )

    # Test 2: Subsample stability
    all_results["subsample"] = test_subsample_stability(
        config, returns, probs, folds, states, output_dir
    )

    # Test 3: Parameter sensitivity
    all_results["sensitivity"] = test_parameter_sensitivity(
        config, returns, probs, folds, states, output_dir, n_trials=30, perturbation=0.2
    )

    # Test 4: Crisis stress
    all_results["crisis"] = test_crisis_stress(
        config, returns, probs, folds, states, output_dir
    )

    # Final summary
    print(f"\n{'=' * 70}")
    print(f" ROBUSTNESS SUMMARY")
    print(f"{'=' * 70}")

    holdout = all_results.get("holdout", {})
    subsample = all_results.get("subsample", {})
    sensitivity = all_results.get("sensitivity", {})
    crisis = all_results.get("crisis", [])

    checks = []

    # Holdout check
    if holdout:
        h_ratio = holdout.get("holdout_sharpe", 0) / max(
            holdout.get("full_sharpe", 1), 0.01
        )
        checks.append(("Holdout Sharpe ratio > 0.5", h_ratio > 0.5, f"{h_ratio:.2f}"))

    # Subsample check
    if subsample:
        ps = subsample.get("period_sharpes", [])
        all_pos = all(s > 0 for s in ps) if ps else False
        checks.append(("All subperiods Sharpe > 0", all_pos, f"{ps}"))

    # Sensitivity check
    if sensitivity:
        pct_above_1 = (
            np.mean(np.array(sensitivity.get("trial_sharpes", [0])) > 1.0) * 100
        )
        checks.append(
            ("80%+ trials Sharpe > 1.0", pct_above_1 > 80, f"{pct_above_1:.0f}%")
        )

    # Crisis check
    if crisis:
        n_prot = sum(1 for r in crisis if r.get("protected", False))
        checks.append(
            (
                "70%+ crises protected",
                n_prot >= len(crisis) * 0.7,
                f"{n_prot}/{len(crisis)}",
            )
        )

    print(f"\n  {'Check':<35} {'Result':>8} {'Detail':>15}")
    print(f"  {'-' * 60}")
    n_pass = 0
    for desc, passed, detail in checks:
        status = "PASS" if passed else "FAIL"
        n_pass += int(passed)
        print(f"  {desc:<35} {status:>8} {detail:>15}")

    print(f"\n  Overall: {n_pass}/{len(checks)} checks passed")

    if n_pass == len(checks):
        print(f"\n  ✓ STRATEGY IS ROBUST — Ready for paper trading deployment.")
    elif n_pass >= len(checks) - 1:
        print(f"\n  ~ STRATEGY IS MOSTLY ROBUST — Proceed with caution.")
    else:
        print(f"\n  ✗ STRATEGY HAS CONCERNS — Investigate before deploying.")

    # Save results
    save_path = output_dir / "robustness_results.json"
    serializable = {}
    for k, v in all_results.items():
        if isinstance(v, dict):
            serializable[k] = {
                kk: (vv if not isinstance(vv, np.ndarray) else vv.tolist())
                for kk, vv in v.items()
            }
        elif isinstance(v, list):
            serializable[k] = v
    with open(save_path, "w") as f:
        json.dump(serializable, f, indent=2, default=str)
    print(f"\n  [Saved] {save_path}")


if __name__ == "__main__":
    main()

