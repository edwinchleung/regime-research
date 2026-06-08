"""Model loading + daily signal computation."""

import json
import pickle
import numpy as np
import pandas as pd
import yfinance as yf
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from regime.config import MasterConfig
from regime.core.features import FeatureEngineer
from regime.core.classifier import HMMRegimeClassifier
from regime.portfolio.config import PortfolioConfig
from regime.trading.state import TradingState


def load_trained_models(output_dir: Path, tickers: List[str], config: Optional[MasterConfig] = None) -> Dict[str, Dict]:
    """Load pre-trained HMM models and fold data from the pipeline output."""
    models = {}

    for ticker in tickers:
        safe = ticker.replace("=", "_").replace("^", "_")
        asset_dir = output_dir / safe
        model_path = asset_dir / "hmm_model.pkl"
        folds_path = asset_dir / "online_folds.json"

        if not folds_path.exists():
            print(f"  {ticker}: No fold data found, skipping")
            continue

        with open(folds_path) as f:
            fold_records = json.load(f)

        if fold_records:
            last_fold = fold_records[-1]
            fav_regimes = last_fold["train_favorable_regimes"]
        else:
            fav_regimes = [0]

        if model_path.exists():
            with open(model_path, "rb") as f:
                model_data = pickle.load(f)

            if "hmm_model" in model_data and model_data["hmm_model"] is not None:
                if config is not None:
                    # Create a proper HMMRegimeClassifier instance
                    classifier = HMMRegimeClassifier(config)
                    classifier.model = model_data["hmm_model"]
                    classifier.scaler = model_data["scaler"]
                    classifier.feature_names = model_data["feature_names"]

                    models[ticker] = {
                        "classifier": classifier,
                        "favorable_regimes": fav_regimes,
                    }
                    print(f"  {ticker}: Model loaded (favorable: {fav_regimes})")
                else:
                    # Fallback: create minimal wrapper for backwards compatibility
                    classifier_shell = type(
                        "SavedClassifier",
                        (),
                        {
                            "model": model_data["hmm_model"],
                            "scaler": model_data["scaler"],
                            "feature_names": model_data["feature_names"],
                            "predict_online": lambda self, features: self.model.predict(features.values),
                        },
                    )()
                    models[ticker] = {
                        "classifier": classifier_shell,
                        "favorable_regimes": fav_regimes,
                    }
                    print(f"  {ticker}: Model loaded [fallback] (favorable: {fav_regimes})")
            elif "classifier" in model_data and model_data["classifier"] is not None:
                models[ticker] = {
                    "classifier": model_data["classifier"],
                    "favorable_regimes": fav_regimes,
                }
                print(f"  {ticker}: Model loaded [legacy] (favorable: {fav_regimes})")
            else:
                models[ticker] = {
                    "classifier": None,
                    "favorable_regimes": fav_regimes,
                    "needs_training": True,
                }
                print(f"  {ticker}: Saved model empty — will train from history")
        else:
            models[ticker] = {
                "classifier": None,
                "favorable_regimes": fav_regimes,
                "needs_training": True,
            }
            print(f"  {ticker}: No saved model — will train from history")

    return models


def train_model_from_history(
    ticker: str, config: MasterConfig, lookback_years: int = 4
) -> Optional[HMMRegimeClassifier]:
    """Train a fresh HMM on recent history for a single asset."""
    end = datetime.now().strftime("%Y-%m-%d")
    start = (datetime.now() - timedelta(days=lookback_years * 365)).strftime("%Y-%m-%d")

    try:
        df = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
    except Exception as e:
        print(f"  {ticker}: Data fetch failed: {e}")
        return None

    if len(df) < 252:
        print(f"  {ticker}: Insufficient data ({len(df)} rows)")
        return None

    fe = FeatureEngineer(config.features)
    features = fe.compute_all_features(df)

    classifier = HMMRegimeClassifier(config)
    feature_cols = [c for c in features.columns if c != "log_returns"]
    train_data = features[feature_cols].dropna()

    if len(train_data) < 200:
        print(f"  {ticker}: Insufficient clean features ({len(train_data)} rows)")
        return None

    classifier.fit(train_data)
    return classifier


