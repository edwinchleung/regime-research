"""Async simulation runner — wraps existing pipeline into asyncio task with progress events."""

from __future__ import annotations

import asyncio
import time
import uuid
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Dict
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import partial

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

MAX_CONCURRENT = 5
EVICT_AFTER_S = 1800
MAX_WORKERS = None  # None = use all available CPU cores


@dataclass
class SimulationState:
    sim_id: str
    status: str = "running"  # "running" | "complete" | "error"
    progress_queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    result: Optional[Dict] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)


_simulations: Dict[str, SimulationState] = {}


def get_simulation(sim_id: str) -> Optional[SimulationState]:
    return _simulations.get(sim_id)


def _evict_old():
    now = time.time()
    to_remove = [
        sid for sid, s in _simulations.items()
        if s.status != "running" and (now - s.created_at) > EVICT_AFTER_S
    ]
    for sid in to_remove:
        del _simulations[sid]


async def start_simulation(config_dict: dict) -> SimulationState:
    _evict_old()
    running = sum(1 for s in _simulations.values() if s.status == "running")
    if running >= MAX_CONCURRENT:
        oldest = min(
            (s for s in _simulations.values() if s.status != "running"),
            key=lambda s: s.created_at,
            default=None,
        )
        if oldest:
            del _simulations[oldest.sim_id]

    sim_id = uuid.uuid4().hex[:12]
    state = SimulationState(sim_id=sim_id)
    _simulations[sim_id] = state
    asyncio.create_task(_run_simulation(state, config_dict))
    return state


async def _run_simulation(state: SimulationState, config_dict: dict):
    try:
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, _run_sync, state, config_dict, loop)
        state.result = result
        state.status = "complete"
        await state.progress_queue.put({"type": "complete", **result})
    except Exception as e:
        logger.exception("Simulation %s failed", state.sim_id)
        state.error = str(e)
        state.status = "error"
        await state.progress_queue.put({"type": "error", "message": str(e)})


def _emit(state: SimulationState, event: dict, loop: asyncio.AbstractEventLoop = None):
    if loop is not None:
        loop.call_soon_threadsafe(state.progress_queue.put_nowait, event)
    else:
        state.progress_queue.put_nowait(event)


def _process_single_ticker(ticker: str, ohlcv_df: pd.DataFrame, config, output_dir: Path) -> Optional[Dict]:
    """Process a single ticker's WFO in parallel."""
    from regime.core.features import FeatureEngineer
    from regime.core.walk_forward import WalkForwardEngine
    from regime.core.classifier import HMMRegimeClassifier
    import pickle as _pickle
    import json as _json

    try:
        fe = FeatureEngineer(config.features)
        wfe = WalkForwardEngine(config)

        features = fe.compute_all_features(ohlcv_df)
        log_returns = np.log(ohlcv_df["Close"] / ohlcv_df["Close"].shift(1)).dropna()
        log_returns = log_returns.reindex(features.index).dropna()
        features = features.reindex(log_returns.index)

        oos_states, oos_probs, oos_favorable, folds = wfe.run(
            features, log_returns, ticker=ticker, online_mode=True
        )

        # Save results to disk for paper trading phase
        asset_dir = output_dir / ticker.replace("=", "_").replace("^", "_")
        asset_dir.mkdir(parents=True, exist_ok=True)

        # Save OOS predictions CSV
        oos_output = pd.DataFrame({
            "date": oos_states.index.strftime("%Y-%m-%d"),
            "viterbi_state": oos_states.values,
            "viterbi_label": ["State_" + str(s) for s in oos_states.values],
        })
        for col in oos_probs.columns:
            oos_output[f"online_{col}"] = oos_probs[col].reindex(oos_states.index).values
        oos_output.to_csv(asset_dir / "oos_regime_predictions.csv", index=False)

        # Save fold data
        fold_records = []
        for fold in folds:
            fold_records.append({
                "test_start": str(fold.test_start),
                "test_end": str(fold.test_end),
                "train_favorable_regimes": [int(s) for s in fold.train_favorable_regimes],
            })
        with open(asset_dir / "online_folds.json", "w") as f:
            _json.dump(fold_records, f, indent=2)

        # Save trained HMM model for live deployment (pickle required by HMM library)
        try:
            deploy_classifier = HMMRegimeClassifier(config)
            feature_cols = [c for c in features.columns if c != "log_returns"]
            train_data = features[feature_cols].dropna().iloc[-config.walk_forward.train_window:]
            deploy_result = deploy_classifier.fit(train_data)

            model_save = {
                "hmm_model": deploy_classifier.model,
                "scaler": deploy_classifier.scaler,
                "feature_names": deploy_classifier.feature_names,
                "n_states": config.hmm.n_states,
                "favorable_regimes": [int(s) for s in folds[-1].train_favorable_regimes] if folds else [0],
            }
            with open(asset_dir / "hmm_model.pkl", "wb") as f:
                _pickle.dump(model_save, f)
        except Exception as e:
            logger.warning("Model save failed for %s: %s", ticker, e)

        return {
            "ticker": ticker,
            "log_returns": log_returns,
            "oos_probs": oos_probs,
            "folds": folds,
            "oos_states": oos_states,
        }
    except Exception as e:
        logger.warning("WFO failed for %s: %s", ticker, e)
        return None


