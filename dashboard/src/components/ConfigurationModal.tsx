/**
 * Configuration Modal for Live Simulation Settings
 */

import { useState, useEffect, useRef } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { X } from 'lucide-react';
import { api } from '@/lib/api';

interface ConfigurationModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentConfig: {
    profile?: 'cli_parity' | 'non_cli_mode';
    mode?: string;
    config_name?: string;
    trading_schedule?: string;
    update_interval?: number;
    initial_capital?: number;
    realism_level?: string;
    backtest_start?: string | null;
    backtest_end?: string | null;
    replay_speed?: number | null;
  };
}

export function ConfigurationModal({ isOpen, onClose, currentConfig }: ConfigurationModalProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  // Form state
  const [profile, setProfile] = useState<'cli_parity' | 'non_cli_mode'>(currentConfig.profile || 'cli_parity');
  const [configName, setConfigName] = useState(currentConfig.config_name || 'survivorship');
  const [mode, setMode] = useState(currentConfig.mode || 'live');
  const [tradingSchedule, setTradingSchedule] = useState(currentConfig.trading_schedule || '09:30');
  const [updateInterval, setUpdateInterval] = useState(String(currentConfig.update_interval ?? 60));
  const [initialCapital, setInitialCapital] = useState(String(currentConfig.initial_capital ?? 100000));
  const [realismLevel, setRealismLevel] = useState(currentConfig.realism_level || 'simple');

  // Historical mode fields
  const [backtestStart, setBacktestStart] = useState(currentConfig.backtest_start || '2020-01-01');
  const [backtestEnd, setBacktestEnd] = useState(currentConfig.backtest_end || '2024-01-01');
  const [replaySpeed, setReplaySpeed] = useState(String(currentConfig.replay_speed ?? 1.0));
  const wasOpenRef = useRef(false);

  useEffect(() => {
    // Only hydrate from parent config when modal transitions from closed -> open.
    // This preserves in-progress form edits while live status updates re-render the page.
    if (!isOpen || wasOpenRef.current) {
      return;
    }

    setProfile(currentConfig.profile || 'cli_parity');
    setConfigName(currentConfig.config_name || 'survivorship');
    setMode(currentConfig.mode || 'live');
    setTradingSchedule(currentConfig.trading_schedule || '09:30');
    setUpdateInterval(String(currentConfig.update_interval ?? 60));
    setInitialCapital(String(currentConfig.initial_capital ?? 100000));
    setRealismLevel(currentConfig.realism_level || 'simple');
    setBacktestStart(currentConfig.backtest_start || '2020-01-01');
    setBacktestEnd(currentConfig.backtest_end || '2024-01-01');
    setReplaySpeed(String(currentConfig.replay_speed ?? 1.0));
  }, [isOpen, currentConfig]);

  useEffect(() => {
    wasOpenRef.current = isOpen;
  }, [isOpen]);

  // Reset modal state when opened
  useEffect(() => {
    if (isOpen) {
      setError(null);
      setSuccess(false);
      setLoading(false);
    }
  }, [isOpen]);

  const isCliParity = profile === 'cli_parity';
  const supportsAdvancedFields = profile === 'non_cli_mode';

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setSuccess(false);

    try {
      const payload: Record<string, unknown> = {
        profile,
        mode: isCliParity ? 'live' : mode,
        config_name: isCliParity ? 'survivorship' : configName,
        trading_schedule: tradingSchedule,
        update_interval: Number.parseInt(updateInterval, 10),
        initial_capital: Number.parseFloat(initialCapital),
        realism_level: isCliParity ? 'simple' : realismLevel,
      };

      if (supportsAdvancedFields && (mode === 'historical' || mode === 'replay')) {
        payload.backtest_start = backtestStart;
        payload.backtest_end = backtestEnd;
        if (mode === 'replay') {
          payload.replay_speed = Number.parseFloat(replaySpeed);
        }
      }

      const result = await api.updateLiveConfig(payload);

      if ((result as { success?: boolean }).success) {
        setSuccess(true);
        setTimeout(() => {
          onClose();
        }, 1500);
      } else {
        setError('Failed to update configuration');
      }
    } catch {
      setError('Network error: Failed to update configuration');
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <Card className="w-full max-w-2xl max-h-[90vh] overflow-y-auto">
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>Simulation Configuration</CardTitle>
            <CardDescription>Update simulation parameters</CardDescription>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose}>
            <X className="h-4 w-4" />
          </Button>
        </CardHeader>

        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-6">
            {/* Execution Profile */}
            <div className="space-y-2">
              <label className="text-sm font-medium" htmlFor="profile-selector">Execution Profile</label>
              <Select
                value={profile}
                onValueChange={(value) => {
                  if (value === 'cli_parity' || value === 'non_cli_mode') {
                    setProfile(value);
                  }
                }}
              >
                <SelectTrigger id="profile-selector" aria-label="Execution Profile">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="cli_parity">CLI Parity</SelectItem>
                  <SelectItem value="non_cli_mode">Non-CLI Mode</SelectItem>
                </SelectContent>
              </Select>
              {isCliParity ? (
                <p className="text-xs text-muted-foreground" data-testid="parity-lock-text">
                  CLI Parity is active. Non-parity controls are locked to match CLI behavior.
                </p>
              ) : (
                <p className="text-xs text-amber-700" data-testid="non-cli-warning-text">
                  Non-CLI mode may diverge from CLI defaults. Advanced controls are enabled.
                </p>
              )}
            </div>

            {/* Asset Universe */}
            <div className="space-y-2">
              <label className="text-sm font-medium">Asset Universe</label>
              <Select
                value={configName}
                onValueChange={(value) => {
                  if (value !== null) {
                    setConfigName(value);
                  }
                }}
                disabled={isCliParity}
              >
                <SelectTrigger aria-label="Asset Universe" disabled={isCliParity}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="multi">Multi-Asset (38 stocks)</SelectItem>
                  <SelectItem value="survivorship">Survivorship Adjusted (50 stocks)</SelectItem>
                  <SelectItem value="equities">Equities Only</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {/* Trading Mode */}
            <div className="space-y-2">
              <label className="text-sm font-medium">Trading Mode</label>
              <Select
                value={mode}
                onValueChange={(value) => {
                  if (value !== null) {
                    setMode(value);
                  }
                }}
                disabled={isCliParity}
              >
                <SelectTrigger aria-label="Trading Mode" disabled={isCliParity}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="live">Live (Real-time prices)</SelectItem>
                  <SelectItem value="historical">Historical (Backtest)</SelectItem>
                  <SelectItem value="replay">Replay (Historical at speed)</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {/* Schedule & Timing */}
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="trading-schedule">Trading Time (ET)</label>
                <Input
                  id="trading-schedule"
                  type="text"
                  value={tradingSchedule}
                  onChange={(e) => setTradingSchedule(e.target.value)}
                  placeholder="09:30"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="update-interval">Update Interval (sec)</label>
                <Input
                  id="update-interval"
                  type="number"
                  value={updateInterval}
                  onChange={(e) => setUpdateInterval(e.target.value)}
                  min="1"
                />
              </div>
            </div>

            {/* Capital & Risk */}
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="initial-capital">Initial Capital ($)</label>
                <Input
                  id="initial-capital"
                  type="number"
                  value={initialCapital}
                  onChange={(e) => setInitialCapital(e.target.value)}
                  min="1000"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">Realism Level</label>
                <Select
                  value={realismLevel}
                  onValueChange={(value) => {
                    if (value !== null) {
                      setRealismLevel(value);
                    }
                  }}
                  disabled={isCliParity}
                >
                  <SelectTrigger aria-label="Realism Level" disabled={isCliParity}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="simple">Simple</SelectItem>
                    <SelectItem value="basic">Basic</SelectItem>
                    <SelectItem value="advanced">Advanced</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            {/* Historical/Replay Settings */}
            {supportsAdvancedFields && (mode === 'historical' || mode === 'replay') && (
              <div className="space-y-4 p-4 bg-muted rounded-lg" data-testid="historical-settings">
                <h3 className="text-sm font-medium">Historical Settings</h3>
                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-2">
                    <label className="text-sm" htmlFor="backtest-start">Start Date</label>
                    <Input
                      id="backtest-start"
                      type="date"
                      value={backtestStart}
                      onChange={(e) => setBacktestStart(e.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-sm" htmlFor="backtest-end">End Date</label>
                    <Input
                      id="backtest-end"
                      type="date"
                      value={backtestEnd}
                      onChange={(e) => setBacktestEnd(e.target.value)}
                    />
                  </div>
                </div>
                {mode === 'replay' && (
                  <div className="space-y-2">
                    <label className="text-sm" htmlFor="replay-speed">Replay Speed (1.0 = real-time)</label>
                    <Input
                      id="replay-speed"
                      type="number"
                      value={replaySpeed}
                      onChange={(e) => setReplaySpeed(e.target.value)}
                      min="0.1"
                      max="100"
                      step="0.1"
                    />
                  </div>
                )}
              </div>
            )}

            {/* Error/Success Messages */}
            {error && (
              <div className="p-3 bg-red-50 border border-red-200 rounded text-red-600 text-sm">
                {error}
              </div>
            )}
            {success && (
              <div className="p-3 bg-green-50 border border-green-200 rounded text-green-600 text-sm">
                Configuration updated successfully!
              </div>
            )}

            {/* Actions */}
            <div className="flex justify-end space-x-2">
              <Button type="button" variant="outline" onClick={onClose} disabled={loading}>
                Cancel
              </Button>
              <Button type="submit" disabled={loading}>
                {loading ? 'Applying...' : 'Apply Changes'}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