def compute_daily_signals(
    config: MasterConfig,
    models: Dict[str, Dict],
    pcfg: PortfolioConfig,
    state: TradingState,
) -> Dict[str, Dict]:
    """Main signal generation: fetch data → features → HMM → positions."""
    signals = {}
    all_returns = {}
    all_probs = {}

    tickers = list(models.keys())
    end = datetime.now().strftime("%Y-%m-%d")
    start = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d")

    print(f"\n  Fetching data for {len(tickers)} assets...")

    for ticker in tickers:
        model_info = models[ticker]

        try:
            df = yf.download(
                ticker, start=start, end=end, progress=False, auto_adjust=True
            )
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
        except Exception as e:
            print(f"  {ticker}: Data fetch failed: {e}")
            signals[ticker] = {"position": 0.0, "reason": f"data_error: {e}"}
            continue

        if len(df) < 100:
            signals[ticker] = {"position": 0.0, "reason": "insufficient_data"}
            continue

        fe = FeatureEngineer(config.features)
        features = fe.compute_all_features(df)

        log_returns = np.log(df["Close"] / df["Close"].shift(1))
        all_returns[ticker] = log_returns

        classifier = model_info.get("classifier")
        if classifier is None or model_info.get("needs_training"):
            print(f"  {ticker}: Training model from history...")
            classifier = train_model_from_history(ticker, config)
            if classifier is None:
                signals[ticker] = {"position": 0.0, "reason": "training_failed"}
                continue
            models[ticker]["classifier"] = classifier
            models[ticker]["needs_training"] = False

        try:
            states, probs = classifier.predict_online(features)
        except Exception as e:
            print(f"  {ticker}: Prediction failed: {e}")
            signals[ticker] = {"position": 0.0, "reason": f"predict_error: {e}"}
            continue

        if len(probs) == 0:
            signals[ticker] = {"position": 0.0, "reason": "no_predictions"}
            continue

        latest_probs = probs.iloc[-1]
        latest_state = int(states.iloc[-1])
        fav_regimes = model_info["favorable_regimes"]

        fav_prob = sum(
            latest_probs[f"prob_state_{int(s)}"]
            for s in fav_regimes
            if f"prob_state_{int(s)}" in latest_probs.index
        )
        fav_prob = min(fav_prob, 1.0)

        if fav_prob < pcfg.prob_floor:
            fav_prob = 0.0

        recent_vol = log_returns.iloc[-21:].std() * np.sqrt(252)
        recent_vol = max(recent_vol, pcfg.vol_floor)
        vol_scalar = pcfg.target_vol / recent_vol
        vol_position = min(fav_prob * vol_scalar, pcfg.max_leverage)

        all_probs[ticker] = fav_prob

        signals[ticker] = {
            "position": vol_position,
            "raw_prob": float(fav_prob),
            "vol_scalar": float(vol_scalar),
            "latest_state": latest_state,
            "state_is_favorable": latest_state in [int(s) for s in fav_regimes],
            "realized_vol": float(recent_vol),
            "reason": "signal_generated",
        }

    # Apply momentum overlay if enabled
    if pcfg.enable_momentum and len(signals) >= 3:
        active_tickers = [
            t
            for t, s in signals.items()
            if s.get("position", 0) > 0.01 and t in all_returns
        ]

        if len(active_tickers) >= 3:
            trailing = {}
            for t in active_tickers:
                ret = all_returns[t]
                if len(ret) >= 21:
                    trailing[t] = float(ret.iloc[-21:].sum())

            if len(trailing) >= 3:
                sorted_tickers = sorted(trailing.keys(), key=lambda t: trailing[t])
                n = len(sorted_tickers)

                for rank, t in enumerate(sorted_tickers):
                    if n > 1:
                        norm_rank = 2 * rank / (n - 1) - 1
                    else:
                        norm_rank = 0.0

                    old_pos = signals[t].get("position", 0)
                    scale = 1.0 + 0.3 * norm_rank
                    scale = max(0.5, min(1.5, scale))
                    signals[t]["position"] = old_pos * scale
                    signals[t]["momentum_score"] = norm_rank

    return signals
