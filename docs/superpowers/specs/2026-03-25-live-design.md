# Live Simulation Robustness + CLI Parity Design

Date: 2026-03-25
Status: Approved (Design)
Scope: Backend live simulation logic and frontend live monitoring/configuration flow

## 1. Objective

Refactor and harden the live simulation backend and frontend so default behavior is robust and consistent with CLI `regime-stock-backtest` semantics, while allowing explicit non-CLI experimentation behind a visible mode boundary.

## 2. Constraints and Principles

- Default runtime mode must be `cli_parity`.
- Signal generation, order generation, execution, and valuation semantics must follow the same core chain as CLI behavior.
- Frontend flexibility is allowed only in explicit `non_cli_mode`.
- No silent drift between requested config and applied config.
- API responses and WebSocket events must return canonical applied config metadata.
- Backend enforcement is authoritative; frontend gating is advisory only.

### 2.1 Normative CLI Parity Contract

This section is the canonical parity contract.

`cli_parity` baseline constants:
- Signal chain: `compute_daily_signals -> generate_orders -> execute_paper -> PortfolioValuator.calculate_portfolio_state`
- Universe/config source: `config_name = "survivorship"`
- Mode allowlist: `["live"]`
- Realism allowlist: `["simple"]`
- `update_interval` bounds: min `5`, max `300`, default `60`
- `throttle_interval` fixed: `0.5` (all other values ignored in `cli_parity`)
- `initial_capital` bounds: min `1000`, max `100000000`, default `100000`
- Paper execution semantics: unavailable/invalid prices result in skipped orders with no holdings mutation
- Execution summary semantics: `n_executed` counts only filled paper orders

Parameter contract table:

| Input Field | `cli_parity` Rule | `non_cli_mode` Rule | Violation Behavior | Code |
|---|---|---|---|---|
| `profile` | default `cli_parity` | explicit `non_cli_mode` allowed | invalid value rejected | `INVALID_PROFILE` |
| `mode` | fixed to `live` | any supported mode | if not `live` in parity, reject | `PARITY_MODE_CONFLICT` |
| `config_name` | fixed to `survivorship` | broader set allowed | if not `survivorship` in parity, reject | `PARITY_CONFIG_CONFLICT` |
| `trading_schedule` | allowed with `HH:MM` 24h validation | allowed | bad format rejected | `INVALID_TRADING_SCHEDULE` |
| `update_interval` | allowed in `[5, 300]`, default `60` | allowed in global `[1, 3600]` | out of range coerced + warning | `COERCED_UPDATE_INTERVAL` |
| `throttle_interval` | fixed to `0.5` | allowed in global `[0.0, 10.0]` | ignored + warning in parity | `IGNORED_IN_PARITY` |
| `initial_capital` | allowed in `[1000, 100000000]`, default `100000` | allowed in same global bounds | invalid rejected | `INVALID_INITIAL_CAPITAL` |
| `realism_level` | fixed to `simple` | full supported set | if not `simple` in parity, reject | `PARITY_REALISM_CONFLICT` |
| `backtest_start` / `backtest_end` | ignored in parity (`mode=live`) | allowed | ignored + warning in parity; invalid range rejected in non-cli | `IGNORED_IN_PARITY` / `INVALID_BACKTEST_RANGE` |
| `replay_speed` | ignored in parity (`mode=live`) | allowed in `[0.1, 100.0]` | ignored + warning in parity | `IGNORED_IN_PARITY` |
| unknown fields | not allowed | not allowed | rejected | `UNKNOWN_FIELD` |

Decision precedence for request normalization:
1. Validate profile and request schema.
2. Enforce mode/config allowlist for selected profile.
3. Apply field-level coercions.
4. Apply field-level ignores.
5. Emit warnings/rejections in deterministic order (sorted by field name, then code).

## 3. Approach (Selected)

Selected approach: Core parity adapter layer.

- Introduce a profile resolver in backend.
- Profiles:
  - `cli_parity` (default)
  - `non_cli_mode` (explicit opt-in)
- `cli_parity` normalizes/rejects non-parity parameters and exposes normalization metadata.

## 4. Architecture Boundaries

### 4.1 Parity Profile Resolver

A backend resolver that maps incoming live simulation config requests into an effective profile and effective settings.

Responsibilities:
- Choose active profile (`cli_parity` default).
- Normalize inputs for parity mode.
- Enforce allowlist/denylist at server side.
- Produce metadata:
  - `active_profile`
  - `effective_config`
  - `normalization_warnings`
  - `rejected_or_ignored_params`

### 4.2 Execution Consistency Layer

Single orchestrated call path for:
- `compute_daily_signals`
- `generate_orders`
- `execute_paper`
- `PortfolioValuator.calculate_portfolio_state`

Concurrency and idempotency contract:
- All rebalance triggers (scheduled + forced) enter one serialized queue.
- Only one rebalance is allowed to mutate `TradingState` at a time.
- `dedupe_window_ms` is fixed to `2000`.
- Each trigger has `request_id` and `dedupe_key`.
- `dedupe_key` composition:
  - scheduled trigger: `scheduled:{yyyy-mm-dd}:{trading_schedule}`
  - forced trigger: `forced:{floor(epoch_ms/2000)}`
