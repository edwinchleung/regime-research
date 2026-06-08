import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import LiveSimulationPage from '@/pages/LiveSimulationPage';

vi.mock('@/components/ConfigurationModal', () => ({
  ConfigurationModal: () => null,
}));

vi.mock('@/hooks/useLiveSimulation', () => ({
  useLiveSimulation: vi.fn(),
}));

const { useLiveSimulation } = await import('@/hooks/useLiveSimulation');

describe('LiveSimulationPage', () => {
  it('renders profile badge from activeProfile', () => {
    vi.mocked(useLiveSimulation).mockReturnValue({
      portfolioState: null,
      status: null,
      connected: true,
      error: null,
      config: {
        mode: 'live',
        config_name: 'survivorship',
        trading_schedule: '09:30',
        update_interval: 60,
        initial_capital: 100000,
        realism_level: 'simple',
      },
      activeProfile: 'cli_parity',
      effectiveConfig: {},
      normalizationWarnings: [],
      rejectedOrIgnoredParams: [],
      portfolioHistory: [],
      rebalanceEvents: [],
      isInitialLoad: false,
      forceRebalance: vi.fn(),
      getPositions: vi.fn(),
      refreshStatus: vi.fn(),
      updateSimulationConfig: vi.fn(),
    });

    render(<LiveSimulationPage />);

    expect(screen.getByTestId('profile-badge')).toHaveTextContent('CLI Parity');
  });

  it('shows effective config summary from backend payload', () => {
    vi.mocked(useLiveSimulation).mockReturnValue({
      portfolioState: null,
      status: null,
      connected: true,
      error: null,
      config: {
        mode: 'live',
        config_name: 'survivorship',
        trading_schedule: '09:30',
        update_interval: 60,
        initial_capital: 100000,
        realism_level: 'simple',
      },
      activeProfile: 'non_cli_mode',
      effectiveConfig: {
        mode: 'replay',
        config_name: 'multi',
        update_interval: 15,
      },
      normalizationWarnings: [],
      rejectedOrIgnoredParams: [],
      portfolioHistory: [],
      rebalanceEvents: [],
      isInitialLoad: false,
      forceRebalance: vi.fn(),
      getPositions: vi.fn(),
      refreshStatus: vi.fn(),
      updateSimulationConfig: vi.fn(),
    });

    render(<LiveSimulationPage />);

    expect(screen.getByTestId('effective-config-card')).toBeInTheDocument();
    expect(screen.getByTestId('effective-config-mode')).toHaveTextContent('replay');
    expect(screen.getByTestId('effective-config-config_name')).toHaveTextContent('multi');
    expect(screen.getByTestId('effective-config-update_interval')).toHaveTextContent('15');
  });

  it('renders normalization warnings panel when present', () => {
    vi.mocked(useLiveSimulation).mockReturnValue({
      portfolioState: null,
      status: null,
      connected: true,
      error: null,
      config: {
        mode: 'live',
        config_name: 'survivorship',
        trading_schedule: '09:30',
        update_interval: 60,
        initial_capital: 100000,
        realism_level: 'simple',
      },
      activeProfile: 'cli_parity',
      effectiveConfig: {},
      normalizationWarnings: [
        {
          code: 'IGNORED_IN_PARITY',
          field: 'replay_speed',
          message: 'replay_speed ignored in cli_parity/live mode',
        },
      ],
      rejectedOrIgnoredParams: [],
      portfolioHistory: [],
      rebalanceEvents: [],
      isInitialLoad: false,
      forceRebalance: vi.fn(),
      getPositions: vi.fn(),
      refreshStatus: vi.fn(),
      updateSimulationConfig: vi.fn(),
    });

    render(<LiveSimulationPage />);

    expect(screen.getByTestId('normalization-warnings-panel')).toBeInTheDocument();
    expect(screen.getByText('replay_speed')).toBeInTheDocument();
    expect(screen.getByText(/IGNORED_IN_PARITY: replay_speed ignored in cli_parity\/live mode/)).toBeInTheDocument();
  });

  it('renders rejected_or_ignored_params diagnostics when present', () => {
    vi.mocked(useLiveSimulation).mockReturnValue({
      portfolioState: null,
      status: null,
      connected: true,
      error: null,
      config: {
        mode: 'live',
        config_name: 'survivorship',
        trading_schedule: '09:30',
        update_interval: 60,
        initial_capital: 100000,
        realism_level: 'simple',
      },
      activeProfile: 'cli_parity',
      effectiveConfig: {},
      normalizationWarnings: [],
      rejectedOrIgnoredParams: ['replay_speed', 'throttle_interval'],
      portfolioHistory: [],
      rebalanceEvents: [],
      isInitialLoad: false,
      forceRebalance: vi.fn(),
      getPositions: vi.fn(),
      refreshStatus: vi.fn(),
      updateSimulationConfig: vi.fn(),
    });

    render(<LiveSimulationPage />);

    expect(screen.getByTestId('rejected-ignored-panel')).toBeInTheDocument();
    expect(screen.getByTestId('rejected-param-replay_speed')).toHaveTextContent('replay_speed');
    expect(screen.getByTestId('rejected-param-throttle_interval')).toHaveTextContent('throttle_interval');
  });

  it('shows top position percent as live allocation share of equity', () => {
    vi.mocked(useLiveSimulation).mockReturnValue({
      portfolioState: {
        timestamp: '2026-03-26T00:00:00Z',
        equity: 100000,
        cash: 50000,
        market_value: 50000,
        unrealized_pnl: 0,
        realized_pnl: 0,
        total_pnl: 0,
        drawdown: 0,
        peak_equity: 100000,
        n_positions: 2,
        total_exposure: 0.7,
        positions: {
          SPY: 0.6,
          MSFT: 0.1,
        },
        position_values: {
          SPY: 30000,
          MSFT: 20000,
        },
      },
      status: {
        simulation_running: true,
        cache_stats: {},
      },
      connected: true,
      error: null,
      config: {
        mode: 'replay',
        config_name: 'survivorship',
        trading_schedule: '09:30',
        update_interval: 60,
        initial_capital: 100000,
        realism_level: 'simple',
      },
      activeProfile: 'non_cli_mode',
      effectiveConfig: {},
      normalizationWarnings: [],
      rejectedOrIgnoredParams: [],
      portfolioHistory: [],
      rebalanceEvents: [],
      isInitialLoad: false,
      forceRebalance: vi.fn(),
      getPositions: vi.fn(),
      refreshStatus: vi.fn(),
      updateSimulationConfig: vi.fn(),
    });

    render(<LiveSimulationPage />);

    expect(screen.getByText('SPY')).toBeInTheDocument();
    expect(screen.getByText('$30,000')).toBeInTheDocument();
    expect(screen.getByText('30.00%')).toBeInTheDocument();
  });
});
