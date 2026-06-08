import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { ConfigurationModal } from '@/components/ConfigurationModal';
import { api } from '@/lib/api';

vi.mock('@/lib/api', () => ({
  api: {
    updateLiveConfig: vi.fn(),
  },
}));

vi.mock('@/components/ui/select', () => {
  type WithChildren = { children?: ReactNode };
  type SelectItemProps = { value: string; children?: ReactNode };
  type SelectProps = {
    value: string;
    onValueChange: (value: string) => void;
    disabled?: boolean;
    children?: ReactNode;
  };

  const SelectTrigger = ({ children }: WithChildren) => <>{children}</>;
  const SelectValue = () => null;
  const SelectContent = ({ children }: WithChildren) => <>{children}</>;
  const SelectItem = ({ value, children }: SelectItemProps) => <option value={value}>{children}</option>;

  const Select = ({ value, onValueChange, disabled, children }: SelectProps) => {
    const childArray = Array.isArray(children) ? children : [children];
    const trigger = childArray[0] as { props?: { 'aria-label'?: string } } | undefined;
    const content = childArray[1] as { props?: { children?: ReactNode } } | undefined;
    const options = content?.props?.children;
    const ariaLabel = trigger?.props?.['aria-label'] || 'select';

    return (
      <select aria-label={ariaLabel} value={value} disabled={disabled} onChange={(e) => onValueChange(e.target.value)}>
        {options}
      </select>
    );
  };

  return { Select, SelectTrigger, SelectValue, SelectContent, SelectItem };
});

describe('ConfigurationModal', () => {
  const onClose = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.updateLiveConfig).mockResolvedValue({ success: true });
  });

  it('locks non-parity inputs in cli_parity', () => {
    render(
      <ConfigurationModal
        isOpen
        onClose={onClose}
        currentConfig={{ profile: 'cli_parity', mode: 'live', config_name: 'survivorship', trading_schedule: '09:30' }}
      />
    );

    expect(screen.getByTestId('parity-lock-text')).toBeInTheDocument();
    expect(screen.getByLabelText('Asset Universe')).toBeDisabled();
    expect(screen.getByLabelText('Trading Mode')).toBeDisabled();
    expect(screen.getByLabelText('Realism Level')).toBeDisabled();
  });

  it('enables advanced fields only after selecting non_cli_mode', async () => {
    render(
      <ConfigurationModal
        isOpen
        onClose={onClose}
        currentConfig={{ profile: 'cli_parity', mode: 'historical', config_name: 'survivorship', trading_schedule: '09:30' }}
      />
    );

    expect(screen.queryByTestId('historical-settings')).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Execution Profile'), { target: { value: 'non_cli_mode' } });

    await waitFor(() => {
      expect(screen.getByTestId('non-cli-warning-text')).toBeInTheDocument();
    });

    expect(screen.getByLabelText('Asset Universe')).toBeEnabled();
    expect(screen.getByLabelText('Trading Mode')).toBeEnabled();
    expect(screen.getByLabelText('Realism Level')).toBeEnabled();
    expect(screen.getByTestId('historical-settings')).toBeInTheDocument();
  });

  it('keeps user-selected profile across parent re-renders while open', async () => {
    const { rerender } = render(
      <ConfigurationModal
        isOpen
        onClose={onClose}
        currentConfig={{ profile: 'cli_parity', mode: 'live', config_name: 'survivorship', trading_schedule: '09:30' }}
      />
    );

    fireEvent.change(screen.getByLabelText('Execution Profile'), { target: { value: 'non_cli_mode' } });

    await waitFor(() => {
      expect(screen.getByTestId('non-cli-warning-text')).toBeInTheDocument();
    });

    rerender(
      <ConfigurationModal
        isOpen
        onClose={onClose}
        currentConfig={{ profile: 'cli_parity', mode: 'live', config_name: 'survivorship', trading_schedule: '09:30' }}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: 'Apply Changes' }));

    await waitFor(() => {
      expect(api.updateLiveConfig).toHaveBeenCalledTimes(1);
    });

    expect(api.updateLiveConfig).toHaveBeenCalledWith(
      expect.objectContaining({
        profile: 'non_cli_mode',
      })
    );
  });

  it('submits through api helper with profile field', async () => {
    render(
      <ConfigurationModal
        isOpen
        onClose={onClose}
        currentConfig={{ profile: 'cli_parity', mode: 'live', config_name: 'survivorship', trading_schedule: '09:30' }}
      />
    );

    fireEvent.change(screen.getByLabelText('Execution Profile'), { target: { value: 'non_cli_mode' } });
    fireEvent.change(screen.getByLabelText('Trading Mode'), { target: { value: 'replay' } });
    fireEvent.change(screen.getByLabelText('Asset Universe'), { target: { value: 'multi' } });
    fireEvent.change(screen.getByLabelText('Realism Level'), { target: { value: 'advanced' } });

    await waitFor(() => {
      expect(screen.getByTestId('historical-settings')).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('Start Date'), { target: { value: '2021-01-01' } });
    fireEvent.change(screen.getByLabelText('End Date'), { target: { value: '2021-12-31' } });
    fireEvent.change(screen.getByLabelText('Replay Speed (1.0 = real-time)'), { target: { value: '2.5' } });

    fireEvent.click(screen.getByRole('button', { name: 'Apply Changes' }));

    await waitFor(() => {
      expect(api.updateLiveConfig).toHaveBeenCalledTimes(1);
    });

    expect(api.updateLiveConfig).toHaveBeenCalledWith(
      expect.objectContaining({
        profile: 'non_cli_mode',
        mode: 'replay',
        config_name: 'multi',
        realism_level: 'advanced',
        backtest_start: '2021-01-01',
        backtest_end: '2021-12-31',
        replay_speed: 2.5,
      })
    );
  });
});
