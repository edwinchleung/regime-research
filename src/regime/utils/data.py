"""Shared data loading utilities — MiniFold, load_asset_data, fetch_ohlcv."""

import json
import numpy as np
import pandas as pd
import yfinance as yf
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from regime.config import MasterConfig, AssetGroup


@dataclass
class MiniFold:
    """Lightweight fold for portfolio module — only needs test dates + favorable regimes."""

    test_start: pd.Timestamp
    test_end: pd.Timestamp
    train_favorable_regimes: List[int]


def fetch_ohlcv(
    ticker: str,
    start: str,
    end: str,
    progress: bool = False,
    auto_adjust: bool = True,
    min_rows: int = 100,
) -> Optional[pd.DataFrame]:
    """Fetch OHLCV data from yfinance with standard cleanup."""
    try:
        df = yf.download(
            ticker, start=start, end=end, progress=progress, auto_adjust=auto_adjust
        )
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        if len(df) < min_rows:
            return None
        return df
    except Exception:
        return None


def fetch_group_data(group: AssetGroup) -> Dict[str, pd.DataFrame]:
    """Fetch OHLCV data for all tickers in an asset group."""
    data = {}
    for ticker in group.tickers:
        print(f"  [{group.name}] {ticker}...", end=" ")
        df = fetch_ohlcv(ticker, group.start_date, group.end_date)
        if df is None:
            print(f"WARN: insufficient data — skipping")
            continue
        print(f"OK ({len(df)} rows, {df.index[0].date()} -> {df.index[-1].date()})")
        data[ticker] = df
    return data


def fetch_all_data(config: MasterConfig) -> Dict[str, pd.DataFrame]:
    """Fetch data for all asset groups."""
    all_data = {}
    for group in config.data.asset_groups:
        group_data = fetch_group_data(group)
        all_data.update(group_data)
    return all_data


def load_asset_data(
    ticker: str, output_dir: Path, config: MasterConfig
) -> Optional[Tuple[pd.Series, pd.DataFrame, List[MiniFold], pd.Series]]:
    """
    Load saved OOS predictions and fold data.
    Returns (log_returns, state_probs, folds, states) or None.
    """
    safe_ticker = ticker.replace("=", "_").replace("^", "_")
    asset_dir = output_dir / safe_ticker

    csv_path = asset_dir / "oos_regime_predictions.csv"
    if not csv_path.exists():
        print(f"  {ticker}: No saved data at {csv_path}")
        return None

    df = pd.read_csv(csv_path, parse_dates=["date"])
    df = df.set_index("date")

    # Extract online probs
    online_prob_cols = [c for c in df.columns if c.startswith("online_prob_state_")]
    if not online_prob_cols:
        print(f"  {ticker}: No online prob columns found")
        return None

    probs = df[online_prob_cols].copy()
    probs.columns = [c.replace("online_", "") for c in probs.columns]

    # Extract states
    if "online_state" in df.columns:
        states = df["online_state"].astype(int)
    else:
        states = probs.idxmax(axis=1).str.replace("prob_state_", "").astype(int)

    # Load folds from JSON
    folds_path = asset_dir / "online_folds.json"
    if folds_path.exists():
        with open(folds_path) as f:
            fold_records = json.load(f)
        folds = [
            MiniFold(
                test_start=pd.Timestamp(r["test_start"]),
                test_end=pd.Timestamp(r["test_end"]),
                train_favorable_regimes=r["train_favorable_regimes"],
            )
            for r in fold_records
        ]
    else:
        # Fallback: reconstruct from favorable mask
        print(f"  {ticker}: No online_folds.json — reconstructing (less accurate)")
        favorable = (
            df["online_favorable"].astype(bool)
            if "online_favorable" in df.columns
            else pd.Series(True, index=df.index)
        )
        folds = _reconstruct_folds(states, favorable, probs)

    # Fetch price data
    group = config.data.get_group_for_ticker(ticker)
    print(f"  {ticker}: Fetching price data...", end=" ")
    price_df = fetch_ohlcv(ticker, group.start_date, group.end_date)
    if price_df is None:
        print("FAILED")
        return None
    log_returns = np.log(price_df["Close"] / price_df["Close"].shift(1))
    print(f"OK ({len(price_df)} rows)")

    return log_returns, probs, folds, states


def _reconstruct_folds(
    states: pd.Series, favorable: pd.Series, probs: pd.DataFrame
) -> List[MiniFold]:
    """Reconstruct approximate folds from saved data."""
    dates = states.index
    n = len(dates)
    folds = []
    step = 63
    window = 126
    i = 0
    while i < n:
        end_idx = min(i + window, n)
        fold_dates = dates[i:end_idx]
        if len(fold_dates) < 10:
            break
        fold_fav = favorable.iloc[i:end_idx]
        fold_states = states.iloc[i:end_idx]
        fav_states = fold_states[fold_fav].unique().tolist()
        if not fav_states:
            fav_states = [fold_states.mode().iloc[0]] if len(fold_states) > 0 else [0]
        folds.append(
            MiniFold(
                test_start=fold_dates[0],
                test_end=fold_dates[-1],
                train_favorable_regimes=[int(s) for s in fav_states],
            )
        )
        i += step
    return folds
