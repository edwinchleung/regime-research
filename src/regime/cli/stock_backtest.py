"""
stock_backtest.py — Phase 1: Stock-Level Regime Filter Feasibility Test.

Tests whether the HMM regime filter produces positive alpha on individual
stocks. Uses the existing pipeline with a curated universe of 20 liquid
large-cap stocks spanning multiple sectors.

Architecture:
    Layer 1 — SPY regime gate: only invest when broad market is favorable
    Layer 2 — Per-stock HMM: rank stocks by regime probability
    Layer 3 — Momentum ranking: tilt toward recent winners
    Layer 4 — Portfolio: top N stocks, vol-targeted, sector-capped

This script creates configs and runs the FAST portfolio-only test.
The full pipeline (regime-pipeline) must be run first with the stocks config
to generate the WFO data.

Usage:
    # Via console script:
    regime-stock-backtest

    # Or programmatically:
    from regime.cli.stock_backtest import main
    main()
"""

import sys
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
from typing import List, Dict

from regime.config import (
    MasterConfig,
    DataConfig,
    AssetGroup,
    CostOverride,
    config_survivorship_adjusted,
)
from regime.portfolio import PortfolioConstructor, PortfolioConfig, print_portfolio_report
from regime.utils.data import MiniFold, load_asset_data


# =============================================================================
# STOCK UNIVERSES
# =============================================================================

# Phase 2: 38 diversified large-caps across 10 sectors (started before 2012)
PHASE1_STOCKS = [
    # Tech (8)
    "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "AVGO", "ORCL",
    # Healthcare (5)
    "UNH", "JNJ", "LLY", "ABBV", "MRK",
    # Finance (5)
    "JPM", "V", "MA", "BAC", "GS",
    # Consumer Discretionary (4)
    "HD", "MCD", "NKE", "SBUX",
    # Consumer Staples (3)
    "PG", "COST", "KO",
    # Industrials (4)
    "CAT", "HON", "UPS", "DE",
    # Energy (3)
    "XOM", "CVX", "COP",
    # Communication Services (2)
    "DIS", "NFLX",
    # Materials (2)
    "LIN", "SHW",
    # Aerospace & Defense (2)
    "LMT", "RTX",
]

# Sector mapping for concentration limits
SECTOR_MAP = {
    "AAPL": "Tech", "MSFT": "Tech", "GOOGL": "Tech", "AMZN": "Tech",
    "NVDA": "Tech", "META": "Tech", "AVGO": "Tech", "ORCL": "Tech",
    "UNH": "Healthcare", "JNJ": "Healthcare", "LLY": "Healthcare",
    "ABBV": "Healthcare", "MRK": "Healthcare",
    "JPM": "Finance", "V": "Finance", "MA": "Finance",
    "BAC": "Finance", "GS": "Finance",
    "HD": "Consumer Disc", "MCD": "Consumer Disc",
    "NKE": "Consumer Disc", "SBUX": "Consumer Disc",
    "PG": "Consumer Staples", "COST": "Consumer Staples", "KO": "Consumer Staples",
    "CAT": "Industrial", "HON": "Industrial",
    "UPS": "Industrial", "DE": "Industrial",
    "XOM": "Energy", "CVX": "Energy", "COP": "Energy",
    "DIS": "Comm Services", "NFLX": "Comm Services",
    "LIN": "Materials", "SHW": "Materials",
    "LMT": "Aerospace", "RTX": "Aerospace",
    # --- Known Underperformers (Survivorship Bias Test) ---
    "GE": "Industrial", "INTC": "Tech", "IBM": "Tech",
    "WBA": "Consumer Staples", "T": "Telecom", "VZ": "Telecom",
    "BA": "Aerospace", "PARA": "Comm Services",
    "F": "Auto", "GM": "Auto", "HAL": "Energy", "DVN": "Energy",
}


# =============================================================================
# CONFIG GENERATORS
# =============================================================================


def config_stock_selection(
    tickers: List[str] = None, start_date: str = "2012-01-01"
) -> MasterConfig:
    """
    Config for stock selection backtest.
    Includes SPY as the market regime gate + individual stocks.
    """
    if tickers is None:
        tickers = PHASE1_STOCKS

    # Always include SPY as the market regime gate
    all_tickers = ["SPY"] + [t for t in tickers if t != "SPY"]

    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name="Stock Selection",
                    tickers=all_tickers,
                    start_date=start_date,
                    end_date="2026-03-15",
                    benchmark="SPY",
                    cost_override=CostOverride(
                        transaction_cost_bps=5.0,
                        slippage_bps=5.0,  # Slightly higher for individual stocks
                    ),
                )
            ]
        )
    )


