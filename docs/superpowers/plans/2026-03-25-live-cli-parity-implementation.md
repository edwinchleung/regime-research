# Live CLI Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make live backend/frontend robust and default-to-CLI parity behavior, with explicit non-CLI mode and strict `/api/simulation/...` contracts.

**Architecture:** Add deterministic profile normalization and contract enforcement in backend, align all live endpoints and websocket payloads to canonical metadata, and enforce serialized/deduped rebalance execution. Modify the existing live page and related frontend state flow to render backend-effective profile/config and warnings without local drift.

**Tech Stack:** Python 3.12, FastAPI, asyncio, pytest, React, TypeScript, WebSocket.

---

## File Structure and Responsibilities

- Modify: `src/regime/api/simulation_service.py`
- Responsibility: strict request schema validation, profile normalization, deterministic ordering of warnings/errors, restart-safety behavior.

- Modify: `src/regime/api/routers/simulation_live.py`
- Responsibility: final `/api/simulation/...` routes, status/update payload contracts, websocket `config_updated` schema.

- Modify: `src/regime/api/main.py`
- Responsibility: verify router inclusion does not produce `/api/api/...`; remove legacy non-`/api` route exposure.

- Modify: `src/regime/simulation/engine.py`
- Responsibility: serialized queue, dedupe window policy, monotonic FIFO processing.

- Modify: `src/regime/simulation/rebalancer.py`
- Responsibility: stable summary return payload and prior-summary returns for deduped triggers.

- Modify: `src/regime/trading/execution.py`
- Responsibility: maintain no-mutation-on-missing-price behavior and stable status payload.

- Modify: `dashboard/src/lib/api.ts`
- Responsibility: canonical helpers for `/api/simulation/status` and `/api/simulation/update-config`.

- Modify: `dashboard/src/hooks/useLiveSimulation.ts`
- Responsibility: hydrate `activeProfile`, `effectiveConfig`, and `normalizationWarnings`; ignore unknown additive fields safely.

- Modify: `dashboard/src/components/ConfigurationModal.tsx`
- Responsibility: explicit profile selection and parity locks using API helper layer.

- Modify: `dashboard/src/pages/LiveSimulationPage.tsx`
- Responsibility: modify in place; profile badge, effective-config panel, warnings diagnostics.

- Create: `src/regime/simulation/tests/test_profile_normalization.py`
- Responsibility: full normalization matrix + strict schema + deterministic ordering + transition safety tests.

- Modify: `src/regime/simulation/tests/test_rebalancer_execution_flow.py`
- Responsibility: dedupe key composition, fixed window, FIFO monotonic behavior.

- Modify: `src/regime/simulation/tests/test_execution_consistency.py`
- Responsibility: execution and valuation consistency regressions.

- Create: `dashboard/src/hooks/__tests__/useLiveSimulation.test.ts`
- Responsibility: websocket contract hydration and unknown-field compatibility.

- Create: `dashboard/src/components/__tests__/ConfigurationModal.test.tsx`
- Responsibility: parity lock behavior and update payload correctness.

- Create: `dashboard/src/pages/__tests__/LiveSimulationPage.test.tsx`
- Responsibility: in-place page diagnostics/profile rendering.

### Task 1: Implement Full Normalization Contract + Strict Request Schema

**Files:**
- Modify: `src/regime/api/simulation_service.py`
- Test: `src/regime/simulation/tests/test_profile_normalization.py`

- [ ] **Step 1: Write failing tests for full matrix and strict schema**

```python
def test_cli_parity_rejects_mode_not_live(): ...
def test_cli_parity_rejects_config_name_not_survivorship(): ...
def test_cli_parity_rejects_realism_not_simple(): ...
def test_cli_parity_ignores_throttle_interval_with_warning(): ...
def test_cli_parity_coerces_update_interval_to_bounds(): ...
def test_initial_capital_out_of_bounds_rejected(): ...
def test_trading_schedule_bad_format_rejected(): ...
def test_unknown_field_rejected_with_UNKNOWN_FIELD(): ...
def test_null_and_type_rules_enforced_for_request_fields(): ...
def test_warnings_and_errors_ordered_by_field_then_code(): ...
def test_non_cli_mode_update_interval_global_bounds_enforced(): ...
def test_non_cli_mode_throttle_interval_global_bounds_enforced(): ...
def test_non_cli_mode_replay_speed_bounds_enforced(): ...
def test_non_cli_mode_backtest_range_validation_invalid_backtest_range(): ...
```

