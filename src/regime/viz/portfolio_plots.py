"""
Portfolio Visualization Dashboard.

Generates a multi-panel figure with:
    1. Cumulative equity curves (Portfolio vs Binary Filter vs Buy&Hold)
    2. Underwater / drawdown chart
    3. Rolling Sharpe ratio (252-day window)
    4. Per-asset position sizes over time
    5. Per-asset contribution breakdown (stacked area)
    6. Alpha scores bar chart
    7. Monthly returns heatmap
    8. Return distribution with key statistics

Usage:
    from regime.viz.portfolio_plots import plot_portfolio_dashboard
    plot_portfolio_dashboard(port_results, save_path="output/portfolio_dashboard.png")
"""

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.gridspec as gridspec
from typing import Dict, Optional, Tuple
from pathlib import Path


def plot_portfolio_dashboard(
    results: Dict, save_path: Optional[str] = None, figsize: Optional[Tuple] = None
) -> plt.Figure:
    """
    Generate the full portfolio visualization dashboard.

    Parameters
    ----------
    results : dict
        Output from PortfolioConstructor.construct()
    save_path : str, optional
        Path to save the figure.

    Returns
    -------
    matplotlib Figure
    """
    metrics = results["metrics"]
    port_ret = results["portfolio_returns"]
    binary_ret = results["binary_returns"]
    bnh_ret = results["bnh_returns"]
    positions = results["positions"]
    contributions = results["asset_contributions"]
    per_asset = metrics.get("per_asset", {})
    alpha_scores = metrics.get("alpha_scores", {})

    # Filter to active assets only
    active_tickers = [t for t in positions.columns if positions[t].abs().mean() > 0.001]

    # Compute cumulative curves
    port_cum = (1 + port_ret).cumprod()
    binary_cum = (1 + binary_ret).cumprod()
    bnh_cum = (1 + bnh_ret).cumprod()

    # Drawdowns
    def _drawdown(cum):
        peak = cum.cummax()
        return (cum - peak) / peak

    port_dd = _drawdown(port_cum)
    binary_dd = _drawdown(binary_cum)
    bnh_dd = _drawdown(bnh_cum)

    # Rolling Sharpe (252-day)
    window = 252
    rf_daily = 0.04 / 252

    def _rolling_sharpe(ret, w=window):
        excess = ret - rf_daily
        roll_mean = excess.rolling(w, min_periods=w // 2).mean()
        roll_std = excess.rolling(w, min_periods=w // 2).std()
        return (roll_mean / roll_std.replace(0, np.nan)) * np.sqrt(252)

    port_rsharpe = _rolling_sharpe(port_ret)
    binary_rsharpe = _rolling_sharpe(binary_ret)
    bnh_rsharpe = _rolling_sharpe(bnh_ret)

    # Monthly returns
    monthly = port_ret.resample("ME").sum()
    monthly_pct = monthly * 100

    # -- Build figure --
    if figsize is None:
        figsize = (20, 28)
    fig = plt.figure(figsize=figsize, facecolor="white")
    fig.suptitle(
        f"Portfolio Dashboard  |  Sharpe: {metrics['portfolio_sharpe']:.2f}  |  "
        f"Return: {metrics['portfolio_annual_return']:.1%}  |  "
        f"MaxDD: {metrics['portfolio_max_drawdown']:.1%}  |  "
        f"Assets: {metrics['n_assets']}",
        fontsize=16,
        fontweight="bold",
        y=0.995,
    )

    gs = gridspec.GridSpec(
        5, 2, hspace=0.35, wspace=0.25, left=0.06, right=0.97, top=0.97, bottom=0.03
    )

    colors = {
        "portfolio": "#2563EB",  # Blue
        "binary": "#9333EA",  # Purple
        "bnh": "#6B7280",  # Gray
    }

    # -- Panel 1: Cumulative Equity Curves (top-left, wide) --
    ax1 = fig.add_subplot(gs[0, :])
    ax1.plot(
        port_cum.index,
        port_cum.values,
        color=colors["portfolio"],
        linewidth=2.0,
        label=f"Portfolio (Sharpe {metrics['portfolio_sharpe']:.2f})",
    )
    ax1.plot(
        binary_cum.index,
        binary_cum.values,
        color=colors["binary"],
        linewidth=1.2,
        alpha=0.8,
        label=f"Binary Filter (Sharpe {metrics['binary_sharpe']:.2f})",
    )
    ax1.plot(
        bnh_cum.index,
        bnh_cum.values,
        color=colors["bnh"],
        linewidth=1.2,
        alpha=0.7,
        linestyle="--",
        label=f"Buy & Hold (Sharpe {metrics['bnh_sharpe']:.2f})",
    )
    ax1.set_ylabel("Cumulative Return", fontsize=11)
    ax1.set_title("Equity Curves", fontsize=13, fontweight="bold")
    ax1.legend(loc="upper left", fontsize=10)
    ax1.grid(True, alpha=0.3)
    ax1.set_yscale("log")
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    # -- Panel 2: Drawdown (second row, wide) --
    ax2 = fig.add_subplot(gs[1, :])
    ax2.fill_between(
        port_dd.index,
        port_dd.values,
        0,
        color=colors["portfolio"],
        alpha=0.4,
        label="Portfolio",
    )
    ax2.fill_between(
        bnh_dd.index,
        bnh_dd.values,
        0,
        color=colors["bnh"],
        alpha=0.2,
        label="Buy & Hold",
    )
    ax2.plot(
        binary_dd.index,
        binary_dd.values,
        color=colors["binary"],
        linewidth=0.8,
        alpha=0.6,
        label="Binary Filter",
    )
    ax2.set_ylabel("Drawdown", fontsize=11)
    ax2.set_title("Underwater Chart", fontsize=13, fontweight="bold")
    ax2.legend(loc="lower left", fontsize=9)
    ax2.grid(True, alpha=0.3)
    ax2.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.0%}"))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    # -- Panel 3: Rolling Sharpe (third row, left) --
    ax3 = fig.add_subplot(gs[2, 0])
    ax3.plot(
        port_rsharpe.index,
        port_rsharpe.values,
        color=colors["portfolio"],
        linewidth=1.5,
        label="Portfolio",
    )
    ax3.plot(
        binary_rsharpe.index,
        binary_rsharpe.values,
        color=colors["binary"],
        linewidth=1.0,
        alpha=0.7,
        label="Binary Filter",
    )
    ax3.plot(
        bnh_rsharpe.index,
        bnh_rsharpe.values,
        color=colors["bnh"],
        linewidth=1.0,
        alpha=0.5,
        linestyle="--",
        label="Buy & Hold",
    )
    ax3.axhline(y=0, color="black", linewidth=0.5, alpha=0.5)
    ax3.axhline(y=1, color="green", linewidth=0.5, alpha=0.3, linestyle="--")
    ax3.axhline(y=2, color="green", linewidth=0.5, alpha=0.3, linestyle="--")
    ax3.set_ylabel("Rolling Sharpe", fontsize=11)
    ax3.set_title("Rolling 1Y Sharpe Ratio", fontsize=13, fontweight="bold")
    ax3.legend(loc="upper left", fontsize=8)
    ax3.grid(True, alpha=0.3)
    ax3.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    # -- Panel 4: Alpha Scores Bar Chart (third row, right) --
    ax4 = fig.add_subplot(gs[2, 1])
    if alpha_scores:
        sorted_alpha = sorted(alpha_scores.items(), key=lambda x: x[1], reverse=True)
        ticks_sorted = [t for t, _ in sorted_alpha]
        scores_sorted = [s for _, s in sorted_alpha]
        bar_colors = ["#2563EB" if s >= 0.3 else "#D1D5DB" for s in scores_sorted]
        bars = ax4.barh(
            range(len(ticks_sorted)), scores_sorted, color=bar_colors, height=0.7
        )
        ax4.set_yticks(range(len(ticks_sorted)))
        ax4.set_yticklabels(ticks_sorted, fontsize=9)
        ax4.set_xlabel("Alpha Score", fontsize=11)
        ax4.set_title("Regime Alpha Quality", fontsize=13, fontweight="bold")
        ax4.axvline(
            x=0.3,
            color="red",
            linewidth=1,
            linestyle="--",
            alpha=0.5,
            label="Threshold (0.3)",
        )
        ax4.legend(fontsize=8)
        ax4.invert_yaxis()
        ax4.grid(True, alpha=0.3, axis="x")

    # -- Panel 5: Total Exposure + Top Contributors (fourth row, wide) --
    ax5 = fig.add_subplot(gs[3, :])

    # Total portfolio exposure over time
    total_exp = positions[active_tickers].sum(axis=1)
    ax5.fill_between(
        total_exp.index,
        total_exp.values,
        0,
        color="#2563EB",
        alpha=0.15,
        label="Total Exposure",
    )
    ax5.plot(
        total_exp.index, total_exp.values, color="#2563EB", linewidth=1.5, alpha=0.8
    )

    # Show top 8 individual positions as thin lines
    top_contributors = sorted(
        active_tickers,
        key=lambda t: positions[t].mean() if t in positions.columns else 0,
        reverse=True,
    )[:8]
    pos_colors = plt.cm.Set2(np.linspace(0, 1, len(top_contributors)))
    for i, ticker in enumerate(top_contributors):
        if ticker in positions.columns:
            pos = positions[ticker]
            if pos.abs().mean() > 0.005:
                ax5.plot(
                    pos.index,
                    pos.values,
                    linewidth=0.8,
                    color=pos_colors[i],
                    alpha=0.7,
                    label=ticker,
                )

    ax5.set_ylabel("Position Size", fontsize=11)
    ax5.set_title(
        f"Portfolio Exposure ({len(active_tickers)} active assets, top 8 shown)",
        fontsize=13,
        fontweight="bold",
    )
    ax5.legend(loc="upper right", fontsize=7, ncol=3)
    ax5.grid(True, alpha=0.3)
    ax5.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    # -- Panel 6: Per-Asset Contribution (top 15) + Monthly Heatmap --
    ax6a = fig.add_subplot(gs[4, 0])

    # Horizontal bar chart instead of pie (handles many stocks better)
    contrib_data = {}
    for ticker in active_tickers:
        if ticker in per_asset:
            ar = per_asset[ticker]["annual_return"]
            if ar > 0:
                contrib_data[ticker] = ar

    if contrib_data:
        # Sort and take top 15
        sorted_contrib = sorted(contrib_data.items(), key=lambda x: x[1], reverse=True)[
            :15
        ]
        labels = [t for t, _ in sorted_contrib]
        sizes = [s for _, s in sorted_contrib]
        bar_colors = plt.cm.Set3(np.linspace(0, 0.9, len(labels)))

        y_pos = range(len(labels))
        ax6a.barh(y_pos, [s * 100 for s in sizes], color=bar_colors, height=0.7)
        ax6a.set_yticks(y_pos)
        ax6a.set_yticklabels(labels, fontsize=8)
        ax6a.set_xlabel("Annual Return Contribution (%)", fontsize=9)
        ax6a.invert_yaxis()
        ax6a.set_title("Top 15 Return Contributors", fontsize=13, fontweight="bold")
        ax6a.grid(True, alpha=0.3, axis="x")
    else:
        ax6a.text(0.5, 0.5, "No positive contributors", ha="center", va="center")
        ax6a.set_title("Return Contribution", fontsize=13, fontweight="bold")

    # -- Panel 7: Monthly Returns Heatmap --
    ax7 = fig.add_subplot(gs[4, 1])

    if len(monthly_pct) > 12:
        # Build year x month matrix
        monthly_df = pd.DataFrame(
            {
                "year": monthly_pct.index.year,
                "month": monthly_pct.index.month,
                "return": monthly_pct.values,
            }
        )
        pivot = monthly_df.pivot_table(
            index="year", columns="month", values="return", aggfunc="sum"
        )
        pivot.columns = [
            "Jan",
            "Feb",
            "Mar",
            "Apr",
            "May",
            "Jun",
            "Jul",
            "Aug",
            "Sep",
            "Oct",
            "Nov",
            "Dec",
        ][: len(pivot.columns)]

        # Heatmap
        im = ax7.imshow(pivot.values, cmap="RdYlGn", aspect="auto", vmin=-8, vmax=8)
        ax7.set_yticks(range(len(pivot.index)))
        ax7.set_yticklabels(pivot.index, fontsize=8)
        ax7.set_xticks(range(len(pivot.columns)))
        ax7.set_xticklabels(pivot.columns, fontsize=8, rotation=45)

        # Annotate cells
        for i in range(len(pivot.index)):
            for j in range(len(pivot.columns)):
                val = pivot.iloc[i, j]
                if not np.isnan(val):
                    color = "white" if abs(val) > 4 else "black"
                    ax7.text(
                        j,
                        i,
                        f"{val:.1f}",
                        ha="center",
                        va="center",
                        fontsize=6,
                        color=color,
                    )

        ax7.set_title("Monthly Returns (%)", fontsize=13, fontweight="bold")
        fig.colorbar(im, ax=ax7, shrink=0.6, label="%")
    else:
        ax7.text(0.5, 0.5, "Insufficient data for heatmap", ha="center", va="center")

    # Save
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="white")
        print(f"  [Saved] {save_path}")

    return fig


