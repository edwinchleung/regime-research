/**
 * Real-time simulation monitoring page
 */

import { useMemo, useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { Separator } from '@/components/ui/separator';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Activity, RefreshCw, Settings, TrendingDown, Zap } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useLiveSimulation } from '../hooks/useLiveSimulation';
import { ConfigurationModal } from '../components/ConfigurationModal';

export function calculateLiveAllocationShare(positionValue: number, equity: number): number {
  if (equity <= 0) return 0;
  return positionValue / equity;
}

export function formatSimulationClock(timestamp: string): string {
  const isoClockMatch = timestamp.match(/T(\d{2}:\d{2}:\d{2})/);
  if (isoClockMatch) return isoClockMatch[1];

  const parsed = new Date(timestamp);
  if (Number.isNaN(parsed.getTime())) return timestamp;

  return parsed.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  });
}

export default function LiveSimulationPage() {
  const {
    portfolioState,
    status,
    connected,
    error,
    config,
    activeProfile,
    effectiveConfig,
    normalizationWarnings,
    rejectedOrIgnoredParams,
    portfolioHistory,
    rebalanceEvents,
    isInitialLoad,
    forceRebalance,
    getPositions,
    refreshStatus,
  } = useLiveSimulation();

  const [isConfigModalOpen, setIsConfigModalOpen] = useState(false);

  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(value);
  };

  const formatPercent = (value: number) => {
    return `${(value * 100).toFixed(2)}%`;
  };

  const formatPnL = (value: number) => {
    const formatted = formatCurrency(Math.abs(value));
    return value >= 0 ? `+${formatted}` : `-${formatted}`;
  };

  const getPnLColor = (value: number) => {
    return value >= 0 ? 'text-green-600' : 'text-red-600';
  };

  const getDrawdownColor = (drawdown: number) => {
    if (drawdown < 0.05) return 'text-green-600';
    if (drawdown < 0.15) return 'text-yellow-600';
    return 'text-red-600';
  };

  const getTopPositions = () => {
    if (!portfolioState?.position_values) return [];

    return Object.entries(portfolioState.position_values)
      .map(([ticker, value]) => ({
        ticker,
        value,
        percent: calculateLiveAllocationShare(value, portfolioState.equity),
      }))
      .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
      .slice(0, 8);
  };

  const profileLabel = activeProfile === 'non_cli_mode' ? 'Non-CLI Mode' : 'CLI Parity';

  const formatConfigValue = (value: unknown) => {
    if (value === null) return 'null';
    if (typeof value === 'boolean') return value ? 'true' : 'false';
    if (typeof value === 'number') return String(value);
    if (typeof value === 'string') return value;
    return JSON.stringify(value);
  };

  const effectiveConfigEntries = Object.entries(effectiveConfig || {}).sort(([a], [b]) =>
    a.localeCompare(b)
  );

  const replayHistoryChartData = useMemo(
    () =>
      portfolioHistory.map((point) => ({
        ...point,
        time: formatSimulationClock(point.timestamp),
      })),
    [portfolioHistory]
  );

  const hasReplayVisualization = replayHistoryChartData.length > 1;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Live Simulation</h1>
          <p className="text-muted-foreground">
            Real-time portfolio monitoring with HMM regime trading
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setIsConfigModalOpen(true)}
            className="flex items-center gap-2"
          >
            <Settings className="h-4 w-4" />
            Settings
          </Button>

          <Badge variant={connected ? 'default' : 'destructive'} className="flex items-center gap-1">
            <Activity className="h-3 w-3" />
            {connected ? 'Connected' : 'Disconnected'}
          </Badge>

          <Badge variant="secondary" data-testid="profile-badge">
            {profileLabel}
          </Badge>

          {status?.simulation_running && (
            <Badge variant="outline" className="flex items-center gap-1">
              <Zap className="h-3 w-3" />
              Simulation Running
            </Badge>
          )}
        </div>
      </div>

      <Card data-testid="effective-config-card">
        <CardHeader>
          <CardTitle>Effective Configuration</CardTitle>
          <CardDescription>Canonical applied configuration from backend metadata</CardDescription>
        </CardHeader>
        <CardContent>
          {effectiveConfigEntries.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-sm">
              {effectiveConfigEntries.map(([key, value]) => (
                <div key={key} className="flex items-center justify-between border rounded px-3 py-2 gap-3">
                  <span className="text-muted-foreground font-mono">{key}</span>
                  <span className="font-medium" data-testid={`effective-config-${key}`}>
                    {formatConfigValue(value)}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-sm text-muted-foreground">No effective configuration available.</div>
          )}
        </CardContent>
      </Card>

      {normalizationWarnings.length > 0 && (
        <Card className="border-amber-200 bg-amber-50" data-testid="normalization-warnings-panel">
          <CardHeader>
            <CardTitle>Normalization Warnings</CardTitle>
            <CardDescription>Request fields normalized by backend profile rules</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {normalizationWarnings.map((warning) => (
                <div
                  key={`${warning.field}-${warning.code}`}
                  className="rounded border border-amber-200 bg-white px-3 py-2"
                >
                  <div className="text-sm font-medium">{warning.field}</div>
                  <div className="text-xs text-muted-foreground">
                    {warning.code}: {warning.message}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {rejectedOrIgnoredParams.length > 0 && (
        <Card className="border-slate-200" data-testid="rejected-ignored-panel">
          <CardHeader>
            <CardTitle>Rejected or Ignored Parameters</CardTitle>
            <CardDescription>Fields rejected or ignored during request normalization</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-2">
              {rejectedOrIgnoredParams.map((field) => (
                <Badge key={field} variant="outline" data-testid={`rejected-param-${field}`}>
                  {field}
                </Badge>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Error Display */}
      {error && (
        <Card className="border-red-200 bg-red-50">
          <CardContent className="p-4">
            <div className="flex items-center space-x-2 text-red-600">
              <TrendingDown className="h-4 w-4" />
              <span>Connection Error: {error}</span>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Main Portfolio Stats */}
      {isInitialLoad && connected && (
        <Card className="border-blue-200 bg-blue-50">
          <CardContent className="p-4">
            <div className="flex items-center space-x-2 text-blue-600">
              <Activity className="h-4 w-4 animate-pulse" />
              <span>Loading portfolio data...</span>
            </div>
          </CardContent>
        </Card>
      )}

      {portfolioState && !isInitialLoad && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card>
            <CardHeader className="pb-2">
              <CardDescription>Total Equity</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{formatCurrency(portfolioState.equity)}</div>
              <p className="text-xs text-muted-foreground">
                Peak: {formatCurrency(portfolioState.peak_equity)}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Total P&L</CardDescription>
            </CardHeader>
            <CardContent>
              <div className={`text-2xl font-bold ${getPnLColor(portfolioState.total_pnl)}`}>
                {formatPnL(portfolioState.total_pnl)}
              </div>
              <div className="flex justify-between text-xs text-muted-foreground">
                <span>Realized: {formatPnL(portfolioState.realized_pnl)}</span>
                <span>Unrealized: {formatPnL(portfolioState.unrealized_pnl)}</span>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Drawdown</CardDescription>
            </CardHeader>
            <CardContent>
              <div className={`text-2xl font-bold ${getDrawdownColor(portfolioState.drawdown)}`}>
                {formatPercent(portfolioState.drawdown)}
              </div>
              <Progress value={portfolioState.drawdown * 100} className="mt-2" />
            </CardContent>
          </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Exposure</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">
                  {portfolioState.total_exposure.toFixed(2)}x
                </div>
                <p className="text-xs text-muted-foreground">
                  {portfolioState.n_positions} positions
                </p>
              </CardContent>
            </Card>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            <Card className="xl:col-span-2" data-testid="replay-timeline-card">
              <CardHeader>
                <CardTitle>Replay Timeline</CardTitle>
                <CardDescription>
                  Equity and drawdown over replay time, based on incoming simulated market timestamps.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {hasReplayVisualization ? (
                  <ResponsiveContainer width="100%" height={280}>
                    <AreaChart data={replayHistoryChartData}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="time" minTickGap={24} />
                      <YAxis yAxisId="equity" orientation="left" tickFormatter={(value) => `${Math.round(value / 1000)}k`} />
                      <YAxis yAxisId="drawdown" orientation="right" domain={[0, 0.5]} tickFormatter={(value) => `${(value * 100).toFixed(0)}%`} />
                      <Tooltip
                        formatter={(value, name) => {
                          if (typeof value !== 'number') return [String(value), String(name)];
                          if (name === 'Drawdown') return [`${(value * 100).toFixed(2)}%`, String(name)];
                          return [formatCurrency(value), String(name)];
                        }}
                      />
                      <Area
                        yAxisId="equity"
                        type="monotone"
                        dataKey="equity"
                        stroke="#16a34a"
                        fill="#16a34a"
                        fillOpacity={0.2}
                        name="Equity"
                      />
                      <Area
                        yAxisId="drawdown"
                        type="monotone"
                        dataKey="drawdown"
                        stroke="#dc2626"
                        fill="#dc2626"
                        fillOpacity={0.15}
                        name="Drawdown"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="text-sm text-muted-foreground">Replay timeline will appear after at least two portfolio updates.</div>
                )}
              </CardContent>
            </Card>

            <Card data-testid="rebalance-events-card">
              <CardHeader>
                <CardTitle>Allocation Changes</CardTitle>
                <CardDescription>Most recent detected allocation shifts (proxy for rebalance events).</CardDescription>
              </CardHeader>
              <CardContent>
                {rebalanceEvents.length > 0 ? (
                  <div className="space-y-3 max-h-[280px] overflow-y-auto pr-1">
                    {rebalanceEvents.map((event, index) => (
                      <div key={`${event.timestamp}-${index}`} className="rounded border px-3 py-2">
                        <div className="text-xs text-muted-foreground">{event.timestamp.replace('T', ' ').replace('Z', '')}</div>
                        <div className="text-sm font-medium">{event.changedTickers.join(', ')}</div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-sm text-muted-foreground">No allocation-change events detected yet.</div>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}

      <Tabs defaultValue="portfolio" className="space-y-4">
        <div className="flex items-center justify-between">
          <TabsList>
            <TabsTrigger value="portfolio">Portfolio</TabsTrigger>
            <TabsTrigger value="positions">Positions</TabsTrigger>
            <TabsTrigger value="status">System Status</TabsTrigger>
          </TabsList>

          <div className="flex space-x-2">
            <Button variant="outline" onClick={refreshStatus}>
              <RefreshCw className="h-4 w-4 mr-2" />
              Refresh
            </Button>
            <Button onClick={forceRebalance} disabled={!connected || !status?.simulation_running}>
              <Zap className="h-4 w-4 mr-2" />
              Force Rebalance
            </Button>
          </div>
        </div>

        <TabsContent value="portfolio" className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Asset Allocation */}
            <Card>
              <CardHeader>
                <CardTitle>Asset Allocation</CardTitle>
                <CardDescription>Current portfolio breakdown</CardDescription>
              </CardHeader>
              <CardContent>
                {portfolioState ? (
                  <div className="space-y-4">
                    <div className="flex justify-between items-center">
                      <span>Cash</span>
                      <div className="text-right">
                        <div className="font-medium">{formatCurrency(portfolioState.cash)}</div>
                        <div className="text-sm text-muted-foreground">
                          {formatPercent(portfolioState.cash / portfolioState.equity)}
                        </div>
                      </div>
                    </div>
                    <div className="flex justify-between items-center">
                      <span>Invested</span>
                      <div className="text-right">
                        <div className="font-medium">{formatCurrency(portfolioState.market_value)}</div>
                        <div className="text-sm text-muted-foreground">
                          {formatPercent(portfolioState.market_value / portfolioState.equity)}
                        </div>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="text-center py-8 text-muted-foreground">
                    No portfolio data available
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Top Positions */}
            <Card>
              <CardHeader>
                <CardTitle>Top Positions</CardTitle>
                <CardDescription>Largest holdings by market value</CardDescription>
              </CardHeader>
              <CardContent>
                {portfolioState ? (
                  <div className="space-y-3">
                    {getTopPositions().map(({ ticker, value, percent }, index) => (
                      <div key={ticker} className="flex items-center justify-between">
                        <div className="flex items-center space-x-2">
                          <span className="text-sm font-mono text-muted-foreground">
                            #{index + 1}
                          </span>
                          <span className="font-medium">{ticker}</span>
                        </div>
                        <div className="text-right">
                          <div className="font-medium">{formatCurrency(value)}</div>
                          <div className="text-sm text-muted-foreground">
                            {formatPercent(percent)}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-center py-8 text-muted-foreground">
                    No position data available
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="positions" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>All Positions</CardTitle>
              <CardDescription>Complete position breakdown</CardDescription>
            </CardHeader>
            <CardContent>
              <Button onClick={getPositions} className="mb-4">
                Refresh Position Details
              </Button>
              {portfolioState ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b">
                        <th className="text-left p-2">Ticker</th>
                        <th className="text-right p-2">Allocation</th>
                        <th className="text-right p-2">Market Value</th>
                        <th className="text-right p-2">P&L</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(portfolioState.positions)
                        .filter(([, percent]) => Math.abs(percent) > 0.001)
                        .sort(([, a], [, b]) => Math.abs(b) - Math.abs(a))
                        .map(([ticker, percent]) => {
                          const value = portfolioState.position_values[ticker] || 0;
                          return (
                            <tr key={ticker} className="border-b">
                              <td className="p-2 font-medium">{ticker}</td>
                              <td className="p-2 text-right">{formatPercent(percent)}</td>
                              <td className="p-2 text-right">{formatCurrency(value)}</td>
                              <td className="p-2 text-right">
                                {/* P&L calculation would need entry prices */}
                                <span className="text-muted-foreground">-</span>
                              </td>
                            </tr>
                          );
                        })}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="text-center py-8 text-muted-foreground">
                  No position data available
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="status" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>System Status</CardTitle>
              <CardDescription>Real-time simulation engine status</CardDescription>
            </CardHeader>
            <CardContent>
              {status ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <div className="text-sm font-medium">Simulation Status</div>
                      <div className={`text-lg ${status.simulation_running ? 'text-green-600' : 'text-gray-500'}`}>
                        {status.simulation_running ? 'Running' : 'Stopped'}
                      </div>
                    </div>
                    <div>
                      <div className="text-sm font-medium">Connection Status</div>
                      <div className={`text-lg ${connected ? 'text-green-600' : 'text-red-600'}`}>
                        {connected ? 'Connected' : 'Disconnected'}
                      </div>
                    </div>
                  </div>

                  <Separator />

                  <div>
                    <div className="text-sm font-medium mb-2">Cache Statistics</div>
                    <div className="space-y-2 text-sm">
                      <div className="flex justify-between">
                        <span>Total Tickers:</span>
                        <span>{status.cache_stats?.total_tickers ?? 0}</span>
                      </div>
                      <div className="flex justify-between">
                        <span>Total Bars:</span>
                        <span>{(status.cache_stats?.total_bars ?? 0).toLocaleString()}</span>
                      </div>
                      <div className="flex justify-between">
                        <span>History Per Ticker:</span>
                        <span>{status.cache_stats?.max_history_per_ticker ?? 0}</span>
                      </div>
                    </div>
                  </div>

                  {portfolioState && (
                    <>
                      <Separator />
                      <div>
                        <div className="text-sm font-medium mb-2">Last Update</div>
                        <div className="text-sm text-muted-foreground">
                          {new Date(portfolioState.timestamp).toLocaleString()}
                        </div>
                      </div>
                    </>
                  )}
                </div>
              ) : (
                <div className="text-center py-8 text-muted-foreground">
                  No status data available
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {/* Configuration Modal */}
      <ConfigurationModal
        isOpen={isConfigModalOpen}
        onClose={() => setIsConfigModalOpen(false)}
        currentConfig={{
          ...config,
          profile: activeProfile,
          mode: typeof effectiveConfig.mode === 'string' ? effectiveConfig.mode : config.mode,
          config_name:
            typeof effectiveConfig.config_name === 'string' ? effectiveConfig.config_name : config.config_name,
          trading_schedule:
            typeof effectiveConfig.trading_schedule === 'string'
              ? effectiveConfig.trading_schedule
              : config.trading_schedule,
          update_interval:
            typeof effectiveConfig.update_interval === 'number'
              ? effectiveConfig.update_interval
              : config.update_interval,
          initial_capital:
            typeof effectiveConfig.initial_capital === 'number'
              ? effectiveConfig.initial_capital
              : config.initial_capital,
          realism_level:
            typeof effectiveConfig.realism_level === 'string'
              ? effectiveConfig.realism_level
              : config.realism_level,
          backtest_start:
            typeof effectiveConfig.backtest_start === 'string' || effectiveConfig.backtest_start === null
              ? (effectiveConfig.backtest_start as string | null)
              : null,
          backtest_end:
            typeof effectiveConfig.backtest_end === 'string' || effectiveConfig.backtest_end === null
              ? (effectiveConfig.backtest_end as string | null)
              : null,
          replay_speed:
            typeof effectiveConfig.replay_speed === 'number' || effectiveConfig.replay_speed === null
              ? (effectiveConfig.replay_speed as number | null)
              : null,
        }}
      />
    </div>
  );
}