- [ ] **Step 2: Run test file to verify failure**

Run: `pytest src/regime/simulation/tests/test_profile_normalization.py -v`
Expected: FAIL on missing contract behavior.

- [ ] **Step 3: Implement minimal deterministic normalization/resolution**

```python
def normalize_live_config(payload: dict) -> NormalizationResult:
    # strict allowed keys
    # profile defaults to cli_parity
    # enforce matrix constants
    # return warnings/errors sorted by (field, code)
```

- [ ] **Step 4: Re-run test file to verify pass**

Run: `pytest src/regime/simulation/tests/test_profile_normalization.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/regime/api/simulation_service.py src/regime/simulation/tests/test_profile_normalization.py
git commit -m "feat: implement strict live profile normalization contract"
```

### Task 2: Route Alignment + API Contract + Transition Safety

**Files:**
- Modify: `src/regime/api/routers/simulation_live.py`
- Modify: `src/regime/api/main.py`
- Modify: `src/regime/api/simulation_service.py`
- Test: `src/regime/simulation/tests/test_profile_normalization.py`

- [ ] **Step 1: Write failing API tests for route correctness and safety**

```python
def test_status_path_is_api_prefixed_once(client):
    assert client.get("/api/simulation/status").status_code == 200

def test_legacy_non_api_routes_not_exposed(client):
    assert client.get("/simulation/status").status_code in (404, 405)

def test_update_config_returns_ordered_errors_and_warnings(client): ...
def test_rejected_update_does_not_restart_engine_or_mutate_effective_config(client): ...
def test_restart_happens_only_when_effective_config_changes(client): ...
```

- [ ] **Step 2: Run tests and verify failure**

Run: `pytest src/regime/simulation/tests/test_profile_normalization.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement minimal route and response contract changes**

```python
# ensure final routes are /api/simulation/...
# ensure no /api/api/... composition
# update-config error shape uses errors[] + warnings
# enforce no restart on error
```

- [ ] **Step 4: Re-run tests and verify pass**

Run: `pytest src/regime/simulation/tests/test_profile_normalization.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/regime/api/routers/simulation_live.py src/regime/api/main.py src/regime/api/simulation_service.py src/regime/simulation/tests/test_profile_normalization.py
git commit -m "feat: finalize /api simulation contracts and transition safety"
```

### Task 3: Serialized Queue + Dedupe Mechanics

**Files:**
- Modify: `src/regime/simulation/engine.py`
- Modify: `src/regime/simulation/rebalancer.py`
- Test: `src/regime/simulation/tests/test_rebalancer_execution_flow.py`

- [ ] **Step 1: Write failing tests for explicit dedupe semantics**

```python
def test_dedupe_window_constant_is_2000ms(): ...
def test_scheduled_dedupe_key_format_is_expected(): ...
def test_forced_dedupe_key_format_is_expected(): ...
def test_duplicate_trigger_returns_prior_summary_without_mutation(): ...
def test_fifo_uses_monotonic_enqueue_order(): ...
```

- [ ] **Step 2: Run tests and verify failure**

Run: `pytest src/regime/simulation/tests/test_rebalancer_execution_flow.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement minimal queue + dedupe behavior**

```python
self._rebalance_queue = asyncio.Queue()
self._dedupe_window_ms = 2000
# process FIFO in one worker
# dedupe by composed key and return cached prior summary
```

- [ ] **Step 4: Re-run tests and verify pass**

Run: `pytest src/regime/simulation/tests/test_rebalancer_execution_flow.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/regime/simulation/engine.py src/regime/simulation/rebalancer.py src/regime/simulation/tests/test_rebalancer_execution_flow.py
git commit -m "feat: add deterministic rebalance queue and dedupe"
```

### Task 4: Execution/Valuation Consistency Regressions

**Files:**
- Modify: `src/regime/trading/execution.py`
- Modify: `src/regime/simulation/tests/test_execution_consistency.py`