- Duplicate trigger with same `dedupe_key` within `dedupe_window_ms` returns prior summary without reapplying state mutation.
- FIFO ordering uses monotonic enqueue timestamp captured by the engine event loop clock.

### 4.3 API Contract Layer

All endpoints/events include applied-profile metadata with explicit schemas. Path convention for this feature set is `/api/...` prefixed simulation routes (`/api/simulation/...`). Legacy non-`/api` simulation routes are removed as part of this refactor and frontend callers must migrate in the same change set.

#### 4.3.1 `GET /api/simulation/status` response schema

```json
{
  "status": "running",
  "active_profile": "cli_parity",
  "effective_config": {
    "mode": "live",
    "config_name": "survivorship",
    "trading_schedule": "09:30",
    "update_interval": 60,
    "throttle_interval": 0.5,
    "initial_capital": 100000.0,
    "realism_level": "simple",
    "backtest_start": null,
    "backtest_end": null,
    "replay_speed": null
  },
  "normalization_warnings": [
    {
      "code": "IGNORED_IN_PARITY",
      "field": "replay_speed",
      "message": "replay_speed ignored in cli_parity/live mode"
    }
  ],
  "rejected_or_ignored_params": ["replay_speed"],
  "cache_stats": {},
  "simulation_running": true
}
```

#### 4.3.2 `POST /api/simulation/update-config` request/response schema

Request schema (strict validation):

```json
{
  "profile": "cli_parity",
  "mode": "live",
  "config_name": "survivorship",
  "trading_schedule": "09:30",
  "update_interval": 60,
  "throttle_interval": 0.5,
  "initial_capital": 100000.0,
  "realism_level": "simple",
  "backtest_start": null,
  "backtest_end": null,
  "replay_speed": null
}
```

Request rules:
- Allowed keys are exactly the schema keys above.
- `profile` is optional; default is `cli_parity`.
- All other keys are optional patch-style fields.
- Unknown keys are rejected with `UNKNOWN_FIELD`.
- Field types are strict (`string`, `number`, `null` where shown) and type mismatches are rejected.
- `null` is only valid for `backtest_start`, `backtest_end`, and `replay_speed`.

Success response schema:

```json
{
  "success": true,
  "transition_time_ms": 153,
  "active_profile": "cli_parity",
  "effective_config": {},
  "normalization_warnings": [],
  "rejected_or_ignored_params": []
}
```

Error shape (multi-violation, deterministic ordering by field name then code):

```json
{
  "success": false,
  "errors": [
    {
      "code": "PARITY_CONFIG_CONFLICT",
      "field": "config_name",
      "message": "config_name not allowed in cli_parity"
    },
    {
      "code": "PARITY_MODE_CONFLICT",
      "field": "mode",
      "message": "mode must be live in cli_parity"
    }
  ],
  "normalization_warnings": []
}
```

If both errors and warnings exist, no engine restart occurs and response returns full `errors` list plus warnings.

#### 4.3.3 WebSocket `config_updated` event schema

```json
{
  "type": "config_updated",
  "data": {
    "active_profile": "cli_parity",
    "effective_config": {},
    "normalization_warnings": [],
    "rejected_or_ignored_params": []
  }
}
```

Compatibility/versioning rule:
- New fields are additive only.
- Existing fields cannot change type.
- Unknown fields must be ignored by frontend readers.

### 4.4 Frontend Mode Guard

Frontend displays and enforces current profile from backend metadata.
- Default badge: `CLI Parity`.
- Advanced controls gated by explicit switch to `Non-CLI mode`.
- Backend remains authoritative; frontend cannot force parity bypass.

### 4.5 Mode Transition State Machine

Allowed transitions:
- `cli_parity -> cli_parity` (config update within parity constraints)
- `cli_parity -> non_cli_mode` (explicit profile switch required)
- `non_cli_mode -> cli_parity` (explicit profile switch required)
- `non_cli_mode -> non_cli_mode` (free update within global constraints)

Transition steps:
1. Validate requested profile and fields.
2. Apply profile-specific normalization/rejection.
3. Stop service and restart with effective config (if config changed).
4. Broadcast canonical metadata.

Failure response behavior:
- No partial state mutation on rejected config.
- Return deterministic error payload with code and field.

## 5. Data Flow

Default flow:
1. Live API request or WebSocket control message arrives.
2. Backend profile resolver applies `cli_parity` by default.
3. Effective config is computed and stored in-memory as canonical runtime config.
4. Rebalancer executes via shared serialized execution chain.
5. Valuator updates portfolio state.
6. WebSocket broadcasts portfolio/status/config events including profile metadata.

State lifecycle:
- Effective config is runtime-canonical in service memory.
- On process restart, startup configuration is recomputed from startup defaults and profile resolver, then published on first status/config event.
- On websocket reconnect, client must request `get_status` and treat returned effective config as source of truth.

## 6. Backend Refactor Plan (By File)

### 6.1 `src/regime/api/simulation_service.py`

