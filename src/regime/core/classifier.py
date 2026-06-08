"""HMM-based Regime Classifier with probabilistic output."""

import warnings
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass

from hmmlearn.hmm import GaussianHMM
from sklearn.preprocessing import StandardScaler

from regime.config import MasterConfig

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)


@dataclass
class RegimeResult:
    """Container for regime classification outputs."""

    states: pd.Series  # Integer state labels
    state_probabilities: pd.DataFrame  # Probability of each state per timestep
    regime_labels: Dict[int, str]  # Mapping: state_id → human-readable name
    model: GaussianHMM  # Trained HMM instance
    scaler: StandardScaler  # Fitted scaler for feature normalization
    feature_names: List[str]  # Feature columns used
    regime_stats: pd.DataFrame  # Summary statistics per regime

class HMMRegimeClassifier:
    """
    Gaussian HMM-based market regime classifier.

    Discovers latent market states from observable features (returns,
    volatility, trend indicators). States are automatically labeled
    post-hoc based on their statistical properties.

    Outputs probabilistic regime assignments, enabling:
        - Hard classification (argmax)
        - Soft position sizing (proportional to confidence)
        - No-trade zones (when max probability < threshold)
    """

    def __init__(self, config: MasterConfig):
        self.cfg = config
        self.hmm_cfg = config.hmm
        self.model: Optional[GaussianHMM] = None
        self.scaler: Optional[StandardScaler] = None
        self.feature_names: List[str] = []
        self.regime_labels: Dict[int, str] = {}

    # Features used for HMM input (subset of full feature matrix)
    CORE_HMM_FEATURES = [
        "hurst",
        "adx",
        "realized_vol_21d",
        "bb_width",
        "rsi",
        "return_autocorr_21d",
        "cum_return_21d",
        "macd_hist",
        "zscore",
        "vol_of_vol",
    ]

    def fit(
        self, features: pd.DataFrame, feature_subset: Optional[List[str]] = None
    ) -> RegimeResult:
        """
        Fit the HMM on the provided feature matrix.

        Parameters
        ----------
        features : pd.DataFrame
            Full feature matrix from FeatureEngineer.
        feature_subset : list of str, optional
            Which columns to use. Defaults to CORE_HMM_FEATURES.

        Returns
        -------
        RegimeResult
            Complete classification output with labels and statistics.
        """
        self.feature_names = feature_subset or self.CORE_HMM_FEATURES
        available = [f for f in self.feature_names if f in features.columns]

        # Phase 1: Drop features that are >50% NaN (broken or excessive warmup)
        nan_rates = features[available].isna().mean()
        usable = [f for f in available if nan_rates[f] < 0.50]
        dropped = set(available) - set(usable)
        if dropped:
            print(f"  [HMM] Dropped high-NaN features: {dropped}")
        if not usable:
            raise ValueError("No usable features remain after NaN filtering.")
        self.feature_names = usable

        X_raw = features[self.feature_names].copy()

        # Phase 2: Forward-fill short NaN gaps (≤3 days), then drop remaining
        X_raw = X_raw.ffill(limit=3)
        valid_mask = X_raw.notna().all(axis=1)
        X_clean = X_raw.loc[valid_mask]

        if len(X_clean) < self.cfg.walk_forward.min_train_samples:
            raise ValueError(
                f"Insufficient data after NaN removal: {len(X_clean)} rows "
                f"(need {self.cfg.walk_forward.min_train_samples})"
            )

        # Standardize features (critical for HMM convergence)
        self.scaler = StandardScaler()
        X_scaled = self.scaler.fit_transform(X_clean.values)

        # Fit HMM with multiple random restarts to avoid local optima
        best_model = None
        best_score = -np.inf

        for restart in range(self.hmm_cfg.n_restarts):
            try:
                model = GaussianHMM(
                    n_components=self.hmm_cfg.n_states,
                    covariance_type=self.hmm_cfg.covariance_type,
                    n_iter=self.hmm_cfg.n_iter,
                    tol=self.hmm_cfg.tol,
                    random_state=self.hmm_cfg.random_state + restart,
                    verbose=False,
                )
                model.fit(X_scaled)
                score = model.score(X_scaled)
                if score > best_score:
                    best_score = score
                    best_model = model
            except Exception:
                continue

        if best_model is None:
            raise RuntimeError("HMM failed to converge on any restart.")

        self.model = best_model

        # Decode: get most likely state sequence and posterior probabilities
        states = self.model.predict(X_scaled)
        state_probs = self.model.predict_proba(X_scaled)

        # Build output series aligned to original index
        states_series = pd.Series(states, index=X_clean.index, name="regime_state")
        probs_df = pd.DataFrame(
            state_probs,
            index=X_clean.index,
            columns=[f"prob_state_{i}" for i in range(self.hmm_cfg.n_states)],
        )

        # Auto-label states based on statistical properties
        self.regime_labels = self._auto_label_states(features, states_series)

        # Compute per-regime summary statistics
        regime_stats = self._compute_regime_stats(features, states_series)

        return RegimeResult(
            states=states_series,
            state_probabilities=probs_df,
            regime_labels=self.regime_labels,
            model=self.model,
            scaler=self.scaler,
            feature_names=self.feature_names,
            regime_stats=regime_stats,
        )

    def predict(self, features: pd.DataFrame) -> Tuple[pd.Series, pd.DataFrame]:
        """
        Predict regime states on new (unseen) data using a fitted model.

        Returns
        -------
        states : pd.Series
            Predicted state integers.
        probs : pd.DataFrame
            Posterior probabilities per state.
        """
        if self.model is None or self.scaler is None:
            raise RuntimeError("Model not fitted. Call fit() first.")

        X_raw = features[self.feature_names].copy()
        X_raw = X_raw.ffill(limit=3)
        valid_mask = X_raw.notna().all(axis=1)
        X_clean = X_raw.loc[valid_mask]

        if len(X_clean) == 0:
            return pd.Series(dtype=int), pd.DataFrame()

        X_scaled = self.scaler.transform(X_clean.values)

        states = self.model.predict(X_scaled)
        state_probs = self.model.predict_proba(X_scaled)

        states_series = pd.Series(states, index=X_clean.index, name="regime_state")
        probs_df = pd.DataFrame(
            state_probs,
            index=X_clean.index,
            columns=[f"prob_state_{i}" for i in range(self.hmm_cfg.n_states)],
        )

        return states_series, probs_df

    def predict_online(self, features: pd.DataFrame) -> Tuple[pd.Series, pd.DataFrame]:
        """
        Predict regime states using ONLINE (causal) filtering only.

        Unlike predict() which uses the Viterbi algorithm on the full
        sequence (allowing day T's state to be influenced by days T+1...T+N),
        this method processes observations ONE AT A TIME using only the
        HMM forward algorithm. Each day's state is determined using only
        data available up to and including that day.

        This simulates true real-time deployment where you cannot see
        the future within the test window.

        Algorithm:
            For each day t:
                1. Start from prior belief (previous day's posterior
                   passed through the transition matrix)
                2. Observe today's feature vector
                3. Compute emission probability under each state
                4. Multiply prior × emission → unnormalized posterior
                5. Normalize → today's filtered state probabilities
                6. argmax → today's state assignment

        Returns
        -------
        states : pd.Series
            Predicted state integers (online/causal).
        probs : pd.DataFrame
            Filtered (NOT smoothed) probabilities per state.
        """
        if self.model is None or self.scaler is None:
            raise RuntimeError("Model not fitted. Call fit() first.")

        X_raw = features[self.feature_names].copy()
        X_raw = X_raw.ffill(limit=3)
        valid_mask = X_raw.notna().all(axis=1)
        X_clean = X_raw.loc[valid_mask]

        if len(X_clean) == 0:
            return pd.Series(dtype=int), pd.DataFrame()

        X_scaled = self.scaler.transform(X_clean.values)

        n_states = self.model.n_components
        n_obs = X_scaled.shape[0]

        # Extract HMM parameters
        log_startprob = np.log(self.model.startprob_ + 1e-300)
        log_transmat = np.log(self.model.transmat_ + 1e-300)

        # Pre-compute log emission probabilities for all observations
        # GaussianHMM stores means_ (n_states, n_features) and
        # covars_ (shape depends on covariance_type)
        log_emis = self._compute_log_emission_probs(X_scaled)

        # Forward filtering (NO backward pass = no future information)
        filtered_probs = np.zeros((n_obs, n_states))
        filtered_states = np.zeros(n_obs, dtype=int)

        # Day 0: use start probabilities
        log_alpha = log_startprob + log_emis[0]
        log_alpha -= np.logaddexp.reduce(log_alpha)  # normalize in log space
        filtered_probs[0] = np.exp(log_alpha)
        filtered_states[0] = np.argmax(log_alpha)

        # Days 1..N: forward step only
        for t in range(1, n_obs):
            # Prediction step: propagate through transition matrix
            # log_alpha_pred[j] = logsumexp_i(log_alpha[i] + log_transmat[i,j])
            log_alpha_pred = np.zeros(n_states)
            for j in range(n_states):
                log_alpha_pred[j] = np.logaddexp.reduce(log_alpha + log_transmat[:, j])

            # Update step: incorporate today's observation
            log_alpha = log_alpha_pred + log_emis[t]

            # Normalize
            log_norm = np.logaddexp.reduce(log_alpha)
            log_alpha -= log_norm

            filtered_probs[t] = np.exp(log_alpha)
            filtered_states[t] = np.argmax(log_alpha)

        states_series = pd.Series(
            filtered_states, index=X_clean.index, name="regime_state"
        )
        probs_df = pd.DataFrame(
            filtered_probs,
            index=X_clean.index,
            columns=[f"prob_state_{i}" for i in range(n_states)],
        )

        return states_series, probs_df

    def _compute_log_emission_probs(self, X_scaled: np.ndarray) -> np.ndarray:
        """
        Compute log P(observation | state) for all observations and states.

        Handles all covariance types supported by hmmlearn GaussianHMM.

        Returns
        -------
        log_probs : np.ndarray, shape (n_obs, n_states)
        """
        from scipy.stats import multivariate_normal

        n_obs = X_scaled.shape[0]
        n_states = self.model.n_components
        n_features = X_scaled.shape[1]
        log_probs = np.zeros((n_obs, n_states))

        for s in range(n_states):
            mean = self.model.means_[s]

            cov_type = self.model.covariance_type
            if cov_type == "full":
                cov = self.model.covars_[s]
            elif cov_type == "diag":
                cov = np.diag(self.model.covars_[s])
            elif cov_type == "spherical":
                cov = np.eye(n_features) * self.model.covars_[s]
            elif cov_type == "tied":
                cov = self.model.covars_
            else:
                raise ValueError(f"Unknown covariance type: {cov_type}")

            try:
                rv = multivariate_normal(mean=mean, cov=cov, allow_singular=True)
                log_probs[:, s] = rv.logpdf(X_scaled)
            except Exception:
                # Fallback: diagonal approximation
                var = np.diag(cov) + 1e-12
                diff = X_scaled - mean
                log_probs[:, s] = -0.5 * (
                    np.sum(diff**2 / var, axis=1)
                    + np.sum(np.log(var))
                    + n_features * np.log(2 * np.pi)
                )

        return log_probs

    def _auto_label_states(
        self, features: pd.DataFrame, states: pd.Series
    ) -> Dict[int, str]:
        """
        Automatically assign human-readable names to HMM states based
        on the statistical properties of the data within each state.

        Labeling logic:
            - Highest mean realized_vol → "High Volatility / Crisis"
            - Remaining: highest mean cum_return → "Bull Trend"
            - Remaining: lowest mean cum_return → "Bear Trend" or "Mean-Reverting"
            (Adjusted for number of states)
        """
        labels = {}
        aligned = features.loc[states.index].copy()
        aligned["state"] = states

        # Compute mean statistics per state
        state_stats = {}
        for s in sorted(states.unique()):
            mask = aligned["state"] == s
            state_stats[s] = {
                "mean_vol": aligned.loc[mask, "realized_vol_21d"].mean()
                if "realized_vol_21d" in aligned.columns
                else 0,
                "mean_return": aligned.loc[mask, "cum_return_21d"].mean()
                if "cum_return_21d" in aligned.columns
                else 0,
                "mean_hurst": aligned.loc[mask, "hurst"].mean()
                if "hurst" in aligned.columns
                else 0.5,
                "mean_adx": aligned.loc[mask, "adx"].mean()
                if "adx" in aligned.columns
                else 0,
                "count": mask.sum(),
            }

        n_states = len(state_stats)
        states_list = list(state_stats.keys())

        if n_states == 2:
            # Simple: trending vs ranging
            sorted_by_vol = sorted(
                states_list, key=lambda s: state_stats[s]["mean_vol"]
            )
            labels[sorted_by_vol[0]] = "Low Vol / Ranging"
            labels[sorted_by_vol[1]] = "High Vol / Trending"
        elif n_states == 3:
            # High vol / crisis state
            high_vol_state = max(states_list, key=lambda s: state_stats[s]["mean_vol"])
            labels[high_vol_state] = "High Volatility / Crisis"
            remaining = [s for s in states_list if s != high_vol_state]

            # Of remaining: bull trend vs consolidation
            bull = max(remaining, key=lambda s: state_stats[s]["mean_return"])
            bear = min(remaining, key=lambda s: state_stats[s]["mean_return"])
            labels[bull] = "Bull Trend"
            labels[bear] = "Ranging / Mean-Reverting"
        elif n_states == 4:
            high_vol_state = max(states_list, key=lambda s: state_stats[s]["mean_vol"])
            labels[high_vol_state] = "High Volatility / Crisis"
            remaining = [s for s in states_list if s != high_vol_state]

            sorted_by_return = sorted(
                remaining, key=lambda s: state_stats[s]["mean_return"]
            )
            labels[sorted_by_return[2]] = "Bull Trend"
            labels[sorted_by_return[0]] = "Bear Trend"
            labels[sorted_by_return[1]] = "Ranging / Mean-Reverting"
        else:
            for s in states_list:
                labels[s] = f"State {s}"

        return labels

    def _compute_regime_stats(
        self, features: pd.DataFrame, states: pd.Series
    ) -> pd.DataFrame:
        """Compute summary statistics for each discovered regime."""
        aligned = features.loc[states.index].copy()
        aligned["state"] = states

        records = []
        for s in sorted(states.unique()):
            mask = aligned["state"] == s
            subset = aligned.loc[mask]
            record = {
                "state": s,
                "label": self.regime_labels.get(s, f"State {s}"),
                "count": mask.sum(),
                "pct_of_total": mask.sum() / len(states) * 100,
            }

            for col in [
                "hurst",
                "adx",
                "realized_vol_21d",
                "cum_return_21d",
                "rsi",
                "bb_width",
                "return_autocorr_21d",
            ]:
                if col in subset.columns:
                    record[f"mean_{col}"] = subset[col].mean()
                    record[f"std_{col}"] = subset[col].std()

            # Average regime duration
            runs = (states != states.shift()).cumsum()
            regime_runs = states.groupby(runs).agg(["first", "count"])
            regime_runs = regime_runs[regime_runs["first"] == s]
            record["avg_duration_days"] = regime_runs["count"].mean()
            record["median_duration_days"] = regime_runs["count"].median()

            records.append(record)

        return pd.DataFrame(records)