- [ ] **Step 1: Write failing regressions for no-mutation + summary stability**

```python
def test_missing_price_does_not_mutate_positions_or_shares(): ...
def test_execution_summary_counts_only_filled_orders(): ...
def test_valuation_stays_consistent_after_unfilled_orders(): ...
```

- [ ] **Step 2: Run tests and verify failure**

Run: `pytest src/regime/simulation/tests/test_execution_consistency.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement minimal fix(es) in execution path**

```python
# keep SKIPPED_NO_PRICE behavior non-mutating
# stable status/fill fields
```

- [ ] **Step 4: Re-run tests and verify pass**

Run: `pytest src/regime/simulation/tests/test_execution_consistency.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/regime/trading/execution.py src/regime/simulation/tests/test_execution_consistency.py
git commit -m "fix: preserve execution-state consistency under missing prices"
```

### Task 5: Frontend API Helper First (No Direct Fetch Drift)

**Files:**
- Modify: `dashboard/src/lib/api.ts`
- Test: `dashboard/src/hooks/__tests__/useLiveSimulation.test.ts`

- [ ] **Step 1: Write failing helper tests for `/api/simulation` paths**

```ts
it("maps getLiveStatus to /api/simulation/status", () => { ... });
it("maps updateLiveConfig to /api/simulation/update-config", () => { ... });
```

- [ ] **Step 2: Run tests and verify failure**

Run: `cd dashboard && npm test -- useLiveSimulation.test.ts`
Expected: FAIL.

- [ ] **Step 3: Implement helper methods**

```ts
getLiveStatus: () => fetchJson<LiveStatus>("/api/simulation/status")
updateLiveConfig: (data) => fetchJson<UpdateConfigResponse>("/api/simulation/update-config", { method: "POST", ... })
```

- [ ] **Step 4: Re-run tests and verify pass**

Run: `cd dashboard && npm test -- useLiveSimulation.test.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dashboard/src/lib/api.ts dashboard/src/hooks/__tests__/useLiveSimulation.test.ts
git commit -m "refactor: add canonical live simulation api helpers"
```

### Task 6: Hook Contract Hydration + WS Compatibility

**Files:**
- Modify: `dashboard/src/hooks/useLiveSimulation.ts`
- Create: `dashboard/src/hooks/__tests__/useLiveSimulation.test.ts`

- [ ] **Step 1: Write failing hook tests for canonical metadata + additive compatibility**

```ts
it("hydrates activeProfile/effectiveConfig/warnings/rejections from status", () => { ... });
it("hydrates same contract including rejected_or_ignored_params from config_updated websocket event", () => { ... });
it("ignores unknown additive fields without breaking state", () => { ... });
```

- [ ] **Step 2: Run tests and verify failure**

Run: `cd dashboard && npm test -- useLiveSimulation.test.ts`
Expected: FAIL.

- [ ] **Step 3: Implement hook updates using API helper and WS schema**

```ts
// use api.getLiveStatus / api.updateLiveConfig
// set activeProfile/effectiveConfig/normalizationWarnings from backend payload
```

- [ ] **Step 4: Re-run tests and verify pass**

Run: `cd dashboard && npm test -- useLiveSimulation.test.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dashboard/src/hooks/useLiveSimulation.ts dashboard/src/hooks/__tests__/useLiveSimulation.test.ts
git commit -m "feat: hydrate live hook from canonical backend contracts"
```

### Task 7: Configuration Modal Profile Boundaries

**Files:**
- Modify: `dashboard/src/components/ConfigurationModal.tsx`
- Create: `dashboard/src/components/__tests__/ConfigurationModal.test.tsx`
- Modify: `dashboard/src/lib/api.ts`

- [ ] **Step 1: Write failing modal tests for lock/unlock and payload correctness**

```ts
it("locks non-parity inputs in cli_parity", () => { ... });
it("enables advanced fields only after selecting non_cli_mode", () => { ... });
it("submits through api helper with profile field", () => { ... });
```

- [ ] **Step 2: Run tests and verify failure**

Run: `cd dashboard && npm test -- ConfigurationModal.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement minimal modal updates**

