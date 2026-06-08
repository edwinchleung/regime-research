"""Publication-quality regime visualization overlays."""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import seaborn as sns
from typing import Any, Dict, Optional, Tuple


class RegimeVisualizer:
    """Publication-quality regime visualization overlays."""

    # Color palette for regime states
    REGIME_COLORS = {
        "Bull Trend": "#2ecc71",
        "Ranging / Mean-Reverting": "#f39c12",
        "High Volatility / Crisis": "#e74c3c",
        "Low Vol / Ranging": "#3498db",
        "High Vol / Trending": "#e67e22",
        "Bear Trend": "#9b59b6",
    }
    DEFAULT_COLOR = "#95a5a6"

    @classmethod
    def plot_regime_overlay(
        cls,
        price: pd.Series,
        states: pd.Series,
        regime_labels: Dict[int, str],
        title: str = "Market Regime Classification",
        figsize: Tuple[int, int] = (18, 8),
        save_path: Optional[str] = None,
    ) -> plt.Figure:
        """
        Plot price series with colored background shading for each regime.
        """
        fig, ax = plt.subplots(figsize=figsize)

        # Align price and states
        common_idx = price.index.intersection(states.index)
        p = price.loc[common_idx]
        s = states.loc[common_idx]

        ax.plot(p.index, p.values, color="black", linewidth=0.8, alpha=0.9)

        # Shade regimes
        for state_id in sorted(s.unique()):
            label = regime_labels.get(state_id, f"State {state_id}")
            color = cls.REGIME_COLORS.get(label, cls.DEFAULT_COLOR)
            mask = s == state_id
            ax.fill_between(
                p.index,
                p.min() * 0.95,
                p.max() * 1.05,
                where=mask,
                alpha=0.25,
                color=color,
                label=label,
            )

        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.set_xlabel("Date")
        ax.set_ylabel("Price")
        ax.legend(loc="upper left", framealpha=0.9)
        ax.grid(True, alpha=0.3)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
        ax.xaxis.set_major_locator(mdates.YearLocator())
        plt.xticks(rotation=45)
        plt.tight_layout()

        if save_path:
            fig.savefig(save_path, dpi=150, bbox_inches="tight")
        return fig

    @classmethod
    def plot_state_probabilities(
        cls,
        probs: pd.DataFrame,
        regime_labels: Dict[int, str],
        title: str = "Regime Posterior Probabilities",
        figsize: Tuple[int, int] = (18, 5),
        save_path: Optional[str] = None,
    ) -> plt.Figure:
        """Stacked area chart of regime probabilities over time."""
        fig, ax = plt.subplots(figsize=figsize)

        labels = []
        colors = []
        for i, col in enumerate(probs.columns):
            lbl = regime_labels.get(i, f"State {i}")
            labels.append(lbl)
            colors.append(cls.REGIME_COLORS.get(lbl, cls.DEFAULT_COLOR))

        ax.stackplot(
            probs.index,
            *[probs[col].values for col in probs.columns],
            labels=labels,
            colors=colors,
            alpha=0.7,
        )

        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.set_ylabel("Probability")
        ax.set_ylim(0, 1)
        ax.legend(loc="upper right", framealpha=0.9)
        ax.grid(True, alpha=0.3)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
        ax.xaxis.set_major_locator(mdates.YearLocator())
        plt.xticks(rotation=45)
        plt.tight_layout()

        if save_path:
            fig.savefig(save_path, dpi=150, bbox_inches="tight")
        return fig

    @classmethod
    def plot_cumulative_comparison(
        cls,
        filter_metrics: Dict[str, Any],
        title: str = "Regime-Filtered vs Buy-and-Hold",
        figsize: Tuple[int, int] = (18, 6),
        save_path: Optional[str] = None,
    ) -> plt.Figure:
        """Compare cumulative returns of filtered strategy vs benchmark."""
        fig, ax = plt.subplots(figsize=figsize)

        filtered = filter_metrics["_filtered_cumulative"]
        bnh = filter_metrics["_bnh_cumulative"]

        ax.plot(
            filtered.index,
            filtered.values,
            label="Regime-Filtered",
            color="#2ecc71",
            linewidth=1.5,
        )
        ax.plot(
            bnh.index,
            bnh.values,
            label="Buy & Hold",
            color="#3498db",
            linewidth=1.5,
            alpha=0.7,
        )

        ax.set_title(title, fontsize=14, fontweight="bold")
        ax.set_ylabel("Cumulative Return")
        ax.legend(loc="upper left")
        ax.grid(True, alpha=0.3)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
        ax.xaxis.set_major_locator(mdates.YearLocator())
        plt.xticks(rotation=45)
        plt.tight_layout()

        if save_path:
            fig.savefig(save_path, dpi=150, bbox_inches="tight")
        return fig

    @classmethod
    def plot_regime_stats_heatmap(
        cls,
        regime_stats: pd.DataFrame,
        figsize: Tuple[int, int] = (12, 6),
        save_path: Optional[str] = None,
    ) -> plt.Figure:
        """Heatmap of key statistics across regimes."""
        display_cols = [
            c for c in regime_stats.columns if c.startswith("mean_") and "std" not in c
        ]
        if not display_cols:
            return plt.figure()

        plot_data = regime_stats.set_index("label")[display_cols]
        plot_data.columns = [c.replace("mean_", "") for c in plot_data.columns]

        # Normalize for heatmap display
        normalized = (plot_data - plot_data.mean()) / (plot_data.std() + 1e-12)

        fig, ax = plt.subplots(figsize=figsize)
        sns.heatmap(
            normalized,
            annot=plot_data.round(4).values,
            fmt="",
            cmap="RdYlGn",
            center=0,
            ax=ax,
            linewidths=0.5,
            cbar_kws={"label": "Normalized Value"},
        )
        ax.set_title("Regime Feature Profile", fontsize=14, fontweight="bold")
        plt.tight_layout()

        if save_path:
            fig.savefig(save_path, dpi=150, bbox_inches="tight")
        return fig
