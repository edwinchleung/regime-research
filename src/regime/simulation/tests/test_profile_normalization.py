"""Tests for strict live profile normalization contract."""

from pathlib import Path

from regime.api.main import create_app
from regime.api.simulation_service import SimulationService, normalize_live_profile_request


def test_cli_parity_rejects_mode_not_live() -> None:
    result = normalize_live_profile_request({"mode": "replay"})

    assert result["ok"] is False
    assert any(item["field"] == "mode" and item["code"] == "PARITY_MODE_CONFLICT" for item in result["errors"])


def test_cli_parity_rejects_config_name_not_survivorship() -> None:
    result = normalize_live_profile_request({"config_name": "multi"})

    assert result["ok"] is False
    assert any(item["field"] == "config_name" and item["code"] == "PARITY_CONFIG_CONFLICT" for item in result["errors"])


def test_cli_parity_rejects_realism_not_simple() -> None:
    result = normalize_live_profile_request({"realism_level": "advanced"})

    assert result["ok"] is False
    assert any(item["field"] == "realism_level" and item["code"] == "PARITY_REALISM_CONFLICT" for item in result["errors"])


def test_cli_parity_ignores_throttle_interval_with_warning() -> None:
    result = normalize_live_profile_request({"throttle_interval": 1.2})

    assert result["ok"] is True
    assert result["normalized"]["throttle_interval"] == 0.5
    assert any(item["field"] == "throttle_interval" and item["code"] == "IGNORED_IN_PARITY" for item in result["warnings"])


def test_cli_parity_coerces_update_interval_to_bounds() -> None:
    low = normalize_live_profile_request({"update_interval": 1})
    high = normalize_live_profile_request({"update_interval": 999})

    assert low["ok"] is True
    assert low["normalized"]["update_interval"] == 5
    assert any(item["field"] == "update_interval" and item["code"] == "COERCED_UPDATE_INTERVAL" for item in low["warnings"])

    assert high["ok"] is True
    assert high["normalized"]["update_interval"] == 300
    assert any(item["field"] == "update_interval" and item["code"] == "COERCED_UPDATE_INTERVAL" for item in high["warnings"])


def test_initial_capital_out_of_bounds_rejected() -> None:
    too_low = normalize_live_profile_request({"initial_capital": 999})
    too_high = normalize_live_profile_request({"initial_capital": 100000001})

    assert too_low["ok"] is False
    assert any(item["field"] == "initial_capital" and item["code"] == "INVALID_INITIAL_CAPITAL" for item in too_low["errors"])

    assert too_high["ok"] is False
    assert any(item["field"] == "initial_capital" and item["code"] == "INVALID_INITIAL_CAPITAL" for item in too_high["errors"])


def test_trading_schedule_bad_format_rejected() -> None:
    result = normalize_live_profile_request({"trading_schedule": "9:30"})

    assert result["ok"] is False
    assert any(item["field"] == "trading_schedule" and item["code"] == "INVALID_TRADING_SCHEDULE" for item in result["errors"])


def test_unknown_field_rejected_with_UNKNOWN_FIELD() -> None:
    result = normalize_live_profile_request({"unknown_key": "value"})

    assert result["ok"] is False
    assert any(item["field"] == "unknown_key" and item["code"] == "UNKNOWN_FIELD" for item in result["errors"])


def test_null_and_type_rules_enforced_for_request_fields() -> None:
    result = normalize_live_profile_request(
        {
            "mode": None,
            "config_name": 123,
            "trading_schedule": 930,
            "update_interval": 1.5,
            "throttle_interval": "0.5",
            "initial_capital": "100000",
            "realism_level": False,
            "backtest_start": 20240101,
            "backtest_end": 20240102,
            "replay_speed": "2x",
        }
    )

    assert result["ok"] is False
    expected = {
        ("mode", "NULL_NOT_ALLOWED"),
        ("config_name", "INVALID_TYPE"),
        ("trading_schedule", "INVALID_TYPE"),
        ("update_interval", "INVALID_TYPE"),
        ("throttle_interval", "INVALID_TYPE"),
        ("initial_capital", "INVALID_TYPE"),
        ("realism_level", "INVALID_TYPE"),
        ("backtest_start", "INVALID_TYPE"),
        ("backtest_end", "INVALID_TYPE"),
        ("replay_speed", "INVALID_TYPE"),
    }
    actual = {(item["field"], item["code"]) for item in result["errors"]}
    assert expected == actual