def plot_position_detail(
    results: Dict, save_path: Optional[str] = None, max_stocks: int = 12
) -> plt.Figure:
    """
    Detailed position analysis: prob positions -> vol-targeted -> final.
    Shows the transformation at each pipeline stage for top N stocks.
    """
    prob_pos = results["prob_positions"]
    vol_pos = results["vol_positions"]
    final_pos = results["positions"]

    active = [t for t in prob_pos.columns if prob_pos[t].mean() > 0.01]

    # Sort by contribution and take top N
    per_asset = results.get("metrics", {}).get("per_asset", {})
    if per_asset:
        active = sorted(
            active,
            key=lambda t: per_asset.get(t, {}).get("annual_return", 0),
            reverse=True,
        )
    active = active[:max_stocks]

    n = len(active)
    if n == 0:
        return None

    fig, axes = plt.subplots(n, 3, figsize=(18, 2.5 * n), sharex=True)
    if n == 1:
        axes = axes.reshape(1, -1)

    fig.suptitle(
        "Position Pipeline: Probability -> Vol Target -> Final",
        fontsize=14,
        fontweight="bold",
        y=1.01,
    )

    for i, ticker in enumerate(active):
        for j, (data, title) in enumerate(
            [
                (prob_pos, "Probability Position"),
                (vol_pos, "Vol-Targeted"),
                (final_pos, "Final (Alpha-Weighted)"),
            ]
        ):
            ax = axes[i, j]
            if ticker in data.columns:
                vals = data[ticker].dropna()
                ax.fill_between(vals.index, vals.values, 0, alpha=0.5)
                ax.plot(vals.index, vals.values, linewidth=0.5)
            ax.set_ylabel(ticker if j == 0 else "", fontsize=10)
            if i == 0:
                ax.set_title(title, fontsize=11, fontweight="bold")
            ax.grid(True, alpha=0.2)
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    plt.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"  [Saved] {save_path}")
    return fig