# =============================================================================
# DATA LOADING
# =============================================================================


def load_stock_data(tickers, output_dir, config):
    """Load saved WFO data for all stocks using shared load_asset_data."""
    port_returns = {}
    port_probs = {}
    port_folds = {}
    port_states = {}

    for ticker in tickers:
        result = load_asset_data(ticker, output_dir, config)
        if result is None:
            continue
        log_returns, probs, folds, states = result
        port_returns[ticker] = log_returns
        port_probs[ticker] = probs
        port_folds[ticker] = folds
        port_states[ticker] = states
        print(f"  {ticker}: loaded")

    return port_returns, port_probs, port_folds, port_states


# =============================================================================
# ANALYSIS
# =============================================================================


def analyze_alpha_scores(results):
    """Extract and rank alpha scores from portfolio results."""
    m = results["metrics"]
    alpha = m.get("alpha_scores", {})
    per_asset = m.get("per_asset", {})

    print(f"\n{'=' * 70}")
    print(f" STOCK-LEVEL REGIME ALPHA ANALYSIS")
    print(f"{'=' * 70}")

    # Sort by alpha score
    sorted_alpha = sorted(alpha.items(), key=lambda x: x[1], reverse=True)

    print(
        f"\n  {'Rank':<5} {'Ticker':<10} {'Alpha':>7} {'Sharpe':>8} "
        f"{'Ann Ret':>9} {'Avg Pos':>8} {'Sector':<12}"
    )
    print(f"  {'-' * 65}")

    above_threshold = 0
    for rank, (ticker, score) in enumerate(sorted_alpha, 1):
        pa = per_asset.get(ticker, {})
        sharpe = pa.get("sharpe", 0)
        ann_ret = pa.get("annual_return", 0)
        avg_pos = pa.get("avg_position", 0)
        sector = SECTOR_MAP.get(ticker, "ETF")
        marker = " <<<" if score >= 0.3 else ""

        if score >= 0.3:
            above_threshold += 1

        print(
            f"  {rank:<5} {ticker:<10} {score:>7.2f} {sharpe:>8.3f} "
            f"{ann_ret:>8.2%} {avg_pos:>8.2f} {sector:<12}{marker}"
        )

    print(
        f"\n  Assets above alpha threshold (0.3): {above_threshold}/{len(sorted_alpha)}"
    )
    print(
        f"  Assets with positive Sharpe: "
        f"{sum(1 for t, pa in per_asset.items() if pa.get('sharpe', 0) > 0)}/{len(per_asset)}"
    )

    # Sector concentration
    active_sectors = {}
    for ticker, score in sorted_alpha:
        if score >= 0.3:
            sector = SECTOR_MAP.get(ticker, "Other")
            active_sectors[sector] = active_sectors.get(sector, 0) + 1

    if active_sectors:
        print(f"\n  Sector distribution of active stocks:")
        for sector, count in sorted(
            active_sectors.items(), key=lambda x: x[1], reverse=True
        ):
            print(f"    {sector:<15} {count} stocks")

    return sorted_alpha


def compare_vs_etf_portfolio(stock_results, output_dir, config_etf):
    """Compare stock selection portfolio vs the existing ETF portfolio."""
    print(f"\n{'=' * 70}")
    print(f" COMPARISON: Stocks vs ETF Portfolio")
    print(f"{'=' * 70}")

    # Load ETF portfolio results
    etf_returns, etf_probs, etf_folds, etf_states = load_stock_data(
        config_etf.data.all_tickers, output_dir, config_etf
    )

    if not etf_returns:
        print(
            "  Cannot load ETF data for comparison. Run regime-pipeline with config_multi_asset() first."
        )
        return

    pcfg = PortfolioConfig(
        position_ema_alpha=1.0,
        enable_momentum=True,
        enable_multi_timeframe=False,
    )
    pc_etf = PortfolioConstructor(config_etf, pcfg)
    etf_results = pc_etf.construct(
        returns=etf_returns,
        state_probs=etf_probs,
        folds_per_asset=etf_folds,
        states=etf_states,
        features={},
    )

    # Extract key metrics
    sm = stock_results["metrics"]
    em = etf_results["metrics"]

    print(f"\n  {'Metric':<22} {'Stocks':>12} {'ETF Portfolio':>14}")
    print(f"  {'-' * 50}")
    for metric in [
        "portfolio_sharpe",
        "portfolio_annual_return",
        "portfolio_annual_vol",
        "portfolio_max_drawdown",
        "portfolio_calmar",
    ]:
        sv = sm.get(metric, 0)
        ev = em.get(metric, 0)
        label = metric.replace("portfolio_", "")
        if "return" in metric or "vol" in metric or "drawdown" in metric:
            print(f"  {label:<22} {sv:>11.2%} {ev:>13.2%}")
        else:
            print(f"  {label:<22} {sv:>12.3f} {ev:>14.3f}")


