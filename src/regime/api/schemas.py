"""Pydantic request/response models for the dashboard API."""

from __future__ import annotations
from pydantic import BaseModel
from typing import Optional


# --- Config ---
# Note: DataConfig uses asset_groups (List[AssetGroup]) — too complex for a flat form.
class AssetGroupSchema(BaseModel):
    name: str = "US Equities & ETFs"
    tickers: list[str] = []
    start_date: str = "2012-01-01"
    end_date: str = "2026-03-15"
    benchmark: str = "SPY"

class DataConfigSchema(BaseModel):
    asset_groups: list[AssetGroupSchema] = []
    freq: str = "1d"

class HMMConfigSchema(BaseModel):
    n_states: int = 3
    covariance_type: str = "full"
    n_iter: int = 200
    n_restarts: int = 10
    confidence_threshold: float = 0.65

class WalkForwardConfigSchema(BaseModel):
    train_window: int = 1008
    test_window: int = 126
    embargo_days: int = 5
    step_size: int = 63
    min_train_samples: int = 504

class EvalConfigSchema(BaseModel):
    transaction_cost_bps: float = 5.0
    slippage_bps: float = 3.0
    risk_free_rate: float = 0.04
    trading_days_per_year: int = 252
    min_regime_duration: int = 3

class MasterConfigRequest(BaseModel):
    data: DataConfigSchema = DataConfigSchema()
    hmm: HMMConfigSchema = HMMConfigSchema()
    walk_forward: WalkForwardConfigSchema = WalkForwardConfigSchema()
    evaluation: EvalConfigSchema = EvalConfigSchema()


# --- Real-Time Simulation ---
class SimulationControlRequest(BaseModel):
    """Request for simulation control actions."""
    action: str  # force_rebalance, get_positions, etc.
    params: Optional[dict] = None


class SimulationState(BaseModel):
    """Real-time simulation state."""
    timestamp: str
    equity: float
    cash: float
    market_value: float
    unrealized_pnl: float
    realized_pnl: float
    total_pnl: float
    drawdown: float
    peak_equity: float
    n_positions: int
    total_exposure: float
    positions: dict[str, float]
    position_values: dict[str, float]


# --- Simulation ---
class SimulationRunResponse(BaseModel):
    sim_id: str

class SimulationStatusResponse(BaseModel):
    sim_id: str
    status: str  # "running" | "complete" | "error"
    result: Optional[dict] = None
    error: Optional[str] = None


# --- Portfolio ---
class PortfolioMetrics(BaseModel):
    sharpe: float = 0.0
    sortino: float = 0.0
    calmar: float = 0.0
    annual_return: float = 0.0
    max_drawdown: float = 0.0

class DailyPnlEntry(BaseModel):
    date: str
    equity: float
    n_orders: int = 0
    n_active: int = 0
    total_exposure: float = 0.0

class PortfolioResponse(BaseModel):
    equity: float = 0.0
    peak_equity: float = 0.0
    cash: float = 0.0
    drawdown_pct: float = 0.0
    total_trades: int = 0
    last_run: Optional[str] = None
    kill_switch_active: bool = False
    positions: dict[str, float] = {}
    shares: dict[str, float] = {}
    entry_prices: dict[str, float] = {}
    daily_pnl: list[DailyPnlEntry] = []
    metrics: PortfolioMetrics = PortfolioMetrics()


# --- Regime ---
class RegimeDataPoint(BaseModel):
    date: str
    online_state: int
    online_label: str
    online_favorable: bool
    online_prob_state_0: float
    online_prob_state_1: float
    online_prob_state_2: float

class RegimeResponse(BaseModel):
    ticker: str
    data: list[RegimeDataPoint]


# --- Trades ---
class OrderEntry(BaseModel):
    ticker: str
    action: str
    current_position: float
    target_position: float
    delta: float
    dollar_amount: float
    estimated_cost_bps: float

class TradeLogEntry(BaseModel):
    timestamp: str
    mode: str = "paper"
    orders: list[OrderEntry]

class TradesResponse(BaseModel):
    kill_switch_active: bool = False
    total_trades: int = 0
    logs: list[TradeLogEntry] = []
