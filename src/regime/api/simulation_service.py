"""
Integration service for running simulation engine with FastAPI backend.

This module provides a way to start the simulation engine alongside the
FastAPI server and connect it to WebSocket endpoints for real-time updates.
"""

import asyncio
import re
from datetime import date
from pathlib import Path
from typing import Any, Optional

from ..config import config_multi_asset, config_survivorship_adjusted
from ..portfolio.config import PortfolioConfig
from ..simulation import SimulationConfig, SimulationEngine
from ..utils.logging import get_logger
from .routers.simulation_live import set_simulation_engine

logger = get_logger(__name__)


_ALLOWED_REQUEST_FIELDS = {
    "profile",
    "mode",
    "config_name",
    "trading_schedule",
    "update_interval",
    "throttle_interval",
    "initial_capital",
    "realism_level",
    "backtest_start",
    "backtest_end",
    "replay_speed",
}

_NULLABLE_FIELDS = {"backtest_start", "backtest_end", "replay_speed"}
_ALLOWED_PROFILES = {"cli_parity", "non_cli_mode"}

_ERROR_MESSAGES = {
    "UNKNOWN_FIELD": "Field is not supported by the live simulation API.",
    "INVALID_TYPE": "Field has an invalid type.",
    "NULL_NOT_ALLOWED": "Field cannot be null.",
    "INVALID_PROFILE": "Profile must be one of: cli_parity, non_cli_mode.",
    "INVALID_TRADING_SCHEDULE": "Trading schedule must be in HH:MM 24-hour format.",
    "PARITY_MODE_CONFLICT": "CLI parity profile requires mode=live.",
    "PARITY_CONFIG_CONFLICT": "CLI parity profile requires config_name=survivorship.",
    "PARITY_REALISM_CONFLICT": "CLI parity profile requires realism_level=simple.",
    "INVALID_INITIAL_CAPITAL": "Initial capital must be between 1,000 and 100,000,000.",
    "INVALID_UPDATE_INTERVAL": "Update interval must be within allowed bounds for profile.",
    "INVALID_THROTTLE_INTERVAL": "Throttle interval must be between 0.0 and 10.0 seconds.",
    "INVALID_REPLAY_SPEED": "Replay speed must be between 0.1 and 100.0.",
    "INVALID_BACKTEST_RANGE": "backtest_start must be on or before backtest_end.",
}

_WARNING_MESSAGES = {
    "COERCED_UPDATE_INTERVAL": "Update interval was coerced to CLI parity bounds.",
    "IGNORED_IN_PARITY": "Field is ignored in CLI parity profile.",
}


def _is_hh_mm_24h(value: str) -> bool:
    return bool(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value))


