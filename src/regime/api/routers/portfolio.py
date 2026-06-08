"""GET /api/portfolio — current TradingState + metrics."""

import asyncio
from pathlib import Path
from fastapi import APIRouter
from regime.api.schemas import PortfolioResponse, PortfolioMetrics, DailyPnlEntry

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("", response_model=PortfolioResponse)
async def get_portfolio():
    from regime.trading.state import TradingState
    from regime.trading.monitoring import check_kill_switch
    import pandas as pd

    output_dir = Path("output")
    loop = asyncio.get_event_loop()
    state = await loop.run_in_executor(None, lambda: TradingState.load(output_dir / "trading_state.json"))

    metrics = PortfolioMetrics()
    if state.daily_pnl:
        from regime.utils.metrics import sharpe, sortino, max_drawdown, calmar
        equity_series = [entry["equity"] for entry in state.daily_pnl if "equity" in entry]
        if len(equity_series) >= 2:
            returns = pd.Series(equity_series).pct_change().dropna()
            if len(returns) > 1:
                metrics = PortfolioMetrics(
                    sharpe=round(sharpe(returns), 3),
                    sortino=round(sortino(returns), 3),
                    calmar=round(calmar(returns), 3),
                    annual_return=round(float(returns.mean() * 252), 4),
                    max_drawdown=round(max_drawdown(returns), 4),
                )

    dd_pct = 0.0
    if state.peak_equity > 0:
        dd_pct = round((state.equity - state.peak_equity) / state.peak_equity * 100, 2)

    daily_pnl_entries = [
        DailyPnlEntry(
            date=e.get("date", ""),
            equity=e.get("equity", 0),
            n_orders=e.get("n_orders", 0),
            n_active=e.get("n_active", 0),
            total_exposure=e.get("total_exposure", 0),
        )
        for e in (state.daily_pnl or [])
    ]

    return PortfolioResponse(
        equity=state.equity,
        peak_equity=state.peak_equity,
        cash=state.cash,
        drawdown_pct=dd_pct,
        total_trades=state.total_trades,
        last_run=state.last_run,
        kill_switch_active=check_kill_switch(state),
        positions=state.positions or {},
        shares=state.shares or {},
        entry_prices=state.entry_prices or {},
        daily_pnl=daily_pnl_entries,
        metrics=metrics,
    )
