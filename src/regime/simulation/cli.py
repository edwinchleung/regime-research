"""
CLI interface for real-time trading simulation.
"""

import argparse
import asyncio
from pathlib import Path

from ..config import config_equities_only, config_multi_asset, config_survivorship_adjusted
from ..portfolio.config import PortfolioConfig
from ..utils.logging import get_logger
from .config import SimulationConfig
from .engine import SimulationEngine
from .valuator import PortfolioState

logger = get_logger(__name__)


class CLIDisplay:
    """CLI display for real-time simulation updates."""

    def __init__(self, enable_output: bool = True):
        self.enable_output = enable_output
        self._last_display = 0

    def update(self, portfolio_state: PortfolioState) -> None:
        """Update CLI display with portfolio state."""
        if not self.enable_output:
            return

        # Throttle display updates (max every 5 seconds)
        now = portfolio_state.timestamp.timestamp()
        if now - self._last_display < 5:
            return

        self._last_display = now

        print(f"\\n{'='*60}")
        print(f"Real-Time Portfolio Status - {portfolio_state.timestamp.strftime('%H:%M:%S')}")
        print(f"{'='*60}")
        print(f"Equity:        ${portfolio_state.equity:>12,.2f}")
        print(f"Cash:          ${portfolio_state.cash:>12,.2f}")
        print(f"Market Value:  ${portfolio_state.market_value:>12,.2f}")
        print(f"Unrealized:    ${portfolio_state.unrealized_pnl:>12,.2f}")
        print(f"Total PnL:     ${portfolio_state.total_pnl:>12,.2f}")
        print(f"Drawdown:      {portfolio_state.drawdown*100:>11.2f}%")
        print(f"Positions:     {portfolio_state.n_positions:>12}")
        print(f"Exposure:      {portfolio_state.total_exposure:>11.2f}x")

        # Show top positions
        if portfolio_state.position_values:
            print(f"\\nTop Positions:")
            sorted_positions = sorted(
                portfolio_state.position_values.items(),
                key=lambda x: abs(x[1]),
                reverse=True
            )[:5]
            for ticker, value in sorted_positions:
                pct = portfolio_state.positions.get(ticker, 0) * 100
                print(f"  {ticker:<6} ${value:>10,.0f} ({pct:>5.1f}%)")


async def run_simulation(args) -> None:
    """Run the real-time simulation."""
    # Setup configuration
    if args.config == "equities":
        master_config = config_equities_only()
    elif args.config == "survivorship":
        master_config = config_survivorship_adjusted()
    else:
        master_config = config_multi_asset()

    portfolio_config = PortfolioConfig(
        position_ema_alpha=1.0,
        enable_momentum=True,
        enable_multi_timeframe=False,
    )

    sim_config = SimulationConfig(
        mode=args.mode,
        data_source=args.data_source,
        tickers=args.tickers or master_config.data.all_tickers,
        update_interval=args.update_interval,
        throttle_interval=args.throttle_interval,
        trading_schedule=args.trading_schedule,
        realism_level=args.realism,
        initial_capital=args.capital,
        enable_cli_output=not args.quiet,
        backtest_start=args.backtest_start,
        backtest_end=args.backtest_end,
        replay_speed=args.replay_speed,
    )

    # Setup paths
    output_dir = Path(args.output_dir)
    state_path = output_dir / "simulation_state.json"

    # Create simulation engine
    engine = SimulationEngine(
        sim_config=sim_config,
        master_config=master_config,
        portfolio_config=portfolio_config,
        state_path=state_path,
        output_dir=output_dir,
    )

    # Setup CLI display
    cli_display = CLIDisplay(enable_output=not args.quiet)
    engine.register_state_callback(cli_display.update)

    try:
        # Start simulation
        await engine.start()

        if not args.quiet:
            print(f"\\n[Press Ctrl+C to stop simulation]")

        # Keep running until interrupted
        while True:
            await asyncio.sleep(1)

    except KeyboardInterrupt:
        print(f"\\n\\nStopping simulation...")
        await engine.stop()

    except Exception as e:
        logger.error(f"Simulation error: {e}")
        await engine.stop()


def main() -> None:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Real-time HMM regime trading simulation",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    # Mode and data source
    parser.add_argument(
        "--mode",
        choices=["historical", "live", "replay"],
        default="replay",
        help="Simulation mode",
    )
    parser.add_argument(
        "--data-source",
        choices=["yahoo", "alphavantage", "csv"],
        default="yahoo",
        help="Market data source",
    )

    # Configuration
    parser.add_argument(
        "--config",
        choices=["equities", "multi", "survivorship"],
        default="multi",
        help="Asset universe configuration",
    )
    parser.add_argument(
        "--capital",
        type=float,
        default=100000,
        help="Initial capital",
    )

    # Timing
    parser.add_argument(
        "--update-interval",
        type=int,
        default=60,
        help="Market data update interval (seconds)",
    )
    parser.add_argument(
        "--throttle-interval",
        type=float,
        default=0.5,
        help="Portfolio calculation throttle interval (seconds)",
    )
    parser.add_argument(
        "--trading-schedule",
        default="09:30",
        help="Daily trading time (HH:MM in ET)",
    )

    # Execution realism
    parser.add_argument(
        "--realism",
        choices=["simple", "basic", "advanced"],
        default="simple",
        help="Execution realism level",
    )

    # Backtesting (for historical/replay mode)
    parser.add_argument(
        "--backtest-start",
        default="2020-01-01",
        help="Backtest start date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--backtest-end",
        default="2024-01-01",
        help="Backtest end date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--replay-speed",
        type=float,
        default=1.0,
        help="Replay speed multiplier (1.0 = real-time)",
    )

    # Tickers
    parser.add_argument(
        "--tickers",
        nargs="*",
        help="Specific tickers to simulate (default: use config universe)",
    )

    # Output
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Output directory for models and logs",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress CLI output",
    )

    args = parser.parse_args()

    # Run simulation
    try:
        asyncio.run(run_simulation(args))
    except KeyboardInterrupt:
        print("\\nShutdown complete.")


if __name__ == "__main__":
    main()