/**
 * Hook for real-time simulation WebSocket connection
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';

const MAX_REPLAY_HISTORY_POINTS = 600;
const MAX_REBALANCE_EVENTS = 100;
const POSITION_CHANGE_THRESHOLD = 0.0005;

export interface PortfolioState {
  timestamp: string;
  equity: number;
  cash: number;
  market_value: number;
  unrealized_pnl: number;
  realized_pnl: number;
  total_pnl: number;
  drawdown: number;
  peak_equity: number;
  n_positions: number;
  total_exposure: number;
  positions: Record<string, number>;
  position_values: Record<string, number>;
}

export interface NormalizationWarning {
  code: string;
  field: string;
  message: string;
}

export interface AllocationChangeEvent {
  timestamp: string;
  changedTickers: string[];
}

export interface ReplayHistoryPoint {
  timestamp: string;
  equity: number;
  drawdown: number;
  n_positions: number;
  total_exposure: number;
  cash: number;
}

export interface SimulationStatus {
  status?: string;
  simulation_running: boolean;
  active_profile?: 'cli_parity' | 'non_cli_mode';
  effective_config?: Record<string, unknown>;
  normalization_warnings?: NormalizationWarning[];
  rejected_or_ignored_params?: string[];
  cache_stats: {
    total_tickers?: number;
    total_bars?: number;
    max_history_per_ticker?: number;
  };
}

interface LiveConfig {
  mode: string;
  config_name: string;
  trading_schedule: string;
  update_interval: number;
  initial_capital: number;
  realism_level: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function toNormalizationWarnings(value: unknown): NormalizationWarning[] {
  if (!Array.isArray(value)) return [];

  return value
    .filter((item) => isRecord(item))
    .map((item) => ({
      code: typeof item.code === 'string' ? item.code : 'UNKNOWN',
      field: typeof item.field === 'string' ? item.field : 'unknown',
      message: typeof item.message === 'string' ? item.message : '',
    }));
}

function toStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === 'string');
}

function normalizePositions(value: unknown): Record<string, number> {
  if (!isRecord(value)) return {};

  const positions: Record<string, number> = {};
  for (const [ticker, position] of Object.entries(value)) {
    if (typeof position === 'number' && Number.isFinite(position)) {
      positions[ticker] = position;
    }
  }
  return positions;
}

function changedTickersFromPositions(
  previousPositions: Record<string, number>,
  nextPositions: Record<string, number>
): string[] {
  const tickers = new Set([...Object.keys(previousPositions), ...Object.keys(nextPositions)]);

  return Array.from(tickers)
    .filter((ticker) => {
      const previous = previousPositions[ticker] ?? 0;
      const next = nextPositions[ticker] ?? 0;
      return Math.abs(next - previous) > POSITION_CHANGE_THRESHOLD;
    })
    .sort();
}

export function useLiveSimulation() {
  const [portfolioState, setPortfolioState] = useState<PortfolioState | null>(null);
  const [status, setStatus] = useState<SimulationStatus | null>(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isInitialLoad, setIsInitialLoad] = useState(true);
  const [config, setConfig] = useState<LiveConfig>({
    mode: 'live',
    config_name: 'survivorship',
    trading_schedule: '09:30',
    update_interval: 60,
    initial_capital: 100000,
    realism_level: 'simple',
  });
  const [activeProfile, setActiveProfile] = useState<'cli_parity' | 'non_cli_mode'>('cli_parity');
  const [effectiveConfig, setEffectiveConfig] = useState<Record<string, unknown>>({ ...config });
  const [normalizationWarnings, setNormalizationWarnings] = useState<NormalizationWarning[]>([]);
  const [rejectedOrIgnoredParams, setRejectedOrIgnoredParams] = useState<string[]>([]);
  const [portfolioHistory, setPortfolioHistory] = useState<ReplayHistoryPoint[]>([]);
  const [rebalanceEvents, setRebalanceEvents] = useState<AllocationChangeEvent[]>([]);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reconnectRef = useRef<() => void>(() => undefined);
  const isTearingDownRef = useRef(false);

  const hydrateCanonicalMetadata = useCallback((payload: unknown) => {
    if (!isRecord(payload)) return;

    const nextActiveProfile = payload.active_profile;
    if (nextActiveProfile === 'cli_parity' || nextActiveProfile === 'non_cli_mode') {
      setActiveProfile(nextActiveProfile);
    }

    const nextEffectiveConfig = payload.effective_config;
    if (isRecord(nextEffectiveConfig)) {
      setEffectiveConfig(nextEffectiveConfig);
      setConfig((prevConfig) => ({
        ...prevConfig,
        mode: typeof nextEffectiveConfig.mode === 'string' ? nextEffectiveConfig.mode : prevConfig.mode,
        config_name:
          typeof nextEffectiveConfig.config_name === 'string'
            ? nextEffectiveConfig.config_name
            : prevConfig.config_name,
        trading_schedule:
          typeof nextEffectiveConfig.trading_schedule === 'string'
            ? nextEffectiveConfig.trading_schedule
            : prevConfig.trading_schedule,
        update_interval:
          typeof nextEffectiveConfig.update_interval === 'number'
            ? nextEffectiveConfig.update_interval
            : prevConfig.update_interval,
        initial_capital:
          typeof nextEffectiveConfig.initial_capital === 'number'
            ? nextEffectiveConfig.initial_capital
            : prevConfig.initial_capital,
        realism_level:
          typeof nextEffectiveConfig.realism_level === 'string'
            ? nextEffectiveConfig.realism_level
            : prevConfig.realism_level,
      }));
    }

    setNormalizationWarnings(toNormalizationWarnings(payload.normalization_warnings));
    setRejectedOrIgnoredParams(toStringArray(payload.rejected_or_ignored_params));
  }, []);

  const hydrateStatus = useCallback((payload: unknown) => {
    if (!isRecord(payload)) return;

    const cacheStats = isRecord(payload.cache_stats)
      ? {
          total_tickers:
            typeof payload.cache_stats.total_tickers === 'number'
              ? payload.cache_stats.total_tickers
              : undefined,
          total_bars:
            typeof payload.cache_stats.total_bars === 'number' ? payload.cache_stats.total_bars : undefined,
          max_history_per_ticker:
            typeof payload.cache_stats.max_history_per_ticker === 'number'
              ? payload.cache_stats.max_history_per_ticker
              : undefined,
        }
      : {};

    setStatus((prevStatus) => {
      const simulationRunning =
        typeof payload.simulation_running === 'boolean'
          ? payload.simulation_running
          : prevStatus?.simulation_running ?? false;

      return {
        status: typeof payload.status === 'string' ? payload.status : undefined,
        simulation_running: simulationRunning,
        active_profile: payload.active_profile === 'non_cli_mode' ? 'non_cli_mode' : 'cli_parity',
        effective_config: isRecord(payload.effective_config) ? payload.effective_config : undefined,
        normalization_warnings: toNormalizationWarnings(payload.normalization_warnings),
        rejected_or_ignored_params: toStringArray(payload.rejected_or_ignored_params),
        cache_stats: cacheStats,
      };
    });

    hydrateCanonicalMetadata(payload);
  }, [hydrateCanonicalMetadata]);

  const fetchStatus = useCallback(async () => {
    try {
      const statusResponse = await api.getLiveStatus();
      hydrateStatus(statusResponse);
    } catch (err) {
      console.error('Error fetching simulation status:', err);
    }
  }, [hydrateStatus]);

  const connect = useCallback(() => {
    if (isTearingDownRef.current) {
      return;
    }

    try {
      const ws = new WebSocket('ws://localhost:8001/api/simulation/ws');

      ws.onopen = () => {
        if (isTearingDownRef.current) {
          return;
        }

        console.log('WebSocket connected');
        setConnected(true);
        setError(null);

        setTimeout(() => {
          void fetchStatus();
        }, 0);
        ws.send(JSON.stringify({ type: 'get_status' }));
      };

      ws.onmessage = (event) => {
        if (isTearingDownRef.current) {
          return;
        }

        try {
          const message = JSON.parse(event.data);

          switch (message.type) {
            case 'portfolio_update':
              if (message.data && message.data.equity > 0) {
                const nextPortfolioState = message.data as PortfolioState;

                setPortfolioState((previousPortfolioState) => {
                  const previousPositions = normalizePositions(previousPortfolioState?.positions);
                  const nextPositions = normalizePositions(nextPortfolioState.positions);
                  const changedTickers = changedTickersFromPositions(previousPositions, nextPositions);

                  if (changedTickers.length > 0) {
                    const nextEvent: AllocationChangeEvent = {
                      timestamp: nextPortfolioState.timestamp,
                      changedTickers,
                    };
                    setRebalanceEvents((previous) => [nextEvent, ...previous].slice(0, MAX_REBALANCE_EVENTS));
                  }

                  return nextPortfolioState;
                });

                const nextHistoryPoint: ReplayHistoryPoint = {
                  timestamp: nextPortfolioState.timestamp,
                  equity: nextPortfolioState.equity,
                  drawdown: nextPortfolioState.drawdown,
                  n_positions: nextPortfolioState.n_positions,
                  total_exposure: nextPortfolioState.total_exposure,
                  cash: nextPortfolioState.cash,
                };

                setPortfolioHistory((previous) => {
                  const last = previous[previous.length - 1];
                  if (last && last.timestamp === nextHistoryPoint.timestamp) {
                    return [...previous.slice(0, -1), nextHistoryPoint];
                  }
                  return [...previous, nextHistoryPoint].slice(-MAX_REPLAY_HISTORY_POINTS);
                });

                setIsInitialLoad(false);
              }
              break;

            case 'status':
              hydrateStatus(message.data);
              break;

            case 'config_updated':
              console.log('Configuration updated:', message.data);
              hydrateCanonicalMetadata(message.data);
              if (ws.readyState === WebSocket.OPEN) {
                ws.send(JSON.stringify({ type: 'get_status' }));
              }
              break;

            case 'pong':
              break;

            default:
              console.log('Unknown message type:', message.type);
          }
        } catch (err) {
          console.error('Error parsing message:', err);
        }
      };

      ws.onerror = (event) => {
        if (isTearingDownRef.current) {
          return;
        }

        console.error('WebSocket error:', event);
        setError('WebSocket connection error');
      };

      ws.onclose = () => {
        if (isTearingDownRef.current) {
          return;
        }

        console.log('WebSocket disconnected');
        setConnected(false);

        reconnectTimeoutRef.current = setTimeout(() => {
          if (isTearingDownRef.current) {
            return;
          }

          console.log('Attempting to reconnect...');
          reconnectRef.current();
        }, 3000);
      };

      wsRef.current = ws;
    } catch (err) {
      console.error('Error creating WebSocket:', err);
      setError('Failed to create WebSocket connection');
    }
  }, [fetchStatus, hydrateCanonicalMetadata, hydrateStatus]);

  useEffect(() => {
    reconnectRef.current = connect;
  }, [connect]);

  useEffect(() => {
    isTearingDownRef.current = false;

    const connectTimeout = setTimeout(() => {
      reconnectRef.current();
    }, 0);

    return () => {
      isTearingDownRef.current = true;
      clearTimeout(connectTimeout);
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [connect]);

  useEffect(() => {
    if (!connected || !wsRef.current) return;

    const interval = setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: 'ping' }));
      }
    }, 30000);

    return () => clearInterval(interval);
  }, [connected]);

  const forceRebalance = () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'force_rebalance' }));
    }
  };

  const getPositions = () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'get_positions' }));
    }
  };

  const refreshStatus = () => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'get_status' }));
    }
    void fetchStatus();
  };

  const updateSimulationConfig = async (payload: Record<string, unknown>) => {
    const response = await api.updateLiveConfig(payload);
    hydrateCanonicalMetadata(response);
    return response;
  };

  return {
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
    updateSimulationConfig,
  };
}
