"""Walk-Forward Optimization Engine with embargo for HMM regime classifier."""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass

from regime.config import MasterConfig
from regime.core.classifier import HMMRegimeClassifier


@dataclass
class WalkForwardFold:
    """A single train/test fold in the walk-forward sequence."""

    fold_id: int
    train_start: pd.Timestamp
    train_end: pd.Timestamp
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    train_states: pd.Series
    test_states_predicted: pd.Series
    test_probs: pd.DataFrame
    regime_labels: Dict[int, str]
    log_likelihood: float
    train_favorable_regimes: List[int]


class WalkForwardEngine:
    """
    Walk-Forward Optimization (WFO) with embargo for the HMM regime classifier.

    Key properties:
        - Strict chronological ordering (no future leakage)
        - Embargo gap between train end and test start
        - Model is retrained on each new window
        - In-fold favorable regime selection (no look-ahead)
        - State alignment across folds via Hungarian algorithm
    """

    def __init__(self, config: MasterConfig):
        self.cfg = config
        self.wf_cfg = config.walk_forward
        self.folds: List[WalkForwardFold] = []
        self.aligned_labels: Dict[int, str] = {}

    def generate_folds(
        self, index: pd.DatetimeIndex
    ) -> List[Tuple[int, int, int, int]]:
        """Generate train/test index boundaries with embargo."""
        n = len(index)
        folds = []
        train_start = 0

        while True:
            train_end = train_start + self.wf_cfg.train_window
            test_start = train_end + self.wf_cfg.embargo_days
            test_end = test_start + self.wf_cfg.test_window

            if test_end > n:
                if test_start < n and (train_end <= n):
                    test_end = n
                    folds.append((train_start, train_end, test_start, test_end))
                break

            folds.append((train_start, train_end, test_start, test_end))
            train_start += self.wf_cfg.step_size

        return folds

    def run(
        self,
        features: pd.DataFrame,
        returns_series: pd.Series,
        feature_subset: Optional[List[str]] = None,
        ticker: Optional[str] = None,
        online_mode: bool = False,
    ) -> Tuple[pd.Series, pd.DataFrame, pd.Series, List[WalkForwardFold]]:
        """
        Execute full walk-forward optimization with HMM.

        Parameters
        ----------
        features : pd.DataFrame
            Complete feature matrix.
        returns_series : pd.Series
            Log returns for in-fold favorable regime selection.
        feature_subset : list of str, optional
            Feature columns for HMM. Default: HMM core features.
        ticker : str, optional
            Ticker symbol (for per-asset cost lookup).
        online_mode : bool, default False
            If True, use causal forward-only filtering for OOS predictions
            (simulates real-time deployment). If False, use Viterbi decoding
            on the full test window (standard backtest, mildly optimistic).

        Returns
        -------
        oos_states, oos_probs, oos_favorable, folds
        """
        index = features.index
        fold_specs = self.generate_folds(index)

        all_oos_states = []
        all_oos_probs = []
        all_oos_favorable = []
        self.folds = []

        ref_means = None
        ref_labels = None

        ann = self.cfg.trading_days(ticker)
        rf_daily = self.cfg.evaluation.risk_free_rate / ann

        mode_str = "ONLINE (causal)" if online_mode else "VITERBI (full-sequence)"
        print(f"Walk-Forward [{mode_str}]: {len(fold_specs)} folds")
        print(
            f"  Train: {self.wf_cfg.train_window}d | "
            f"Test: {self.wf_cfg.test_window}d | "
            f"Embargo: {self.wf_cfg.embargo_days}d | "
            f"Step: {self.wf_cfg.step_size}d"
        )
        print("-" * 70)

        for i, (tr_s, tr_e, te_s, te_e) in enumerate(fold_specs):
            train_data = features.iloc[tr_s:tr_e]
            test_data = features.iloc[te_s:te_e]

            if len(train_data) < self.wf_cfg.min_train_samples:
                print(f"  Fold {i}: SKIPPED (insufficient training data)")
                continue

            try:
                classifier = HMMRegimeClassifier(self.cfg)
                result = classifier.fit(train_data, feature_subset)

                # OOS prediction: online (causal) or Viterbi (full-sequence)
                if online_mode:
                    test_states, test_probs = classifier.predict_online(test_data)
                else:
                    test_states, test_probs = classifier.predict(test_data)

                train_states = result.states
                current_labels = result.regime_labels

                if len(test_states) == 0:
                    print(f"  Fold {i}: SKIPPED (no valid test predictions)")
                    continue

                ll = classifier.model.score(
                    classifier.scaler.transform(
                        train_data[classifier.feature_names]
                        .ffill(limit=3)
                        .dropna()
                        .values
                    )
                )

                # State alignment across folds
                if ref_means is not None and classifier.model is not None:
                    curr_means = classifier.model.means_
                    mapping = self._align_states(ref_means, curr_means)
                    test_states = test_states.map(mapping)
                    train_states = train_states.map(mapping)
                    new_probs = pd.DataFrame(index=test_probs.index)
                    for old_s, new_s in mapping.items():
                        src = f"prob_state_{old_s}"
                        dst = f"prob_state_{new_s}"
                        if src in test_probs.columns:
                            new_probs[dst] = test_probs[src].values
                    for s in range(self.cfg.hmm.n_states):
                        col = f"prob_state_{s}"
                        if col not in new_probs.columns:
                            new_probs[col] = 0.0
                    test_probs = new_probs[sorted(new_probs.columns)]
                    current_labels = {
                        mapping.get(k, k): v for k, v in current_labels.items()
                    }
                elif classifier.model is not None:
                    ref_means = classifier.model.means_
                    ref_labels = current_labels

                # In-fold favorable regime selection (training data only)
                train_favorable = self._select_favorable_from_train(
                    train_states, returns_series, rf_daily, ann
                )
                oos_is_favorable = test_states.isin(train_favorable)
                all_oos_favorable.append(oos_is_favorable)

                fold = WalkForwardFold(
                    fold_id=i,
                    train_start=train_data.index[0],
                    train_end=train_data.index[-1],
                    test_start=test_data.index[0],
                    test_end=test_data.index[-1],
                    train_states=train_states,
                    test_states_predicted=test_states,
                    test_probs=test_probs,
                    regime_labels=current_labels,
                    log_likelihood=ll,
                    train_favorable_regimes=train_favorable,
                )
                self.folds.append(fold)
                all_oos_states.append(test_states)
                all_oos_probs.append(test_probs)

                fav_str = [current_labels.get(s, str(s)) for s in train_favorable]
                print(
                    f"  Fold {i}: Train [{fold.train_start.date()} -> "
                    f"{fold.train_end.date()}] | "
                    f"Test [{fold.test_start.date()} -> "
                    f"{fold.test_end.date()}] | "
                    f"LL: {ll:.1f} | Fav: {fav_str}"
                )

            except Exception as e:
                print(f"  Fold {i}: FAILED - {e}")
                continue

        if not all_oos_states:
            raise RuntimeError("All walk-forward folds failed.")

        oos_states = pd.concat(all_oos_states)
        oos_states = oos_states[~oos_states.index.duplicated(keep="first")].sort_index()

        oos_probs = pd.concat(all_oos_probs)
        oos_probs = oos_probs[~oos_probs.index.duplicated(keep="first")].sort_index()

        oos_favorable = pd.concat(all_oos_favorable)
        oos_favorable = oos_favorable[
            ~oos_favorable.index.duplicated(keep="first")
        ].sort_index()

        self.aligned_labels = (
            ref_labels
            if ref_labels
            else (self.folds[-1].regime_labels if self.folds else {})
        )

        print("-" * 70)
        print(
            f"Total OOS predictions: {len(oos_states)} days across "
            f"{len(self.folds)} folds"
        )
        pct = oos_favorable.mean() * 100 if len(oos_favorable) > 0 else 0
        print(f"In-fold favorable mask: {pct:.1f}% of OOS days favorable")

        return oos_states, oos_probs, oos_favorable, self.folds

    @staticmethod
    def _select_favorable_from_train(
        train_states: pd.Series, returns_series: pd.Series, rf_daily: float, ann: int
    ) -> List[int]:
        """Select favorable regimes using ONLY training period data."""
        aligned = pd.DataFrame(
            {"state": train_states, "returns": returns_series}
        ).dropna()

        if len(aligned) == 0:
            return list(train_states.unique())

        regime_sharpes = {}
        for s in aligned["state"].unique():
            r = aligned.loc[aligned["state"] == s, "returns"]
            if len(r) > 10:
                excess = r - rf_daily
                std = excess.std()
                sharpe = (excess.mean() / std * np.sqrt(ann)) if std > 1e-12 else 0.0
                regime_sharpes[s] = sharpe
            else:
                regime_sharpes[s] = -999

        median_sh = np.median(list(regime_sharpes.values()))
        threshold = max(0.0, median_sh)
        favorable = [s for s, sh in regime_sharpes.items() if sh > threshold]

        if not favorable:
            best = max(regime_sharpes, key=regime_sharpes.get)
            favorable = [best]

        return favorable

    @staticmethod
    def _align_states(ref_means: np.ndarray, curr_means: np.ndarray) -> Dict[int, int]:
        """Align HMM states across folds using Hungarian algorithm."""
        from scipy.optimize import linear_sum_assignment

        n_ref = ref_means.shape[0]
        n_curr = curr_means.shape[0]
        n = max(n_ref, n_curr)

        cost = np.full((n, n), 1e12)
        for i in range(n_curr):
            for j in range(n_ref):
                cost[i, j] = np.linalg.norm(curr_means[i] - ref_means[j])

        row_ind, col_ind = linear_sum_assignment(cost)
        return {
            int(row_ind[k]): int(col_ind[k])
            for k in range(len(row_ind))
            if row_ind[k] < n_curr
        }

