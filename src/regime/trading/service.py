"""Automated trading loop — the main() entry point for live_trading."""

import json
import argparse
import pandas as pd
from pathlib import Path
from datetime import datetime

from regime.config import MasterConfig, config_multi_asset, config_equities_only
from regime.portfolio.config import PortfolioConfig
from regime.trading.state import TradingState
from regime.trading.signals import load_trained_models, compute_daily_signals
from regime.trading.orders import generate_orders
from regime.trading.execution import execute_paper, execute_dry
from regime.trading.monitoring import (
    check_kill_switch,
    check_retrain_needed,
    print_daily_report,
)


def main():
    parser = argparse.ArgumentParser(description="HMM Regime Trading Bot")
    parser.add_argument(
        "--mode",
        choices=["paper", "dry", "ib"],
        default="paper",
        help="Execution mode: paper (simulated), dry (signals only), ib (Interactive Brokers)",
    )
    parser.add_argument(
        "--port", type=int, default=7497, help="IB Gateway port (7497=paper, 7496=live)"
    )
    parser.add_argument(
        "--capital",
        type=float,
        default=100000,
        help="Starting capital (only for new paper accounts)",
    )
    parser.add_argument(
        "--config",
        choices=["equities", "multi"],
        default="multi",
        help="Asset universe",
    )
    args = parser.parse_args()

    output_dir = Path("output")
    state_path = output_dir / "trading_state.json"
    log_dir = output_dir / "trade_logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    if args.config == "equities":
        config = config_equities_only()
    else:
        config = config_multi_asset()

    pcfg = PortfolioConfig(
        position_ema_alpha=1.0,
        enable_momentum=True,
        enable_multi_timeframe=False,
    )

    print(f"{'=' * 65}")
    print(f" HMM REGIME TRADING BOT")
    print(f" Mode: {args.mode.upper()} | Config: {args.config}")
    print(f" Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'=' * 65}")

    state = TradingState.load(state_path)
    if state.equity == 100000.0 and not state.daily_pnl:
        state.equity = args.capital
        state.peak_equity = args.capital
        state.cash = args.capital
        print(f"\n  New account initialized: ${args.capital:,.0f}")
    else:
        print(
            f"\n  Resuming: equity=${state.equity:,.0f}, "
            f"{len(state.daily_pnl)} historical days"
        )

    if check_kill_switch(state, max_drawdown=0.20):
        print(f"\n  *** KILL SWITCH ACTIVATED ***")
        print(f"  Drawdown exceeds 20%. All trading halted.")
        print(f"  Review and manually reset to continue.")
        return

    print(f"\n  Loading models...")
    models = load_trained_models(output_dir, config.data.all_tickers)

    if not models:
        print(f"  ERROR: No models loaded. Run the full pipeline first.")
        return

    if check_retrain_needed(state, retrain_interval_days=30):
        print(
            f"\n  Note: Model retraining recommended (last run: {state.last_run or 'never'})"
        )
        print(f"  Run 'regime-pipeline' to retrain the full pipeline.")

    print(f"\n  Computing signals...")
    signals = compute_daily_signals(config, models, pcfg, state)

    orders = generate_orders(signals, state, config)

    if args.mode == "paper":
        executed = execute_paper(orders, state, prices=None)
    elif args.mode == "dry":
        executed = execute_dry(orders, state)
    elif args.mode == "ib":
        print(f"\n  IB execution not yet implemented.")
        executed = execute_dry(orders, state)

    state.last_run = datetime.now().isoformat()
    state.peak_equity = max(state.peak_equity, state.equity)

    state.daily_pnl.append(
        {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "equity": state.equity,
            "n_orders": len(orders),
            "n_active": sum(1 for p in state.positions.values() if abs(p) > 0.01),
            "total_exposure": sum(abs(p) for p in state.positions.values()),
        }
    )

    state.save(state_path)
    print_daily_report(signals, orders, executed, state)

    log_path = log_dir / f"trade_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    log_data = {
        "timestamp": datetime.now().isoformat(),
        "mode": args.mode,
        "signals": {
            k: {
                kk: vv
                for kk, vv in v.items()
                if not isinstance(vv, (pd.Series, pd.DataFrame))
            }
            for k, v in signals.items()
        },
        "orders": orders,
        "executed": executed,
        "state_summary": {
            "equity": state.equity,
            "peak": state.peak_equity,
            "n_positions": len(state.positions),
        },
    }
    with open(log_path, "w") as f:
        json.dump(log_data, f, indent=2, default=str)
    print(f"\n  [Saved] {log_path}")


if __name__ == "__main__":
    main()
