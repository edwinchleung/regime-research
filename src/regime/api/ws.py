"""WebSocket /ws/simulation/{id} — stream progress events."""

import asyncio
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from regime.api.runner import get_simulation

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websocket"])


@router.websocket("/ws/{sim_id}")
async def simulation_ws(websocket: WebSocket, sim_id: str):
    state = get_simulation(sim_id)
    if state is None:
        await websocket.close(code=4004, reason="Simulation not found")
        return

    await websocket.accept()

    try:
        while True:
            try:
                event = await asyncio.wait_for(state.progress_queue.get(), timeout=30.0)
                await websocket.send_json(event)
                if event.get("type") in ("complete", "error"):
                    break
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("WebSocket error for sim %s: %s", sim_id, e)
