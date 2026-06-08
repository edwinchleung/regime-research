export interface SimulationMetrics {
  portfolio_sharpe: number;
  portfolio_sortino: number;
  portfolio_annual_return: number;
  portfolio_annual_vol: number;
  portfolio_max_drawdown: number;
  portfolio_calmar: number;
  raw_sharpe: number;
  bnh_sharpe: number;
  n_assets: number;
  alpha_scores: Record<string, number>;
}

export interface Position {
  position: number;
  raw_prob: number;
  vol_scalar: number;
  latest_state: number;
  state_label: string;
  state_is_favorable: boolean;
  realized_vol: number;
  momentum_score: number;
  alpha_score: number;
}

export interface EquityCurvePoint {
  date: string;
  portfolio: number;
  binary: number;
  bnh: number;
}

export interface DrawdownPoint {
  date: string;
  drawdown: number;
}

export interface SimulationResult {
  metrics: SimulationMetrics;
  positions: Record<string, Position> | null;
  equity_curve: EquityCurvePoint[];
  drawdown_series: DrawdownPoint[];
}

export interface PortfolioData {
  equity: number;
  peak_equity: number;
  cash: number;
  drawdown_pct: number;
  total_trades: number;
  last_run: string | null;
  kill_switch_active: boolean;
  positions: Record<string, number>;
  shares: Record<string, number>;
  entry_prices: Record<string, number>;
  daily_pnl: { date: string; equity: number; n_orders: number; n_active: number; total_exposure: number }[];
  metrics: { sharpe: number; sortino: number; calmar: number; annual_return: number; max_drawdown: number };
}

export interface RegimeDataPoint {
  date: string;
  online_state: number;
  online_label: string;
  online_favorable: boolean;
  online_prob_state_0: number;
  online_prob_state_1: number;
  online_prob_state_2: number;
}

export interface OrderEntry {
  ticker: string;
  action: string;
  current_position: number;
  target_position: number;
  delta: number;
  dollar_amount: number;
  estimated_cost_bps: number;
}

export interface TradeLog {
  timestamp: string;
  mode: string;
  orders: OrderEntry[];
}

export interface TradesData {
  kill_switch_active: boolean;
  total_trades: number;
  logs: TradeLog[];
}

export interface WsProgressEvent {
  type: "progress" | "stage_complete" | "complete" | "error" | "ping";
  ticker?: string;
  stage?: string;
  pct?: number;
  elapsed_s?: number;
  message?: string;
  metrics?: SimulationMetrics;
  positions?: Record<string, Position> | null;
  equity_curve?: EquityCurvePoint[];
  drawdown_series?: DrawdownPoint[];
}
