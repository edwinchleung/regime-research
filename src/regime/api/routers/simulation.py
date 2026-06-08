"""POST /api/simulation/run, GET /api/simulation/{id}."""

from fastapi import APIRouter, HTTPException
from regime.api.schemas import SimulationRunResponse, SimulationStatusResponse
from regime.api.runner import start_simulation, get_simulation
from regime.api.routers.config import get_current_config_dict

router = APIRouter(prefix="/api/simulation", tags=["simulation"])


@router.post("/run", response_model=SimulationRunResponse)
async def run_simulation():
    config_dict = get_current_config_dict()
    state = await start_simulation(config_dict)
    return SimulationRunResponse(sim_id=state.sim_id)


@router.get("/load-from-disk", response_model=SimulationStatusResponse)
async def load_simulation_from_disk():
    """Load simulation results from CLI-generated portfolio_backtest.csv"""
    from pathlib import Path
    import pandas as pd
    import numpy as np
    
    output_dir = Path("output")
    csv_path = output_dir / "portfolio_backtest.csv"
    
    if not csv_path.exists():
        raise HTTPException(
            status_code=404, 
            detail="No portfolio_backtest.csv found. Run 'regime-pipeline' first."
        )
    
    try:
        # Load the CSV
        df = pd.read_csv(csv_path, index_col=0, parse_dates=True)
        
        # Calculate metrics
        port_returns = df["portfolio"].values
        binary_returns = df["binary_filter"].values
        bnh_returns = df["buy_and_hold"].values
        
        def calc_metrics(returns):
            if len(returns) < 2:
                return {"sharpe": 0, "sortino": 0, "annual_return": 0, "annual_vol": 0, "max_drawdown": 0, "calmar": 0}
            
            mean_ret = np.mean(returns)
            std_ret = np.std(returns, ddof=1)
            downside = returns[returns < 0]
            downside_std = np.std(downside, ddof=1) if len(downside) > 1 else std_ret
            
            sharpe = (mean_ret / std_ret * np.sqrt(252)) if std_ret > 0 else 0
            sortino = (mean_ret / downside_std * np.sqrt(252)) if downside_std > 0 else 0
            annual_return = mean_ret * 252
            annual_vol = std_ret * np.sqrt(252)
            
            # Calculate max drawdown
            cumulative = (1 + pd.Series(returns)).cumprod()
            running_max = cumulative.expanding().max()
            drawdown = (cumulative - running_max) / running_max
            max_dd = drawdown.min()
            
            calmar = (annual_return / abs(max_dd)) if max_dd != 0 else 0
            
            return {
                "sharpe": float(sharpe),
                "sortino": float(sortino),
                "annual_return": float(annual_return),
                "annual_vol": float(annual_vol),
                "max_drawdown": float(max_dd),
                "calmar": float(calmar)
            }
        
        port_metrics = calc_metrics(port_returns)
        raw_metrics = calc_metrics(binary_returns)
        bnh_metrics = calc_metrics(bnh_returns)
        
        # Build equity curve
        equity_curve = []
        for idx, row in df.iterrows():
            equity_curve.append({
                "date": idx.strftime("%Y-%m-%d") if hasattr(idx, 'strftime') else str(idx),
                "portfolio": float(row["portfolio_cumulative"]),
                "binary": float(row["binary_cumulative"]),
                "bnh": float(row["bnh_cumulative"])
            })
        
        # Calculate drawdown series
        port_cumulative = df["portfolio_cumulative"].values
        running_max = pd.Series(port_cumulative).expanding().max().values
        drawdowns = (port_cumulative - running_max) / running_max
        
        drawdown_series = []
        for idx, dd in zip(df.index, drawdowns):
            drawdown_series.append({
                "date": idx.strftime("%Y-%m-%d") if hasattr(idx, 'strftime') else str(idx),
                "drawdown": float(dd)
            })
        
        # Count assets (approximate from output directory)
        n_assets = len([d for d in output_dir.iterdir() if d.is_dir()])
        
        result = {
            "metrics": {
                "portfolio_sharpe": port_metrics["sharpe"],
                "portfolio_sortino": port_metrics["sortino"],
                "portfolio_annual_return": port_metrics["annual_return"],
                "portfolio_annual_vol": port_metrics["annual_vol"],
                "portfolio_max_drawdown": port_metrics["max_drawdown"],
                "portfolio_calmar": port_metrics["calmar"],
                "raw_sharpe": raw_metrics["sharpe"],
                "bnh_sharpe": bnh_metrics["sharpe"],
                "n_assets": n_assets,
                "alpha_scores": {}
            },
            "positions": None,  # Not available from CSV
            "equity_curve": equity_curve,
            "drawdown_series": drawdown_series
        }
        
        return SimulationStatusResponse(
            sim_id="disk-load",
            status="complete",
            result=result,
            error=None
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load results: {str(e)}")


@router.get("/{sim_id}", response_model=SimulationStatusResponse)
async def get_simulation_status(sim_id: str):
    state = get_simulation(sim_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return SimulationStatusResponse(
        sim_id=state.sim_id,
        status=state.status,
        result=state.result,
        error=state.error,
    )
