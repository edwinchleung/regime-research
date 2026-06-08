"""
portfolio_only.py — Fast portfolio testing using saved WFO results.

Skips the entire HMM pipeline. Loads the OOS predictions and probs
from previous runs and feeds them directly into the portfolio module.

Usage:
    # Via console script:
    regime-portfolio

    # Or programmatically:
    from regime.cli.portfolio_only import main
    from regime.config import config_survivorship_adjusted
    main(config_survivorship_adjusted())

Requires: previous full pipeline run with output/ directory populated.
"""

import sys
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

from regime.config import (
    MasterConfig,
    config_equities_only,
    config_multi_asset,
    config_expanded_stocks,
    config_survivorship_adjusted,
)
from regime.portfolio import PortfolioConstructor, PortfolioConfig, print_portfolio_report
from regime.utils.data import MiniFold, load_asset_data


def main(config: MasterConfig | None = None):
    """Entry point for portfolio-only backtest."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="regime-portfolio",
        description="Fast portfolio backtest using saved WFO results (no HMM refit)",
    )
    parser.add_argument(
        "--config",
        choices=["equities", "multi", "survivorship"],
        default="survivorship",
        help="Asset universe preset (default: survivorship)",
    )
    args = parser.parse_args()

    # ── Choose config ──
    if config is None:
        presets = {
            "equities": config_equities_only,
            "multi": config_multi_asset,
            "survivorship": config_survivorship_adjusted,
        }
        config = presets[args.config]()

    output_dir = Path("output")

    if not output_dir.exists():
        print(f"ERROR: No output directory at {output_dir}")
        print("Run the full pipeline first: regime-pipeline")
        sys.exit(1)

    print("=" * 70)
    print(" PORTFOLIO-ONLY TEST (Fast — no HMM refit)")
    print("=" * 70)

    # Collect all tickers
    all_tickers = config.data.all_tickers
    print(f"\nLoading data for {len(all_tickers)} assets...")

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

    if not port_returns:
        print("ERROR: No asset data loaded.")
        sys.exit(1)

    print(f"\nLoaded {len(port_returns)} assets: {list(port_returns.keys())}")

    # Run portfolio construction
    print("\nBuilding portfolio...")

    # ── Tune portfolio parameters here ───────────────────────────────
    # pcfg = PortfolioConfig(
    #     target_vol=0.10,  # Per-asset vol target (10% default)
    #     max_leverage=1.5,  # Max per-asset position after vol targeting
    #     alpha_threshold=0.3,  # Min alpha score to include asset
    #     alpha_weight_power=1.0,  # 1.0=linear, 2.0=squared (more concentration)
    #     exposure_budget=0.0,  # 0=auto, or set manually (e.g., 6.0 for aggressive)
    #     max_total_exposure=0.0,  # 0=auto, or set manually (e.g., 4.0)
    #     position_ema_alpha=1.0,  # 1.0=no smoothing (best), 0.3=moderate
    #     dd_threshold_1=0.10,  # Drawdown brake starts at 10%
    #     dd_threshold_2=0.20,  # Moderate at 20%
    #     dd_threshold_3=0.30,  # Aggressive at 30%
    #     # --- Alpha Enhancements (Tier 1) ---
    #     enable_multi_timeframe=True,  # Weekly regime confirmation
    #     enable_momentum=True,  # Cross-sectional momentum tilt
    # )
    # ─────────────────────────────────────────────────────────────────

    pcfg = PortfolioConfig(
        position_ema_alpha=1.0, enable_multi_timeframe=False, enable_momentum=True
    )

    pc = PortfolioConstructor(config, pcfg)
    port_results = pc.construct(
        returns=port_returns,
        state_probs=port_probs,
        folds_per_asset=port_folds,
        states=port_states,
        features={},  # Not needed for portfolio construction
    )

    print_portfolio_report(port_results)

    # Save
    port_df = pd.DataFrame(
        {
            "portfolio": port_results["portfolio_returns"],
            "binary_filter": port_results["binary_returns"],
            "buy_and_hold": port_results["bnh_returns"],
        }
    )
    port_df["portfolio_cumulative"] = (1 + port_df["portfolio"]).cumprod()
    port_df["binary_cumulative"] = (1 + port_df["binary_filter"]).cumprod()
    port_df["bnh_cumulative"] = (1 + port_df["buy_and_hold"]).cumprod()
    port_df.to_csv(output_dir / "portfolio_backtest.csv")
    print(f"\n[Saved] portfolio_backtest.csv")

    # ── Visualizations ──
    print("\nGenerating visualizations...")
    try:
        from regime.viz import portfolio_plots as viz_mod

        # Main dashboard
        fig1 = viz_mod.plot_portfolio_dashboard(
            port_results, save_path=str(output_dir / "portfolio_dashboard.png")
        )
        plt.close(fig1)

        # Position pipeline detail
        fig2 = viz_mod.plot_position_detail(
            port_results, save_path=str(output_dir / "position_pipeline.png")
        )
        if fig2:
            plt.close(fig2)

        # Regime timing overlay
        fig3 = viz_mod.plot_regime_timing(
            port_results,
            returns=port_returns,
            save_path=str(output_dir / "regime_timing.png"),
        )
        if fig3:
            plt.close(fig3)

    except ImportError:
        print("  Visualization module not available — skipping plots.")
    except Exception as e:
        print(f"  Visualization failed: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
