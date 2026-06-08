"""GET /api/assets/{ticker}/prices, GET /api/assets/{ticker}/regime."""

import asyncio
import time
from pathlib import Path
from fastapi import APIRouter, HTTPException
import pandas as pd

router = APIRouter(prefix="/api/assets", tags=["assets"])

_price_cache: dict = {}
_CACHE_TTL = 60


@router.get("/{ticker}/prices")
async def get_prices(ticker: str):
    ticker = ticker.upper()
    now = time.time()

    if ticker in _price_cache:
        cached_at, data = _price_cache[ticker]
        if now - cached_at < _CACHE_TTL:
            return data

    from regime.utils.data import fetch_ohlcv
    loop = asyncio.get_event_loop()
    df = await loop.run_in_executor(None, lambda: fetch_ohlcv(ticker, start="2024-01-01", end="2026-12-31"))
    if df is None or df.empty:
        raise HTTPException(status_code=404, detail=f"No price data for {ticker}")

    records = []
    for dt, row in df.iterrows():
        records.append({
            "date": str(dt.date()) if hasattr(dt, "date") else str(dt),
            "open": round(float(row.get("Open", 0)), 2),
            "high": round(float(row.get("High", 0)), 2),
            "low": round(float(row.get("Low", 0)), 2),
            "close": round(float(row.get("Close", 0)), 2),
            "volume": int(row.get("Volume", 0)),
        })

    result = {"ticker": ticker, "data": records}
    _price_cache[ticker] = (now, result)
    return result


@router.get("/{ticker}/regime")
async def get_regime(ticker: str):
    ticker = ticker.upper()
    csv_path = Path("output") / ticker / "oos_regime_predictions.csv"
    if not csv_path.exists():
        raise HTTPException(status_code=404, detail=f"No regime data for {ticker}")

    loop = asyncio.get_event_loop()
    df = await loop.run_in_executor(None, lambda: pd.read_csv(csv_path).tail(504))

    label_map = {}
    if "viterbi_state" in df.columns and "viterbi_label" in df.columns:
        for _, row in df.drop_duplicates("viterbi_state").iterrows():
            label_map[int(row["viterbi_state"])] = row["viterbi_label"]

    data = []
    for _, row in df.iterrows():
        online_state = int(row.get("online_state", 0))
        online_label = label_map.get(online_state, "Unknown")

        prob_cols = {
            "online_prob_state_0": float(row.get("online_prob_state_0", 0)),
            "online_prob_state_1": float(row.get("online_prob_state_1", 0)),
            "online_prob_state_2": float(row.get("online_prob_state_2", 0)),
        }

        data.append({
            "date": str(row.get("date", "")),
            "online_state": online_state,
            "online_label": online_label,
            "online_favorable": bool(row.get("online_favorable", False)),
            **prob_cols,
        })

    return {"ticker": ticker, "data": data}
