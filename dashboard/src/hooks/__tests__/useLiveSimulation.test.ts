import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '@/lib/api';
import { useLiveSimulation } from '@/hooks/useLiveSimulation';

vi.mock('@/lib/api', () => ({
  api: {
    getLiveStatus: vi.fn(),
    updateLiveConfig: vi.fn(),
  },
}));

class MockWebSocket {
  static readonly OPEN = 1;

  onopen: (() => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  onclose: (() => void) | null = null;
  readyState = MockWebSocket.OPEN;
  sent: string[] = [];

  constructor(url: string) {
    void url;
    setTimeout(() => {
      this.onopen?.();
    }, 0);
  }

  send(message: string) {
    this.sent.push(message);
  }

  close() {
    this.onclose?.();
  }

  emit(message: unknown) {
    this.onmessage?.({ data: JSON.stringify(message) } as MessageEvent);
  }
}

describe('useLiveSimulation', () => {
  const wsInstances: MockWebSocket[] = [];

  beforeEach(() => {
    vi.useFakeTimers();
    wsInstances.length = 0;

    vi.stubGlobal(
      'WebSocket',
      vi.fn().mockImplementation((url: string) => {
        const ws = new MockWebSocket(url);
        wsInstances.push(ws);
        return ws;
      })
    );

    vi.mocked(api.getLiveStatus).mockResolvedValue({
      simulation_running: true,
      cache_stats: {},
      active_profile: 'cli_parity',
      effective_config: {
        mode: 'live',
        config_name: 'survivorship',
        trading_schedule: '09:30',
        update_interval: 60,
        initial_capital: 100000,
        realism_level: 'simple',
      },
      normalization_warnings: [
        {
          code: 'IGNORED_IN_PARITY',
          field: 'replay_speed',
          message: 'replay_speed ignored in cli_parity/live mode',
        },
      ],
      rejected_or_ignored_params: ['replay_speed'],
    });

    vi.mocked(api.updateLiveConfig).mockResolvedValue({ success: true });
  });

  afterEach(() => {
    vi.runOnlyPendingTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('hydrates activeProfile/effectiveConfig/warnings/rejections from status', async () => {
    const { result } = renderHook(() => useLiveSimulation());

    await waitFor(() => {
      expect(result.current.activeProfile).toBe('cli_parity');
    });

    expect(result.current.effectiveConfig).toMatchObject({
      mode: 'live',
      config_name: 'survivorship',
      update_interval: 60,
    });
    expect(result.current.normalizationWarnings).toEqual([
      {
        code: 'IGNORED_IN_PARITY',
        field: 'replay_speed',
        message: 'replay_speed ignored in cli_parity/live mode',
      },
    ]);
    expect(result.current.rejectedOrIgnoredParams).toEqual(['replay_speed']);
    expect(result.current.portfolioHistory).toEqual([]);
    expect(result.current.rebalanceEvents).toEqual([]);
  });

  it('hydrates same contract including rejected_or_ignored_params from config_updated websocket event', async () => {
    const { result } = renderHook(() => useLiveSimulation());

    await waitFor(() => {
      expect(wsInstances.length).toBeGreaterThan(0);
    });

    act(() => {
      wsInstances[0].emit({
        type: 'config_updated',
        data: {
          active_profile: 'non_cli_mode',
          effective_config: {
            mode: 'replay',
            config_name: 'multi',
            trading_schedule: '10:00',
            update_interval: 15,
            initial_capital: 250000,
            realism_level: 'advanced',
          },
          normalization_warnings: [
            {
              code: 'COERCED_UPDATE_INTERVAL',
              field: 'update_interval',
              message: 'coerced',
            },
          ],
          rejected_or_ignored_params: ['throttle_interval'],
        },
      });
    });

    await waitFor(() => {
      expect(result.current.activeProfile).toBe('non_cli_mode');
    });

    expect(result.current.effectiveConfig).toMatchObject({
      mode: 'replay',
      config_name: 'multi',
      update_interval: 15,
    });
    expect(result.current.normalizationWarnings).toEqual([
      {
        code: 'COERCED_UPDATE_INTERVAL',
        field: 'update_interval',
        message: 'coerced',
      },
    ]);
    expect(result.current.rejectedOrIgnoredParams).toEqual(['throttle_interval']);
  });

  it('ignores unknown additive fields without breaking state', async () => {
    const { result } = renderHook(() => useLiveSimulation());

    await waitFor(() => {
      expect(wsInstances.length).toBeGreaterThan(0);
    });

    const priorConfig = result.current.effectiveConfig;

    act(() => {
      wsInstances[0].emit({
        type: 'config_updated',
        data: {
          active_profile: 'cli_parity',
          effective_config: {
            mode: 'live',
            config_name: 'survivorship',
            trading_schedule: '09:30',
            update_interval: 60,
            initial_capital: 100000,
            realism_level: 'simple',
          },
          normalization_warnings: [],
          rejected_or_ignored_params: [],
          future_contract_field: { nested: true },
          another_unknown_flag: true,
        },
      });
    });

    await waitFor(() => {
      expect(result.current.activeProfile).toBe('cli_parity');
    });

    expect(result.current.effectiveConfig).toMatchObject({
      mode: 'live',
      config_name: 'survivorship',
      update_interval: 60,
    });
    expect(result.current.normalizationWarnings).toEqual([]);
    expect(result.current.rejectedOrIgnoredParams).toEqual([]);
    expect(result.current.effectiveConfig).not.toBe(priorConfig);
  });

  it('tracks replay history and allocation change events from portfolio updates', async () => {
    const { result } = renderHook(() => useLiveSimulation());

    await waitFor(() => {
      expect(wsInstances.length).toBeGreaterThan(0);
    });

    act(() => {
      wsInstances[0].emit({
        type: 'portfolio_update',
        data: {
          timestamp: '2020-01-02T09:31:00Z',
          equity: 100000,
          cash: 30000,
          market_value: 70000,
          unrealized_pnl: 0,
          realized_pnl: 0,
          total_pnl: 0,
          drawdown: 0,
          peak_equity: 100000,
          n_positions: 2,
          total_exposure: 1,
          positions: { SPY: 0.5, QQQ: 0.2 },
          position_values: { SPY: 50000, QQQ: 20000 },
        },
      });

      wsInstances[0].emit({
        type: 'portfolio_update',
        data: {
          timestamp: '2020-01-02T09:32:00Z',
          equity: 100500,
          cash: 25000,
          market_value: 75500,
          unrealized_pnl: 500,
          realized_pnl: 0,
          total_pnl: 500,
          drawdown: 0,
          peak_equity: 100500,
          n_positions: 2,
          total_exposure: 1,
          positions: { SPY: 0.45, QQQ: 0.3 },
          position_values: { SPY: 45225, QQQ: 30150 },
        },
      });
    });

    await waitFor(() => {
      expect(result.current.portfolioHistory.length).toBe(2);
    });

    expect(result.current.rebalanceEvents.length).toBe(1);
    expect(result.current.rebalanceEvents[0].changedTickers).toEqual(['QQQ', 'SPY']);
  });
});