def test_warnings_and_errors_ordered_by_field_then_code() -> None:
    result = normalize_live_profile_request(
        {
            "zzz": 1,
            "aaa": 2,
            "mode": "replay",
            "config_name": "multi",
            "realism_level": "advanced",
            "update_interval": 1,
            "throttle_interval": 1.0,
            "backtest_start": "2024-01-01",
            "backtest_end": "2024-02-01",
            "replay_speed": 2.0,
        }
    )

    error_pairs = [(item["field"], item["code"]) for item in result["errors"]]
    warning_pairs = [(item["field"], item["code"]) for item in result["warnings"]]

    assert error_pairs == sorted(error_pairs)
    assert warning_pairs == sorted(warning_pairs)


def test_invalid_profile_rejected_with_invalid_profile() -> None:
    result = normalize_live_profile_request({"profile": "invalid_mode"})

    assert result["ok"] is False
    assert any(item["field"] == "profile" and item["code"] == "INVALID_PROFILE" for item in result["errors"])


def test_cli_parity_replay_speed_normalizes_to_null() -> None:
    result = normalize_live_profile_request({"replay_speed": 2.0})

    assert result["ok"] is True
    assert result["normalized"]["replay_speed"] is None
    assert any(item["field"] == "replay_speed" and item["code"] == "IGNORED_IN_PARITY" for item in result["warnings"])


def test_update_config_preserves_explicit_nullable_nulls() -> None:
    service = SimulationService()

    captured: dict = {}

    async def fake_stop() -> None:
        return None

    async def fake_start(**kwargs):
        captured.update(kwargs)

    service.stop = fake_stop  # type: ignore[method-assign]
    service.start = fake_start  # type: ignore[method-assign]

    result = __import__("asyncio").run(
        service.update_config(
            request_payload={
                "profile": "non_cli_mode",
                "backtest_start": None,
                "backtest_end": None,
                "replay_speed": None,
            }
        )
    )

    assert result["success"] is True
    assert result["effective_config"]["backtest_start"] is None
    assert result["effective_config"]["backtest_end"] is None
    assert result["effective_config"]["replay_speed"] is None
    assert captured["backtest_start"] is None
    assert captured["backtest_end"] is None
    assert captured["replay_speed"] is None


def test_update_config_throttle_interval_zero_uses_real_sim_config_validation_path(monkeypatch) -> None:
    service = SimulationService()

    class _DummyEngine:
        def __init__(self, sim_config, master_config, portfolio_config, state_path, output_dir):
            self.sim_config = sim_config

        def is_running(self):
            return False

        async def start(self) -> None:
            return None

    monkeypatch.setattr("regime.api.simulation_service.SimulationEngine", _DummyEngine)
    monkeypatch.setattr("regime.api.simulation_service.set_simulation_engine", lambda engine: None)

    result = __import__("asyncio").run(
        service.update_config(
            request_payload={
                "profile": "non_cli_mode",
                "mode": "live",
                "config_name": "survivorship",
                "realism_level": "simple",
                "throttle_interval": 0.0,
                "update_interval": 60,
                "trading_schedule": "09:30",
                "initial_capital": 100000.0,
                "backtest_start": None,
                "backtest_end": None,
                "replay_speed": None,
            }
        )
    )

    assert result["success"] is True
    assert result["effective_config"]["throttle_interval"] == 0.0
    assert service.engine is not None
    assert service.engine.sim_config.throttle_interval == 0.0
    assert service.engine.sim_config.replay_speed == 1.0


