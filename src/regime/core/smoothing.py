"""Regime smoothing to remove spurious flips."""

import pandas as pd


def smooth_regimes(states: pd.Series, min_duration: int = 3) -> pd.Series:
    """
    Remove spurious regime flips shorter than min_duration days.

    Short-lived regimes are replaced by the preceding regime.
    This mimics the hysteresis a real trader would apply to avoid
    excessive strategy switching (and associated transaction costs).
    """
    smoothed = states.copy()
    runs = (smoothed != smoothed.shift()).cumsum()

    for run_id in runs.unique():
        mask = runs == run_id
        if mask.sum() < min_duration:
            # Find the previous regime value
            first_idx = mask.idxmax()
            loc = smoothed.index.get_loc(first_idx)
            if loc > 0:
                prev_val = smoothed.iloc[loc - 1]
                smoothed.loc[mask] = prev_val

    return smoothed