def plot_regime_timing(
    results: Dict,
    returns: Dict[str, pd.Series],
    save_path: Optional[str] = None,
    max_stocks: int = 12,
) -> plt.Figure:
    """
    Show how the portfolio positions overlay on actual price action.
    For each top active asset: price chart with position shading.
    """
    positions = results["positions"]
    active = [t for t in positions.columns if positions[t].abs().mean() > 0.005]

    # Sort by contribution and take top N
    per_asset = results.get("metrics", {}).get("per_asset", {})
    if per_asset:
        active = sorted(
            active,
            key=lambda t: per_asset.get(t, {}).get("annual_return", 0),
            reverse=True,
        )
    active = active[:max_stocks]

    n = len(active)
    if n == 0:
        return None

    fig, axes = plt.subplots(n, 1, figsize=(18, 3 * n), sharex=True)
    if n == 1:
        axes = [axes]

    fig.suptitle(
        "Regime Timing: Position Overlay on Cumulative Returns",
        fontsize=14,
        fontweight="bold",
        y=1.01,
    )

    for i, ticker in enumerate(active):
        ax = axes[i]
        if ticker in returns:
            cum = (1 + returns[ticker]).cumprod()
            common = cum.index.intersection(positions.index)
            cum_aligned = cum.reindex(common)
            pos_aligned = positions[ticker].reindex(common).fillna(0)

            ax.plot(
                cum_aligned.index,
                cum_aligned.values,
                color="black",
                linewidth=0.8,
                alpha=0.8,
            )

            # Shade by position intensity
            ax.fill_between(
                common,
                cum_aligned.values.flatten(),
                where=pos_aligned.values > 0.1,
                alpha=0.3,
                color="#2563EB",
                label="Invested",
            )
            ax.fill_between(
                common,
                cum_aligned.values.flatten(),
                where=pos_aligned.values <= 0.1,
                alpha=0.15,
                color="#EF4444",
                label="Cash",
            )

        ax.set_ylabel(ticker, fontsize=11, fontweight="bold")
        if i == 0:
            ax.legend(loc="upper left", fontsize=8)
        ax.grid(True, alpha=0.2)
        ax.set_yscale("log")
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    plt.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"  [Saved] {save_path}")
    return fig
