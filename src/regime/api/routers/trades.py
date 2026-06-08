"""GET /api/trades — trade log history."""

import asyncio
import json
from pathlib import Path
from fastapi import APIRouter
from regime.api.schemas import TradesResponse, TradeLogEntry, OrderEntry

router = APIRouter(prefix="/api/trades", tags=["trades"])


def _load_trades(output_dir: Path):
    from regime.trading.state import TradingState

    state = TradingState.load(output_dir / "trading_state.json")
    logs_dir = output_dir / "trade_logs"
    logs = []
    total_trades = 0

    if logs_dir.exists():
        log_files = sorted(logs_dir.glob("trade_log_*.json"), reverse=True)
        for lf in log_files:
            try:
                with open(lf) as f:
                    raw = json.load(f)
                orders = []
                for o in raw.get("orders", []):
                    orders.append(OrderEntry(
                        ticker=o.get("ticker", ""),
                        action=o.get("action", ""),
                        current_position=o.get("current_position", 0),
                        target_position=o.get("target_position", 0),
                        delta=o.get("delta", 0),
                        dollar_amount=o.get("dollar_amount", 0),
                        estimated_cost_bps=o.get("estimated_cost_bps", 0),
                    ))
                total_trades += len(orders)
                logs.append(TradeLogEntry(
                    timestamp=raw.get("timestamp", ""),
                    mode=raw.get("mode", "paper"),
                    orders=orders,
                ))
            except Exception:
                continue

    return state, logs, total_trades


@router.get("", response_model=TradesResponse)
async def get_trades():
    output_dir = Path("output")
    loop = asyncio.get_event_loop()
    state, logs, total_trades = await loop.run_in_executor(None, _load_trades, output_dir)

    from regime.trading.monitoring import check_kill_switch
    return TradesResponse(
        kill_switch_active=check_kill_switch(state),
        total_trades=total_trades,
        logs=logs,
    )