```tsx
// profile selector
// parity lock text
// call api.updateLiveConfig(payload)
```

- [ ] **Step 4: Re-run tests and verify pass**

Run: `cd dashboard && npm test -- ConfigurationModal.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dashboard/src/components/ConfigurationModal.tsx dashboard/src/components/__tests__/ConfigurationModal.test.tsx dashboard/src/lib/api.ts
git commit -m "feat: enforce explicit cli parity mode boundaries in config modal"
```

### Task 8: Modify Existing LiveSimulationPage In Place

**Files:**
- Modify: `dashboard/src/pages/LiveSimulationPage.tsx`
- Create: `dashboard/src/pages/__tests__/LiveSimulationPage.test.tsx`

- [ ] **Step 1: Write failing page tests for profile diagnostics**

```ts
it("renders profile badge from activeProfile", () => { ... });
it("shows effective config summary from backend payload", () => { ... });
it("renders normalization warnings panel when present", () => { ... });
it("renders rejected_or_ignored_params diagnostics when present", () => { ... });
```

- [ ] **Step 2: Run tests and verify failure**

Run: `cd dashboard && npm test -- LiveSimulationPage.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement in-place page changes**

```tsx
// no rename/new page
// add profile badge + effective config + warnings diagnostics
```

- [ ] **Step 4: Re-run tests and verify pass**

Run: `cd dashboard && npm test -- LiveSimulationPage.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add dashboard/src/pages/LiveSimulationPage.tsx dashboard/src/pages/__tests__/LiveSimulationPage.test.tsx
git commit -m "feat: add live profile and normalization diagnostics to existing page"
```

### Task 9: Parity Golden + End-to-End Verification + Docs

**Files:**
- Modify: `src/regime/simulation/tests/test_profile_normalization.py`
- Modify: `src/regime/simulation/tests/test_execution_consistency.py`
- Modify: `src/regime/simulation/tests/test_rebalancer_execution_flow.py`
- Modify: `docs/DASHBOARD.md`
- Modify: `docs/CLI_REFERENCE.md`
- Modify: `docs/GETTING_STARTED.md`

- [ ] **Step 1: Write failing parity golden tests**

```python
def test_cli_parity_live_matches_cli_fixture_outputs():
    # assert exact match for counts/status
    # assert numeric fields within fixed tolerance
    ...
```

- [ ] **Step 2: Run full simulation test suite and capture failures**

Run: `pytest src/regime/simulation/tests -v`
Expected: FAIL.

- [ ] **Step 3: Implement minimal fixture wiring + docs updates**

```text
Document:
- /api/simulation/status and /api/simulation/update-config contracts
- default cli_parity behavior and normalization semantics
- explicit non_cli_mode behavior and warning expectations
```

- [ ] **Step 4: Run full validation**

Run: `pytest src/regime/simulation/tests -v`
Expected: PASS.

Run: `cd dashboard && npm run lint && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/regime/simulation/tests docs/DASHBOARD.md docs/CLI_REFERENCE.md docs/GETTING_STARTED.md
git commit -m "test/docs: verify api live parity contracts end-to-end"
```

## Final Verification Checklist

- [ ] Full normalization matrix tested (including strict schema, type/null rules, and UNKNOWN_FIELD rejection).
- [ ] Warnings/errors sorted deterministically by `(field, code)`.
- [ ] Final routes are exactly `/api/simulation/...` with no double-prefix and no legacy non-`/api` exposure.
- [ ] Rejected config updates do not restart engine and do not mutate effective config.
- [ ] Rebalance queue is serialized with fixed `dedupe_window_ms=2000` and prior-summary dedupe behavior.
- [ ] Existing `dashboard/src/pages/LiveSimulationPage.tsx` is modified in place.
- [ ] Frontend hook tolerates additive websocket fields while using canonical contract fields.
- [ ] Frontend hydrates and renders both `normalization_warnings` and `rejected_or_ignored_params` from status and websocket contract events.
- [ ] `non_cli_mode` global bound validations are covered (`update_interval`, `throttle_interval`, `replay_speed`, `backtest` date window).
- [ ] Parity golden tests, simulation tests, dashboard lint/build pass.
