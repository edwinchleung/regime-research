"""FastAPI app factory, CORS, lifespan, serve() entry point."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    from .simulation_service import start_simulation_service, stop_simulation_service

    # Start simulation service
    await start_simulation_service()

    yield

    # Shutdown
    await stop_simulation_service()


def create_app() -> FastAPI:
    # Router prefixes are fully qualified (for example, /api/simulation).
    # Keep app-level includes unprefixed to avoid /api/api/... composition.
    app = FastAPI(title="HMM Regime Dashboard", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from regime.api.routers.config import router as config_router
    from regime.api.routers.simulation import router as simulation_router
    from regime.api.routers.portfolio import router as portfolio_router
    from regime.api.routers.assets import router as assets_router
    from regime.api.routers.trades import router as trades_router
    from regime.api.routers.simulation_live import router as simulation_live_router
    from regime.api.ws import router as ws_router

    app.include_router(config_router)
    app.include_router(simulation_live_router)
    app.include_router(simulation_router)
    app.include_router(portfolio_router)
    app.include_router(assets_router)
    app.include_router(trades_router)
    app.include_router(ws_router, prefix="/api/simulation")

    return app


app = create_app()


def serve():
    """Entry point for `regime-dashboard` CLI command."""
    import uvicorn
    uvicorn.run(
        "regime.api.main:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
    )