def _is_iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _sorted_issues(issues: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(issues, key=lambda item: (item["field"], item["code"]))


def _with_messages(
    issues: list[dict[str, str]],
    message_map: dict[str, str],
) -> list[dict[str, str]]:
    enriched: list[dict[str, str]] = []
    for issue in _sorted_issues(issues):
        code = issue["code"]
        enriched.append(
            {
                "field": issue["field"],
                "code": code,
                "message": message_map.get(code, "Validation issue"),
            }
        )
    return enriched


def normalize_live_profile_request(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize and validate live simulation request payload."""
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    unknown_fields = set(payload.keys()) - _ALLOWED_REQUEST_FIELDS
    for field in unknown_fields:
        errors.append({"field": field, "code": "UNKNOWN_FIELD", "message": _ERROR_MESSAGES["UNKNOWN_FIELD"]})

    normalized: dict[str, Any] = {
        "profile": "cli_parity",
        "mode": "live",
        "config_name": "survivorship",
        "trading_schedule": "09:30",
        "update_interval": 60,
        "throttle_interval": 0.5,
        "initial_capital": 100000.0,
        "realism_level": "simple",
        "backtest_start": None,
        "backtest_end": None,
        "replay_speed": None,
    }

    profile = payload.get("profile", "cli_parity")
    if profile is None:
        errors.append({"field": "profile", "code": "INVALID_TYPE"})
    elif type(profile) is not str:
        errors.append({"field": "profile", "code": "INVALID_TYPE"})
    else:
        if profile not in _ALLOWED_PROFILES:
            errors.append({"field": "profile", "code": "INVALID_PROFILE"})
        else:
            normalized["profile"] = profile

    for field in _ALLOWED_REQUEST_FIELDS - {"profile"}:
        if field not in payload:
            continue
        value = payload[field]
        if value is None and field not in _NULLABLE_FIELDS:
            errors.append({"field": field, "code": "NULL_NOT_ALLOWED"})
            continue

        if field == "mode":
            if value is None or type(value) is not str:
                errors.append({"field": field, "code": "INVALID_TYPE"})
            else:
                normalized[field] = value
        elif field == "config_name":
            if value is None or type(value) is not str:
                errors.append({"field": field, "code": "INVALID_TYPE"})
            else:
                normalized[field] = value
        elif field == "trading_schedule":
            if value is None or type(value) is not str:
                errors.append({"field": field, "code": "INVALID_TYPE"})
            elif not _is_hh_mm_24h(value):
                errors.append({"field": field, "code": "INVALID_TRADING_SCHEDULE"})
            else:
                normalized[field] = value
        elif field == "update_interval":
            if type(value) is not int:
                errors.append({"field": field, "code": "INVALID_TYPE"})
            else:
                normalized[field] = value
        elif field == "throttle_interval":
            if type(value) not in (int, float):
                errors.append({"field": field, "code": "INVALID_TYPE"})
            else:
                normalized[field] = float(value)
        elif field == "initial_capital":
            if type(value) not in (int, float):
                errors.append({"field": field, "code": "INVALID_TYPE"})
            else:
                normalized[field] = float(value)
        elif field == "realism_level":
            if value is None or type(value) is not str:
                errors.append({"field": field, "code": "INVALID_TYPE"})
            else:
                normalized[field] = value
        elif field in {"backtest_start", "backtest_end"}:
            if value is None:
                normalized[field] = None
            elif type(value) is not str:
                errors.append({"field": field, "code": "INVALID_TYPE"})
            elif not _is_iso_date(value):
                errors.append({"field": field, "code": "INVALID_TYPE"})
            else:
                normalized[field] = value
        elif field == "replay_speed":
            if value is None:
                normalized[field] = None
            elif type(value) not in (int, float):
                errors.append({"field": field, "code": "INVALID_TYPE"})
            else:
                normalized[field] = float(value)

    if errors:
        return {
            "ok": False,
            "normalized": normalized,
            "warnings": _with_messages(warnings, _WARNING_MESSAGES),
            "errors": _with_messages(errors, _ERROR_MESSAGES),
        }

    is_cli_parity = normalized["profile"] == "cli_parity"
    if is_cli_parity:
        if normalized["mode"] != "live":
            errors.append({"field": "mode", "code": "PARITY_MODE_CONFLICT"})
        if normalized["config_name"] != "survivorship":
            errors.append({"field": "config_name", "code": "PARITY_CONFIG_CONFLICT"})
        if normalized["realism_level"] != "simple":
            errors.append({"field": "realism_level", "code": "PARITY_REALISM_CONFLICT"})

        if normalized["update_interval"] < 5:
            normalized["update_interval"] = 5
            warnings.append({"field": "update_interval", "code": "COERCED_UPDATE_INTERVAL"})
        elif normalized["update_interval"] > 300:
            normalized["update_interval"] = 300
            warnings.append({"field": "update_interval", "code": "COERCED_UPDATE_INTERVAL"})

        if payload.get("throttle_interval") is not None and normalized["throttle_interval"] != 0.5:
            warnings.append({"field": "throttle_interval", "code": "IGNORED_IN_PARITY"})
        normalized["throttle_interval"] = 0.5

        if not (1000 <= normalized["initial_capital"] <= 100000000):
            errors.append({"field": "initial_capital", "code": "INVALID_INITIAL_CAPITAL"})

        for ignored_field in ("backtest_start", "backtest_end", "replay_speed"):
            if ignored_field in payload and payload[ignored_field] is not None:
                warnings.append({"field": ignored_field, "code": "IGNORED_IN_PARITY"})
        normalized["backtest_start"] = None
        normalized["backtest_end"] = None
        normalized["replay_speed"] = None
    else:
        if not (1 <= normalized["update_interval"] <= 3600):
            errors.append({"field": "update_interval", "code": "INVALID_UPDATE_INTERVAL"})

        if not (0.0 <= normalized["throttle_interval"] <= 10.0):
            errors.append({"field": "throttle_interval", "code": "INVALID_THROTTLE_INTERVAL"})

        if normalized["replay_speed"] is not None and not (0.1 <= normalized["replay_speed"] <= 100.0):
            errors.append({"field": "replay_speed", "code": "INVALID_REPLAY_SPEED"})

        backtest_start = normalized["backtest_start"]
        backtest_end = normalized["backtest_end"]
        if backtest_start is not None and backtest_end is not None:
            if backtest_start > backtest_end:
                errors.append({"field": "backtest_end", "code": "INVALID_BACKTEST_RANGE"})

    return {
        "ok": len(errors) == 0,
        "normalized": normalized,
        "warnings": _with_messages(warnings, _WARNING_MESSAGES),
        "errors": _with_messages(errors, _ERROR_MESSAGES),
    }


class SimulationService:
    """Service for managing simulation engine lifecycle."""

    def __init__(self):
        self.engine: Optional[SimulationEngine] = None
        self._task: Optional[asyncio.Task] = None
        self._last_effective_config: Optional[dict[str, Any]] = None
        self._last_normalization_warnings: list[dict[str, str]] = []

    @staticmethod
    def _build_effective_config(
        profile: str,
        mode: str,
        config_name: str,
        trading_schedule: str,
        update_interval: int,
        throttle_interval: float,
        initial_capital: float,
        realism_level: str,
        backtest_start: Optional[str],
        backtest_end: Optional[str],
        replay_speed: Optional[float],
    ) -> dict[str, Any]:
        return {
            "profile": profile,
            "mode": mode,
            "config_name": config_name,
            "trading_schedule": trading_schedule,
            "update_interval": update_interval,
            "throttle_interval": throttle_interval,
            "initial_capital": initial_capital,
            "realism_level": realism_level,
            "backtest_start": backtest_start,
            "backtest_end": backtest_end,
            "replay_speed": replay_speed,
        }

    def get_runtime_metadata(self) -> dict[str, Any]:
        effective = self._last_effective_config or self._build_effective_config(
            profile="cli_parity",
            mode="live",
            config_name="survivorship",
            trading_schedule="09:30",
            update_interval=60,
            throttle_interval=0.5,
            initial_capital=100000.0,
            realism_level="simple",
            backtest_start=None,
            backtest_end=None,
            replay_speed=None,
        )
        rejected_or_ignored_params = sorted({item["field"] for item in self._last_normalization_warnings})
        return {
            "active_profile": effective["profile"],
            "effective_config": dict(effective),
            "normalization_warnings": list(self._last_normalization_warnings),
            "rejected_or_ignored_params": rejected_or_ignored_params,
        }

    async def start(
        self,
        profile: str = "cli_parity",
        mode: str = "live",
        config_name: str = "survivorship",
        trading_schedule: str = "09:30",
        update_interval: int = 60,
        throttle_interval: float = 0.5,
        initial_capital: float = 100000.0,
        realism_level: str = "simple",
        backtest_start: Optional[str] = None,
        backtest_end: Optional[str] = None,
        replay_speed: Optional[float] = None,
    ):
        """
        Start the simulation engine.

        Args:
            mode: Simulation mode (historical, live, replay)
            config_name: Configuration preset (equities, multi)
            trading_schedule: Daily trading time (HH:MM)
            update_interval: Market data update interval (seconds)
            throttle_interval: Portfolio calculation throttle (seconds)
            initial_capital: Starting capital
            realism_level: Execution realism level
            backtest_start: Historical start date (YYYY-MM-DD)
            backtest_end: Historical end date (YYYY-MM-DD)
            replay_speed: Replay speed multiplier
        """
        if self.engine and self.engine.is_running():
            logger.warning("Simulation engine already running")
            return

        logger.info(f"Starting simulation service (mode={mode}, config={config_name})")

        # Setup configuration
        if config_name == "survivorship":
            master_config = config_survivorship_adjusted()
        elif config_name == "multi":
            master_config = config_multi_asset()
        else:
            logger.warning(f"Unknown config '{config_name}', defaulting to multi")
            master_config = config_multi_asset()

        portfolio_config = PortfolioConfig(
            position_ema_alpha=1.0,
            enable_momentum=True,
            enable_multi_timeframe=False,
        )

        effective_replay_speed = 1.0 if replay_speed is None else replay_speed

        effective_backtest_start = backtest_start or "2020-01-01"
        effective_backtest_end = backtest_end or "2024-01-01"

        sim_config = SimulationConfig(
            mode=mode,
            data_source="yahoo",
            tickers=master_config.data.all_tickers,
            update_interval=update_interval,
            throttle_interval=throttle_interval,
            trading_schedule=trading_schedule,
            realism_level=realism_level,
            initial_capital=initial_capital,
            enable_cli_output=False,  # Disable CLI output for web service
            enable_websocket=True,
            backtest_start=effective_backtest_start,
            backtest_end=effective_backtest_end,
            replay_speed=effective_replay_speed,
        )

        # Setup paths
        output_dir = Path("output")
        state_path = output_dir / "simulation_state.json"

        # Create simulation engine
        self.engine = SimulationEngine(
            sim_config=sim_config,
            master_config=master_config,
            portfolio_config=portfolio_config,
            state_path=state_path,
            output_dir=output_dir,
        )

        # Register with WebSocket router
        set_simulation_engine(self.engine)

        # Start engine
        await self.engine.start()

        self._last_effective_config = self._build_effective_config(
            profile=profile,
            mode=mode,
            config_name=config_name,
            trading_schedule=trading_schedule,
            update_interval=update_interval,
            throttle_interval=throttle_interval,
            initial_capital=initial_capital,
            realism_level=realism_level,
            backtest_start=backtest_start,
            backtest_end=backtest_end,
            replay_speed=replay_speed,
        )

        logger.info("Simulation service started successfully")

    async def stop(self):
        """Stop the simulation engine."""
        if not self.engine:
            return

        logger.info("Stopping simulation service")
        await self.engine.stop()
        self.engine = None

    async def update_config(
        self,
        mode: Optional[str] = None,
        config_name: Optional[str] = None,
        trading_schedule: Optional[str] = None,
        update_interval: Optional[int] = None,
        throttle_interval: Optional[float] = None,
        initial_capital: Optional[float] = None,
        realism_level: Optional[str] = None,
        backtest_start: Optional[str] = None,
        backtest_end: Optional[str] = None,
        replay_speed: Optional[float] = None,
        request_payload: Optional[dict[str, Any]] = None,
    ) -> dict:
        """
        Update simulation configuration with graceful transition.

        Args:
            mode: Simulation mode (historical, live, replay)
            config_name: Configuration preset (multi, survivorship, equities)
            trading_schedule: Daily trading time (HH:MM)
            update_interval: Market data update interval (seconds)
            throttle_interval: Portfolio calculation throttle (seconds)
            initial_capital: Starting capital
            realism_level: Execution realism (simple, basic, advanced)
            backtest_start: Historical start date (YYYY-MM-DD)
            backtest_end: Historical end date (YYYY-MM-DD)
            replay_speed: Replay speed multiplier

        Returns:
            Dict with success status and transition time
        """
        import time
        start_time = time.time()
        previous_effective: Optional[dict[str, Any]] = None

        try:
            payload = request_payload
            if payload is None:
                payload = {
                    "mode": mode,
                    "config_name": config_name,
                    "trading_schedule": trading_schedule,
                    "update_interval": update_interval,
                    "throttle_interval": throttle_interval,
                    "initial_capital": initial_capital,
                    "realism_level": realism_level,
                    "backtest_start": backtest_start,
                    "backtest_end": backtest_end,
                    "replay_speed": replay_speed,
                }
                payload = {k: v for k, v in payload.items() if v is not None}

            normalized_result = normalize_live_profile_request(payload)
            if not normalized_result["ok"]:
                return {
                    "success": False,
                    "message": "Invalid simulation config request",
                    "errors": normalized_result["errors"],
                    "normalization_warnings": normalized_result["warnings"],
                }

            normalized = normalized_result["normalized"]

            logger.info(
                "Updating simulation config: mode=%s, config=%s, profile=%s",
                normalized["mode"],
                normalized["config_name"],
                normalized["profile"],
            )

            previous_effective = dict(self._last_effective_config) if self._last_effective_config else None
            target_effective = self._build_effective_config(
                profile=normalized["profile"],
                mode=normalized["mode"],
                config_name=normalized["config_name"],
                trading_schedule=normalized["trading_schedule"],
                update_interval=normalized["update_interval"],
                throttle_interval=normalized["throttle_interval"],
                initial_capital=normalized["initial_capital"],
                realism_level=normalized["realism_level"],
                backtest_start=normalized["backtest_start"],
                backtest_end=normalized["backtest_end"],
                replay_speed=normalized["replay_speed"],
            )

            if previous_effective == target_effective:
                self._last_normalization_warnings = list(normalized_result["warnings"])
                transition_time = int((time.time() - start_time) * 1000)
                return {
                    "success": True,
                    "transition_time_ms": transition_time,
                    "active_profile": target_effective["profile"],
                    "effective_config": target_effective,
                    "normalization_warnings": normalized_result["warnings"],
                    "rejected_or_ignored_params": sorted({item["field"] for item in normalized_result["warnings"]}),
                    "restarted": False,
                }

            # Stop current simulation
            await self.stop()

            # Start with new configuration
            await self.start(
                profile=normalized["profile"],
                mode=normalized["mode"],
                config_name=normalized["config_name"],
                trading_schedule=normalized["trading_schedule"],
                update_interval=normalized["update_interval"],
                throttle_interval=normalized["throttle_interval"],
                initial_capital=normalized["initial_capital"],
                realism_level=normalized["realism_level"],
                backtest_start=normalized["backtest_start"],
                backtest_end=normalized["backtest_end"],
                replay_speed=normalized["replay_speed"],
            )
            self._last_effective_config = target_effective
            self._last_normalization_warnings = list(normalized_result["warnings"])

            transition_time = int((time.time() - start_time) * 1000)
            logger.info(f"Config update completed in {transition_time}ms")

            return {
                "success": True,
                "transition_time_ms": transition_time,
                "active_profile": target_effective["profile"],
                "effective_config": target_effective,
                "normalization_warnings": normalized_result["warnings"],
                "rejected_or_ignored_params": sorted({item["field"] for item in normalized_result["warnings"]}),
                "restarted": True,
            }

        except Exception as e:
            logger.error(f"Failed to update config: {e}")
            if previous_effective:
                try:
                    await self.start(
                        profile=previous_effective["profile"],
                        mode=previous_effective["mode"],
                        config_name=previous_effective["config_name"],
                        trading_schedule=previous_effective["trading_schedule"],
                        update_interval=previous_effective["update_interval"],
                        throttle_interval=previous_effective["throttle_interval"],
                        initial_capital=previous_effective["initial_capital"],
                        realism_level=previous_effective["realism_level"],
                        backtest_start=previous_effective["backtest_start"],
                        backtest_end=previous_effective["backtest_end"],
                        replay_speed=previous_effective["replay_speed"],
                    )
                    self._last_effective_config = previous_effective
                except Exception as restart_error:
                    logger.error(f"Failed to restart previous config after update error: {restart_error}")

            return {
                "success": False,
                "message": str(e)
            }

    def is_running(self) -> bool:
        """Check if simulation is running."""
        return self.engine is not None and self.engine.is_running()


# Global service instance
_simulation_service: Optional[SimulationService] = None


def get_simulation_service() -> SimulationService:
    """Get or create the global simulation service instance."""
    global _simulation_service
    if _simulation_service is None:
        _simulation_service = SimulationService()
    return _simulation_service


async def start_simulation_service():
    """Start the simulation service (called from lifespan)."""
    service = get_simulation_service()
    try:
        await service.start(profile="cli_parity", mode="live", config_name="survivorship", replay_speed=None)
    except Exception as e:
        logger.error(f"Failed to start simulation service: {e}")


async def stop_simulation_service():
    """Stop the simulation service (called from lifespan)."""
    service = get_simulation_service()
    try:
        await service.stop()
    except Exception as e:
        logger.error(f"Failed to stop simulation service: {e}")