- Add profile-aware config normalization.
- Make startup and update paths default to `cli_parity`.
- Persist effective config/profile in service state.
- Return normalization metadata from `update_config`.
- Enforce backend allowlist/denylist independently of UI.

### 6.2 `src/regime/api/routers/simulation_live.py`

- Route config updates through profile resolver path.
- Extend status payload to include:
  - active profile
  - effective config
  - normalization warnings/rejections
- Broadcast config updates with same metadata over WebSocket.

### 6.3 `src/regime/simulation/rebalancer.py`

- Preserve execution chain.
- Harden result contract around:
  - `n_orders`
  - `n_executed` (filled only)
  - `n_skipped`
- Preserve no-desync behavior when prices are unavailable.
- Respect serialized trigger execution and dedupe semantics.

### 6.4 `src/regime/trading/execution.py`

- Preserve missing-price skip behavior without mutating holdings.
- Keep stable execution result payload for downstream consumers.

### 6.5 `src/regime/simulation/engine.py`

- Ensure scheduled and forced rebalance paths use consistent semantics.
- Integrate serialized trigger queue and dedupe behavior.
- Attach profile/effective config snapshot to status surface where appropriate.

### 6.6 `src/regime/api/main.py`

- Keep unchanged unless schema wiring is required for extended status payloads.

## 7. Frontend Refactor Plan

### 7.1 `dashboard/src/hooks/useLiveSimulation.ts`

Add profile-aware state:
- `activeProfile: "cli_parity" | "non_cli_mode"`
- `effectiveConfig`
- `normalizationWarnings`

Behavior:
- On status/config events, sync local state from backend effective config.
- Do not rely on optimistic local config as source of truth.

### 7.2 `dashboard/src/components/ConfigurationModal.tsx`

- Add profile selector defaulting to `CLI Parity`.
- In parity mode:
  - lock/hide non-parity controls
  - show explanatory text about parity lock
- In non-CLI mode:
  - unlock advanced controls
  - show explicit divergence warning

### 7.3 `dashboard/src/pages/LiveSimulationPage.tsx`

- Modify this existing page in place (no rename/new page).
- Add persistent profile badge.
- Show effective config summary card from backend metadata.
- Show normalization warnings/rejections panel.

### 7.4 `dashboard/src/lib/api.ts`

- Align typed request/response contracts for live config endpoints if used by this page path.
- Avoid mixed direct fetch and helper behavior for same contract surface.

## 8. Testing and Verification

### 8.1 Backend Tests

1. Profile normalization tests
- `cli_parity` rejects/ignores/coerces fields per contract table.
- Response includes profile/effective config/metadata.
- Warning/rejection ordering is deterministic.

2. Execution parity regression tests
- Unfilled orders do not desync positions/shares.
- Scheduled and forced rebalance produce consistent execution semantics.
- Filled/skipped counts remain accurate.
- Duplicate trigger with same dedupe key does not re-mutate state.

3. API integration tests
- `update-config` returns normalized config in parity mode.
- `status` returns active profile and effective config.
- WebSocket `config_updated` mirrors REST metadata.

### 8.2 Frontend Tests

1. Hook tests
- Correctly hydrates active profile/effective config/warnings from backend events.
- Backend effective config overrides stale local state.

2. UI tests
- Modal lock/unlock behavior by profile.
- Profile badge and diagnostics panel reflect backend metadata.
- Non-CLI requires explicit user mode switch.

### 8.3 Parity Golden Tests

For shared deterministic fixtures, compare `cli_parity` live outputs to CLI outputs for:
- generated orders summary fields
- execution summary fields (`n_orders`, `n_executed`, `n_skipped`)
- portfolio state core fields (`equity`, `cash`, `market_value`, `total_pnl`)

Pass rule:
- Exact match for counts and categorical status fields.
- Numeric fields must match within fixed tolerance configured in test constants.

### 8.4 Verification Matrix

1. Default startup in parity mode
- UI shows `CLI Parity`.
- Effective config displayed and stable.

2. Submit non-parity params while in parity mode
- Backend emits normalization warnings/errors.
- No silent drift in applied behavior.

3. Force and scheduled rebalance
- Consistent execution summary semantics.
- Serialized trigger behavior preserved.

4. Switch to non-CLI mode
- UI mode badge changes.
- Advanced params applied and clearly marked as divergent.

## 9. Acceptance Criteria

1. Default live run uses `cli_parity` and is visibly labeled.
2. Backend always returns canonical applied config for status/update/config events.
3. Execution and valuation semantics remain CLI-consistent in parity mode.
4. Frontend cannot silently apply non-parity behavior without explicit mode switch.
5. Regression and golden parity tests for desync/fill-count/parity issues pass.

## 10. Backward Compatibility

- API and WebSocket contract evolution is additive only.
- Existing keys keep type stability.
- Frontend consumers must ignore unknown fields.
- Error codes are stable identifiers; messages may be refined without changing code identifiers.

## 11. Out of Scope

- Strategy logic redesign.
- New alpha/risk models.
- Unrelated dashboard redesign outside live simulation profile visibility and controls.
