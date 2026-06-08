"""Kill switch, portfolio value, daily reports."""

import pandas as pd
from datetime import datetime
from typing import Dict

from regime.trading.state import TradingState


def compute_portfolio_value(state: TradingState, prices: Dict[str, float]) -> float:
    """Calculate current portfolio value using mark-to-market pricing."""
    if not state.shares and state.positions:
        for ticker, position_fraction in state.positions.items():
            if abs(position_fraction) < 0.001:
                continue
            current_price = prices.get(ticker)
            if current_price and current_price > 0:
                dollar_value = position_fraction * state.equity
                shares = dollar_value / current_price
                state.shares[ticker] = shares
                state.entry_prices[ticker] = current_price

    positions_value = 0.0
    for ticker, shares in state.shares.items():
        if abs(shares) < 0.001:
            continue
        current_price = prices.get(ticker)
        if current_price is None:
            entry_price = state.entry_prices.get(ticker, 0)
            if entry_price > 0:
                positions_value += shares * entry_price
        else:
            positions_value += shares * current_price

    total_invested_fraction = sum(abs(pos) for pos in state.positions.values())
    cash_value = state.equity * (1.0 - min(total_invested_fraction, 1.0))

    return cash_value + positions_value


def check_kill_switch(state: TradingState, max_drawdown: float = 0.20) -> bool:
    """Emergency stop if drawdown exceeds threshold."""
    if state.peak_equity <= 0:
        return False
    current_dd = (state.peak_equity - state.equity) / state.peak_equity
    return current_dd > max_drawdown


def check_retrain_needed(state: TradingState, retrain_interval_days: int = 30) -> bool:
    """Check if model retraining is due."""
    if not state.last_run:
        return True
    last = pd.Timestamp(state.last_run)
    now = pd.Timestamp.now()
    return (now - last).days >= retrain_interval_days


def print_daily_report(signals, orders, executed, state):
    """Print end-of-day summary."""
    print(f"\n{'=' * 65}")
    print(f" DAILY TRADING REPORT — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'=' * 65}")

    print(f"\n  SIGNALS:")
    print(
        f"  {'Ticker':<12} {'Position':>8} {'Prob':>7} {'VolScl':>7} "
        f"{'State':>6} {'Favorable':>10}"
    )
    print(f"  {'-' * 55}")

    for ticker, sig in sorted(signals.items()):
        pos = sig.get("position", 0)
        prob = sig.get("raw_prob", 0)
        vs = sig.get("vol_scalar", 0)
        st = sig.get("latest_state", -1)
        fav = sig.get("state_is_favorable", False)
        print(
            f"  {ticker:<12} {pos:>8.4f} {prob:>6.2%} {vs:>7.2f} "
            f"{st:>6} {'YES' if fav else 'NO':>10}"
        )

    if orders:
        print(f"\n  ORDERS ({len(orders)} generated):")
        print(
            f"  {'Ticker':<12} {'Action':>6} {'Current':>8} {'Target':>8} "
            f"{'Delta':>8} {'$ Amount':>10}"
        )
        print(f"  {'-' * 55}")
        for o in orders:
            print(
                f"  {o['ticker']:<12} {o['action']:>6} {o['current_position']:>8.4f} "
                f"{o['target_position']:>8.4f} {o['delta']:>+8.4f} "
                f"${o['dollar_amount']:>9,.0f}"
            )
    else:
        print(f"\n  NO ORDERS — positions unchanged")

    if executed:
        print(f"\n  EXECUTION:")
        for ex in executed:
            print(f"    {ex['ticker']}: {ex['status']}")

    total_exposure = sum(abs(p) for p in state.positions.values())
    n_active = sum(1 for p in state.positions.values() if abs(p) > 0.01)
    dd = (
        (state.peak_equity - state.equity) / state.peak_equity
        if state.peak_equity > 0
        else 0
    )

    print(f"\n  PORTFOLIO STATE:")
    print(f"    Equity:      ${state.equity:>12,.2f}")
    print(f"    Peak:        ${state.peak_equity:>12,.2f}")
    print(f"    Drawdown:    {dd:>12.2%}")
    print(f"    Exposure:    {total_exposure:>12.2f}x")
    print(f"    Active:      {n_active:>12} assets")
    print(f"    Total trades:{state.total_trades:>12}")