def _run_sync(state: SimulationState, config_dict: dict, loop: asyncio.AbstractEventLoop = None) -> dict:
    from regime.config import config_survivorship_adjusted
    from regime.utils.data import fetch_all_data
    from regime.portfolio import PortfolioConstructor, PortfolioConfig

    base = config_survivorship_adjusted()
    if config_dict:
        if "data" in config_dict:
            data_cfg = config_dict["data"]
            if "asset_groups" in data_cfg:
                from regime.config import AssetGroup, DataConfig
                groups = []
                for g in data_cfg["asset_groups"]:
                    groups.append(AssetGroup(
                        name=g.get("name", "Custom"),
                        tickers=g.get("tickers", []),
                        start_date=g.get("start_date", "2012-01-01"),
                        end_date=g.get("end_date", "2026-03-15"),
                        benchmark=g.get("benchmark", "SPY"),
                    ))
                base.data = DataConfig(asset_groups=groups)
            if "freq" in data_cfg:
                base.data.freq = data_cfg["freq"]
        for section_name, section_obj in [("hmm", base.hmm), ("walk_forward", base.walk_forward), ("evaluation", base.evaluation)]:
            if section_name in config_dict:
                for k, v in config_dict[section_name].items():
                    if hasattr(section_obj, k):
                        setattr(section_obj, k, v)
    config = base

    _emit(state, {"type": "progress", "ticker": "", "stage": "fetching_data", "pct": 0}, loop)

    all_tickers = config.data.all_tickers
    ohlcv_data = fetch_all_data(config)

    port_returns = {}
    port_probs = {}
    port_folds = {}
    port_states = {}

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    # Filter valid tickers
    valid_tickers = [(ticker, ohlcv_data[ticker]) for ticker in all_tickers
                     if ticker in ohlcv_data and ohlcv_data[ticker] is not None]

    total = len(valid_tickers)
    if total == 0:
        raise RuntimeError("No valid assets to process")

    # Parallel processing with ProcessPoolExecutor
    completed = 0
    successful = 0
    failed = 0
    process_func = partial(_process_single_ticker, config=config, output_dir=output_dir)

    logger.info(f"Starting parallel WFO for {total} assets using {MAX_WORKERS or 'all'} workers")

    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
        # Submit all tasks
        future_to_ticker = {
            executor.submit(process_func, ticker, df): ticker
            for ticker, df in valid_tickers
        }

        # Process results as they complete
        for future in as_completed(future_to_ticker):
            ticker = future_to_ticker[future]
            completed += 1
            pct = int((completed / total) * 80)

            try:
                result = future.result()
                if result:
                    port_returns[result["ticker"]] = result["log_returns"]
                    port_probs[result["ticker"]] = result["oos_probs"]
                    port_folds[result["ticker"]] = result["folds"]
                    port_states[result["ticker"]] = result["oos_states"]
                    successful += 1
                    _emit(state, {
                        "type": "progress",
                        "ticker": ticker,
                        "stage": "walk_forward",
                        "pct": pct,
                        "completed": completed,
                        "total": total,
                        "successful": successful,
                        "failed": failed,
                        "status": "success"
                    }, loop)
                else:
                    failed += 1
                    _emit(state, {
                        "type": "progress",
                        "ticker": ticker,
                        "stage": "walk_forward",
                        "pct": pct,
                        "completed": completed,
                        "total": total,
                        "successful": successful,
                        "failed": failed,
                        "status": "failed"
                    }, loop)
            except Exception as e:
                failed += 1
                logger.warning("Failed to process result for %s: %s", ticker, e)
                _emit(state, {
                    "type": "progress",
                    "ticker": ticker,
                    "stage": "walk_forward",
                    "pct": pct,
                    "completed": completed,
                    "total": total,
                    "successful": successful,
                    "failed": failed,
                    "status": "error",
                    "error": str(e)
                }, loop)

    if not port_returns:
        raise RuntimeError("No assets completed WFO successfully")

    logger.info(f"WFO complete: {successful} successful, {failed} failed out of {total} assets")

    _emit(state, {"type": "stage_complete", "stage": "walk_forward", "elapsed_s": 0}, loop)
    _emit(state, {"type": "progress", "ticker": "", "stage": "portfolio_construction", "pct": 85}, loop)

    pcfg = PortfolioConfig()
    pc = PortfolioConstructor(config, pcfg)
    port_results = pc.construct(
        returns=port_returns,
        state_probs=port_probs,
        folds_per_asset=port_folds,
        states=port_states,
        features={},
    )

    metrics = port_results["metrics"]
    port_ret = port_results["portfolio_returns"]
    binary_ret = port_results["binary_returns"]
    bnh_ret = port_results["bnh_returns"]

    common_idx = port_ret.index.intersection(binary_ret.index).intersection(bnh_ret.index)
    equity_curve = []
    cum_port = 1.0
    cum_binary = 1.0
    cum_bnh = 1.0
    for dt in sorted(common_idx):
        cum_port *= (1 + port_ret[dt])
        cum_binary *= (1 + binary_ret[dt])
        cum_bnh *= (1 + bnh_ret[dt])
        equity_curve.append({
            "date": str(dt.date()) if hasattr(dt, "date") else str(dt),
            "portfolio": round(cum_port, 6),
            "binary": round(cum_binary, 6),
            "bnh": round(cum_bnh, 6),
        })

    cum_series = (1 + port_ret).cumprod()
    running_max = cum_series.cummax()
    dd = (cum_series - running_max) / running_max
    drawdown_series = [
        {"date": str(dt.date()) if hasattr(dt, "date") else str(dt), "drawdown": round(float(v), 6)}
        for dt, v in dd.items()
    ]

    _emit(state, {"type": "stage_complete", "stage": "portfolio_construction", "elapsed_s": 0}, loop)

    positions = None
    try:
        _emit(state, {"type": "progress", "ticker": "", "stage": "paper_trade", "pct": 90}, loop)

        from regime.trading.signals import compute_daily_signals, load_trained_models
        from regime.trading.orders import generate_orders
        from regime.trading.execution import execute_paper
        from regime.trading.state import TradingState

        output_dir = Path("output")
        models = load_trained_models(output_dir, list(port_returns.keys()))
        trading_state = TradingState.load(output_dir / "trading_state.json")

        signals = compute_daily_signals(config, models, pcfg, trading_state)
        orders = generate_orders(signals, trading_state, config)
        execute_paper(orders, trading_state)

        trading_state.save(output_dir / "trading_state.json")

        alpha_scores = metrics.get("alpha_scores", {})
        positions = {}
        if signals:
            for ticker, sig in signals.items():
                state_label = "Unknown"
                csv_path = output_dir / ticker / "oos_regime_predictions.csv"
                if csv_path.exists():
                    try:
                        pred_df = pd.read_csv(csv_path)
                        state_idx = sig.get("latest_state", 0)
                        match = pred_df[pred_df["viterbi_state"] == state_idx]
                        if not match.empty:
                            state_label = str(match.iloc[-1].get("viterbi_label", "Unknown"))
                    except Exception:
                        pass

                positions[ticker] = {
                    "position": sig.get("position", 0),
                    "raw_prob": sig.get("raw_prob", 0),
                    "vol_scalar": sig.get("vol_scalar", 1.0),
                    "latest_state": sig.get("latest_state", 0),
                    "state_label": state_label,
                    "state_is_favorable": sig.get("state_is_favorable", False),
                    "realized_vol": sig.get("realized_vol", 0),
                    "momentum_score": sig.get("momentum_score", 0),
                    "alpha_score": alpha_scores.get(ticker, 0),
                }

        _emit(state, {"type": "stage_complete", "stage": "paper_trade", "elapsed_s": 0}, loop)
    except Exception as e:
        logger.warning("Phase 2 (paper trade) failed: %s", e)
        positions = None

    return {
        "metrics": metrics,
        "positions": positions,
        "equity_curve": equity_curve,
        "drawdown_series": drawdown_series,
    }
