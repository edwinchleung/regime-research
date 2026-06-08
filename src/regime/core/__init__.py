"""Core engine — feature engineering, HMM classifier, walk-forward, evaluation."""

from regime.core.features import FeatureEngineer
from regime.core.classifier import HMMRegimeClassifier, RegimeResult
from regime.core.walk_forward import WalkForwardEngine, WalkForwardFold
from regime.core.evaluator import RegimeEvaluator
from regime.core.smoothing import smooth_regimes

__all__ = [
    "FeatureEngineer",
    "HMMRegimeClassifier",
    "RegimeResult",
    "WalkForwardEngine",
    "WalkForwardFold",
    "RegimeEvaluator",
    "smooth_regimes",
]
