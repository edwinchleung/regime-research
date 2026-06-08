"""Deduplicated financial metrics used across the codebase."""

import numpy as np
import pandas as pd


def sharpe(returns: pd.Series, rf_daily: float = 0.04 / 252, ann_factor: int = 252) -> float:
    """Annualized Sharpe ratio."""
    excess = returns - rf_daily
    if excess.std() < 1e-12:
        return 0.0
    return (excess.mean() / excess.std()) * np.sqrt(ann_factor)


def sortino(returns: pd.Series, rf_daily: float = 0.04 / 252, ann_factor: int = 252) -> float:
    """Annualized Sortino ratio."""
    excess = returns - rf_daily
    downside = excess[excess < 0]
    if len(downside) == 0 or downside.std() < 1e-12:
        return 0.0
    return (excess.mean() / downside.std()) * np.sqrt(ann_factor)


def max_drawdown(returns: pd.Series) -> float:
    """Maximum drawdown (negative value)."""
    cumulative = (1 + returns).cumprod()
    running_max = cumulative.cummax()
    drawdown = (cumulative - running_max) / running_max
    return drawdown.min()


def calmar(returns: pd.Series, ann_factor: int = 252) -> float:
    """Calmar ratio (annualized return / abs max drawdown)."""
    annual_ret = returns.mean() * ann_factor
    dd = abs(max_drawdown(returns))
    return annual_ret / dd if dd > 1e-12 else 0.0