# =============================================================================
# MAIN
# =============================================================================


def main():
    import argparse

    parser = argparse.ArgumentParser(
        prog="regime-stock-backtest",
        description="Stock selection backtest — regime filter feasibility on individual stocks",
    )
    parser.parse_args()

    output_dir = Path("output")

    if not output_dir.exists():
        print("ERROR: No output directory. Run regime-pipeline with stock config first.")
        print("\nTo set up:")
        print("  1. Run: regime-pipeline   (with config_stock_selection)")
        print("  2. Then run: regime-stock-backtest")
        sys.exit(1)

    print("=" * 70)
    print(" PHASE 2: EXPANDED STOCK SELECTION TEST")
    print(" 38 Large-Cap Stocks + SPY Regime Gate (2012-2026)")
    print("=" * 70)

    # Config for stock universe
    config = config_survivorship_adjusted()
    tickers = config.data.all_tickers
    print(f"\nUniverse: {len(tickers)} assets")
    print(f"Tickers: {tickers}")

    # Load data
    print(f"\nLoading saved WFO data...")
    returns, probs, folds, states = load_stock_data(tickers, output_dir, config)

    loaded = list(returns.keys())
    missing = [t for t in tickers if t not in loaded]
    print(f"\nLoaded: {len(loaded)} | Missing: {len(missing)}")
    if missing:
        print(f"Missing tickers (run regime-pipeline with these): {missing}")

    if len(loaded) < 5:
        print(
            "\nERROR: Too few stocks loaded. Run regime-pipeline with config_stock_selection() first."
        )
        sys.exit(1)

    # Run portfolio with production config
    print(f"\nBuilding stock selection portfolio...")
    pcfg = PortfolioConfig(
        position_ema_alpha=1.0,
        enable_momentum=True,
        enable_multi_timeframe=False,
        alpha_threshold=0.3,
    )

    pc = PortfolioConstructor(config, pcfg)
    results = pc.construct(
        returns=returns,
        state_probs=probs,
        folds_per_asset=folds,
        states=states,
        features={},
    )

    # Standard report
    print_portfolio_report(results)

    # Deep alpha analysis
    sorted_alpha = analyze_alpha_scores(results)

    # Save results
    port_df = pd.DataFrame(
        {
            "portfolio": results["portfolio_returns"],
            "buy_and_hold": results["bnh_returns"],
        }
    )
    port_df["portfolio_cumulative"] = (1 + port_df["portfolio"]).cumprod()
    port_df["bnh_cumulative"] = (1 + port_df["buy_and_hold"]).cumprod()
    port_df.to_csv(output_dir / "stock_selection_backtest.csv")
    print(f"\n[Saved] stock_selection_backtest.csv")

    # Feasibility verdict
    print(f"\n{'=' * 70}")
    print(f" FEASIBILITY VERDICT")
    print(f"{'=' * 70}")

    n_alpha_positive = sum(1 for _, s in sorted_alpha if s >= 0.3)
    portfolio_sharpe = results["metrics"]["portfolio_sharpe"]
    portfolio_dd = results["metrics"]["portfolio_max_drawdown"]

    checks = [
        (
            "Stocks with alpha > 0.3",
            n_alpha_positive >= 10,
            f"{n_alpha_positive}/{len(sorted_alpha)}",
        ),
        ("Portfolio Sharpe > 1.0", portfolio_sharpe > 1.0, f"{portfolio_sharpe:.2f}"),
        ("Max Drawdown < -20%", portfolio_dd > -0.20, f"{portfolio_dd:.1%}"),
    ]

    for desc, passed, detail in checks:
        status = "PASS" if passed else "FAIL"
        print(f"  {desc:<35} {status:>6} ({detail})")

    n_pass = sum(1 for _, p, _ in checks if p)
    if n_pass == len(checks):
        print(f"\n  >>> PROCEED TO PHASE 2: Stock selection adds value.")
        print(
            f"      Next: expand universe, add sector constraints, test hybrid portfolio."
        )
    elif n_pass >= 2:
        print(
            f"\n  >>> MARGINAL: Some evidence of value. Investigate per-stock results."
        )
    else:
        print(
            f"\n  >>> STAY WITH ETFs: Stock-level regime filtering doesn't add enough value."
        )


if __name__ == "__main__":
    main()
