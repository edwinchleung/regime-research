"""
WebSocket router for real-time simulation updates.
"""

import asyncio
import json
from typing import Dict, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from ..schemas import SimulationControlRequest, SimulationState
from ...simulation import SimulationEngine
from ...simulation.valuator import PortfolioState

router = APIRouter(prefix="/api/simulation", tags=["simulation"])

# Global simulation engine instance
_simulation_engine: SimulationEngine = None
_active_connections: Set[WebSocket] = set()


class ConnectionManager:
    """Manages WebSocket connections for real-time updates."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        """Accept new WebSocket connection."""
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        """Remove WebSocket connection."""
        self.active_connections.discard(websocket)

    async def send_personal_message(self, message: dict, websocket: WebSocket):
        """Send message to specific connection."""
        try:
            await websocket.send_text(json.dumps(message))
        except Exception:
            # Connection closed, remove it
            self.disconnect(websocket)

    async def broadcast(self, message: dict):
        """Broadcast message to all connections."""
        if not self.active_connections:
            return

        # Send to all connections, remove failed ones
        # Create a copy to avoid "set changed size during iteration" error
        failed_connections = set()
        for connection in list(self.active_connections):
            try:
                await connection.send_text(json.dumps(message))
            except Exception:
                failed_connections.add(connection)

        # Clean up failed connections
        for connection in failed_connections:
            self.disconnect(connection)


# Global connection manager
manager = ConnectionManager()


def set_simulation_engine(engine: SimulationEngine):
    """Set the global simulation engine instance."""
    global _simulation_engine
    _simulation_engine = engine

    # Register broadcast callback
    engine.register_state_callback(broadcast_portfolio_state)


async def broadcast_portfolio_state(portfolio_state: PortfolioState):
    """Broadcast portfolio state to all connected clients."""
    # Only broadcast if we have valid data (non-zero equity)
    if portfolio_state.equity <= 0:
        return

    message = {
        "type": "portfolio_update",
        "data": {
            "timestamp": portfolio_state.timestamp.isoformat(),
            "equity": portfolio_state.equity,
            "cash": portfolio_state.cash,
            "market_value": portfolio_state.market_value,
            "unrealized_pnl": portfolio_state.unrealized_pnl,
            "realized_pnl": portfolio_state.realized_pnl,
            "total_pnl": portfolio_state.total_pnl,
            "drawdown": portfolio_state.drawdown,
            "peak_equity": portfolio_state.peak_equity,
            "n_positions": portfolio_state.n_positions,
            "total_exposure": portfolio_state.total_exposure,
            "positions": portfolio_state.positions,
            "position_values": portfolio_state.position_values,
        }
    }

    await manager.broadcast(message)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time simulation updates.

    Sends portfolio state updates and handles control commands.
    """
    await manager.connect(websocket)

    # Send initial state if simulation is running and has valid data
    if _simulation_engine and _simulation_engine.is_running():
        current_state = await _simulation_engine.get_current_state()
        if current_state and current_state.equity > 0:
            await manager.send_personal_message({
                "type": "portfolio_update",
                "data": {
                    "timestamp": current_state.timestamp.isoformat(),
                    "equity": current_state.equity,
                    "cash": current_state.cash,
                    "market_value": current_state.market_value,
                    "unrealized_pnl": current_state.unrealized_pnl,
                    "realized_pnl": current_state.realized_pnl,
                    "total_pnl": current_state.total_pnl,
                    "drawdown": current_state.drawdown,
                    "peak_equity": current_state.peak_equity,
                    "n_positions": current_state.n_positions,
                    "total_exposure": current_state.total_exposure,
                    "positions": current_state.positions,
                    "position_values": current_state.position_values,
                }
            }, websocket)

    try:
        while True:
            # Wait for messages from client
            data = await websocket.receive_text()
            message = json.loads(data)

            # Handle different message types
            message_type = message.get("type")

            if message_type == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))

            elif message_type == "get_status":
                from ..simulation_service import get_simulation_service

                service = get_simulation_service()
                metadata = service.get_runtime_metadata()
                status = {
                    "type": "status",
                    "data": {
                        "simulation_running": _simulation_engine.is_running() if _simulation_engine else False,
                        "cache_stats": await _simulation_engine.get_cache_stats() if _simulation_engine else {},
                        **metadata,
                    },
                }
                await websocket.send_text(json.dumps(status))

            elif message_type == "force_rebalance":
                if _simulation_engine and _simulation_engine.is_running():
                    result = await _simulation_engine.force_rebalance()
                    response = {
                        "type": "rebalance_result",
                        "data": result
                    }
                    await websocket.send_text(json.dumps(response))

            elif message_type == "get_positions":
                if _simulation_engine and _simulation_engine.is_running():
                    positions = await _simulation_engine.get_position_details()
                    response = {
                        "type": "position_details",
                        "data": positions
                    }
                    await websocket.send_text(json.dumps(response))

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"WebSocket error: {e}")
        manager.disconnect(websocket)


@router.get("/status")
async def get_simulation_status():
    """Get current simulation status."""
    from ..simulation_service import get_simulation_service

    service = get_simulation_service()
    metadata = service.get_runtime_metadata()

    if not _simulation_engine:
        return {
            "status": "not_initialized",
            "cache_stats": {},
            "simulation_running": False,
            **metadata,
        }

    return {
        "status": "running" if _simulation_engine.is_running() else "stopped",
        "cache_stats": await _simulation_engine.get_cache_stats(),
        "current_state": await _simulation_engine.get_current_state(),
        "simulation_running": _simulation_engine.is_running(),
        **metadata,
    }


@router.post("/control")
async def control_simulation(request: SimulationControlRequest):
    """Control simulation (start/stop/rebalance)."""
    if not _simulation_engine:
        return {"success": False, "message": "Simulation not initialized"}

    if request.action == "force_rebalance":
        result = await _simulation_engine.force_rebalance()
        return {"success": True, "data": result}

    elif request.action == "get_positions":
        positions = await _simulation_engine.get_position_details()
        return {"success": True, "data": positions}

    else:
        return {"success": False, "message": f"Unknown action: {request.action}"}


@router.post("/update-config")
async def update_simulation_config(config: dict):
    """
    Update simulation configuration with graceful transition.

    Accepts partial config updates. Only provided fields will be changed.
    """
    from ..simulation_service import get_simulation_service

    service = get_simulation_service()

    # Extract config parameters
    result = await service.update_config(
        mode=config.get("mode"),
        config_name=config.get("config_name"),
        trading_schedule=config.get("trading_schedule"),
        update_interval=config.get("update_interval"),
        throttle_interval=config.get("throttle_interval"),
        initial_capital=config.get("initial_capital"),
        realism_level=config.get("realism_level"),
        backtest_start=config.get("backtest_start"),
        backtest_end=config.get("backtest_end"),
        replay_speed=config.get("replay_speed"),
        request_payload=config,
    )

    # Broadcast config change to all WebSocket clients
    if result.get("success"):
        await manager.broadcast(
            {
                "type": "config_updated",
                "data": {
                    "active_profile": result.get("active_profile"),
                    "effective_config": result.get("effective_config", {}),
                    "normalization_warnings": result.get("normalization_warnings", []),
                    "rejected_or_ignored_params": result.get("rejected_or_ignored_params", []),
                },
            }
        )

    return result