def test_update_config_recovery_preserves_prior_live_profile_and_config() -> None:
    service = SimulationService()

    start_calls: list[dict] = []

    async def fake_start(**kwargs):
        start_calls.append(dict(kwargs))
        if kwargs["update_interval"] == 120:
            raise RuntimeError("start failed")

    async def fake_stop() -> None:
        service.engine = None

    service.start = fake_start  # type: ignore[method-assign]
    service.stop = fake_stop  # type: ignore[method-assign]
    service._last_effective_config = {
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

    result = __import__("asyncio").run(
        service.update_config(
            request_payload={
                "profile": "cli_parity",
                "mode": "live",
                "config_name": "survivorship",
                "realism_level": "simple",
                "update_interval": 120,
            }
        )
    )

    assert result["success"] is False
    assert len(start_calls) == 2
    assert start_calls[0]["update_interval"] == 120
    assert start_calls[1]["mode"] == "live"
    assert start_calls[1]["config_name"] == "survivorship"
    assert start_calls[1]["replay_speed"] is None


def test_non_cli_mode_update_interval_global_bounds_enforced() -> None:
    low = normalize_live_profile_request({"profile": "non_cli_mode", "update_interval": 0})
    high = normalize_live_profile_request({"profile": "non_cli_mode", "update_interval": 3601})

    assert low["ok"] is False
    assert any(item["field"] == "update_interval" and item["code"] == "INVALID_UPDATE_INTERVAL" for item in low["errors"])

    assert high["ok"] is False
    assert any(item["field"] == "update_interval" and item["code"] == "INVALID_UPDATE_INTERVAL" for item in high["errors"])


def test_non_cli_mode_throttle_interval_global_bounds_enforced() -> None:
    low = normalize_live_profile_request({"profile": "non_cli_mode", "throttle_interval": -0.1})
    high = normalize_live_profile_request({"profile": "non_cli_mode", "throttle_interval": 10.1})

    assert low["ok"] is False
    assert any(item["field"] == "throttle_interval" and item["code"] == "INVALID_THROTTLE_INTERVAL" for item in low["errors"])

    assert high["ok"] is False
    assert any(item["field"] == "throttle_interval" and item["code"] == "INVALID_THROTTLE_INTERVAL" for item in high["errors"])


def test_non_cli_mode_replay_speed_bounds_enforced() -> None:
    low = normalize_live_profile_request({"profile": "non_cli_mode", "replay_speed": 0.05})
    high = normalize_live_profile_request({"profile": "non_cli_mode", "replay_speed": 101.0})

    assert low["ok"] is False
    assert any(item["field"] == "replay_speed" and item["code"] == "INVALID_REPLAY_SPEED" for item in low["errors"])

    assert high["ok"] is False
    assert any(item["field"] == "replay_speed" and item["code"] == "INVALID_REPLAY_SPEED" for item in high["errors"])


def test_non_cli_mode_backtest_range_validation_invalid_backtest_range() -> None:
    result = normalize_live_profile_request(
        {
            "profile": "non_cli_mode",
            "backtest_start": "2025-01-01",
            "backtest_end": "2024-01-01",
        }
    )

    assert result["ok"] is False
    assert any(item["field"] == "backtest_end" and item["code"] == "INVALID_BACKTEST_RANGE" for item in result["errors"])


def test_status_path_is_api_prefixed_once() -> None:
    app = create_app()
    route_paths = {route.path for route in app.routes}

    assert "/api/simulation/status" in route_paths


def test_status_route_is_registered_before_dynamic_sim_id_route() -> None:
    app = create_app()
    route_paths = [route.path for route in app.routes]

    assert "/api/simulation/status" in route_paths
    assert "/api/simulation/{sim_id}" in route_paths
    assert route_paths.index("/api/simulation/status") < route_paths.index("/api/simulation/{sim_id}")


def test_legacy_non_api_routes_not_exposed() -> None:
    app = create_app()
    route_paths = {route.path for route in app.routes}

    assert "/simulation/status" not in route_paths
    assert "/ws/simulation/{sim_id}" not in route_paths


def test_api_prefixed_websocket_routes_exposed() -> None:
    app = create_app()
    route_paths = {route.path for route in app.routes}

    assert "/api/simulation/ws" in route_paths
    assert "/api/simulation/ws/{sim_id}" in route_paths


def test_dashboard_live_hook_uses_api_prefixed_websocket_url() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    hook_path = repo_root / "dashboard/src/hooks/useLiveSimulation.ts"
    content = hook_path.read_text(encoding="utf-8")

    assert "ws://localhost:8001/api/simulation/ws" in content
    assert "ws://localhost:8001/simulation/ws" not in content


def test_dashboard_configuration_modal_uses_api_prefixed_update_config_url() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    modal_path = repo_root / "dashboard/src/components/ConfigurationModal.tsx"
    api_path = repo_root / "dashboard/src/lib/api.ts"
    modal_content = modal_path.read_text(encoding="utf-8")
    api_content = api_path.read_text(encoding="utf-8")

    assert "api.updateLiveConfig" in modal_content
    assert '"/api/simulation/update-config"' in api_content
    assert '"/simulation/update-config"' not in api_content


def test_update_config_returns_ordered_errors_and_warnings() -> None:
    service = SimulationService()

    result = __import__("asyncio").run(
        service.update_config(
            request_payload={
                "zzz": 1,
                "aaa": 2,
                "mode": "replay",
                "config_name": "multi",
                "realism_level": "advanced",
                "update_interval": 1,
                "throttle_interval": 1.2,
                "replay_speed": 2.0,
                "backtest_start": "2024-01-01",
                "backtest_end": "2024-02-01",
            }
        )
    )

    assert result["success"] is False
    error_pairs = [(item["field"], item["code"]) for item in result["errors"]]
    warning_pairs = [(item["field"], item["code"]) for item in result["normalization_warnings"]]
    assert error_pairs == sorted(error_pairs)
    assert warning_pairs == sorted(warning_pairs)


def test_rejected_update_does_not_restart_engine_or_mutate_effective_config() -> None:
    service = SimulationService()
    calls = {"start": 0, "stop": 0}

    async def fake_stop() -> None:
        calls["stop"] += 1

    async def fake_start(**kwargs):
        calls["start"] += 1

    service.stop = fake_stop  # type: ignore[method-assign]
    service.start = fake_start  # type: ignore[method-assign]
    service._last_effective_config = {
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
    before = dict(service._last_effective_config)

    result = __import__("asyncio").run(
        service.update_config(
            request_payload={
                "mode": "replay",
                "config_name": "multi",
                "realism_level": "advanced",
            }
        )
    )

    assert result["success"] is False
    assert calls["stop"] == 0
    assert calls["start"] == 0
    assert service._last_effective_config == before


def test_restart_happens_only_when_effective_config_changes() -> None:
    service = SimulationService()

    stop_calls = {"count": 0}
    start_calls: list[dict] = []

    async def fake_stop() -> None:
        stop_calls["count"] += 1

    async def fake_start(**kwargs):
        start_calls.append(dict(kwargs))

    service.stop = fake_stop  # type: ignore[method-assign]
    service.start = fake_start  # type: ignore[method-assign]
    service._last_effective_config = {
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

    no_change = __import__("asyncio").run(service.update_config(request_payload={}))
    assert no_change["success"] is True
    assert no_change["restarted"] is False
    assert stop_calls["count"] == 0
    assert len(start_calls) == 0

    changed = __import__("asyncio").run(service.update_config(request_payload={"update_interval": 120}))
    assert changed["success"] is True
    assert changed["restarted"] is True
    assert stop_calls["count"] == 1
    assert len(start_calls) == 1


def test_status_contract_defaults_to_cli_parity_metadata_shape() -> None:
    service = SimulationService()

    metadata = service.get_runtime_metadata()

    assert metadata["active_profile"] == "cli_parity"
    assert metadata["effective_config"]["profile"] == "cli_parity"
    assert metadata["effective_config"]["mode"] == "live"
    assert metadata["effective_config"]["config_name"] == "survivorship"
    assert isinstance(metadata["normalization_warnings"], list)
    assert isinstance(metadata["rejected_or_ignored_params"], list)


def test_update_config_error_payload_includes_contract_keys() -> None:
    service = SimulationService()

    result = __import__("asyncio").run(
        service.update_config(
            request_payload={
                "mode": "replay",
                "config_name": "multi",
                "realism_level": "advanced",
            }
        )
    )

    assert result["success"] is False
    assert "errors" in result
    assert "normalization_warnings" in result


def test_non_cli_mode_accepted_values_have_no_parity_warnings() -> None:
    result = normalize_live_profile_request(
        {
            "profile": "non_cli_mode",
            "mode": "live",
            "config_name": "multi",
            "trading_schedule": "09:30",
            "update_interval": 10,
            "throttle_interval": 0.2,
            "initial_capital": 100000.0,
            "realism_level": "simple",
            "backtest_start": None,
            "backtest_end": None,
            "replay_speed": 2.0,
        }
    )

    assert result["ok"] is True
    assert result["warnings"] == []
