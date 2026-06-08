import asyncio
from datetime import datetime, timedelta

import pandas as pd
import pytest

from regime.simulation import market_data
from regime.simulation.market_data import MarketDataEngine


class StubPriceCache:
    def __init__(self) -> None:
        self.updates: list[dict] = []

    async def update_price(self, **kwargs):
        self.updates.append(kwargs)


def test_historical_mode_seeds_latest_prices_into_cache(monkeypatch):
    cache = StubPriceCache()
    engine = MarketDataEngine(mode="historical", tickers=["AAPL"], price_cache=cache, update_interval=60)

    sample = pd.DataFrame(
        {
            "timestamp": [datetime(2024, 1, 1, 9, 30), datetime(2024, 1, 1, 9, 31)],
            "open": [100.0, 101.0],
            "high": [101.0, 102.0],
            "low": [99.0, 100.0],
            "close": [100.5, 101.5],
            "volume": [1000, 1100],
        }
    )

    async def fake_fetch(self, ticker, start_date=None, end_date=None):
        return sample

    monkeypatch.setattr(MarketDataEngine, "_fetch_historical_minute_data", fake_fetch)

    asyncio.run(engine.start())

    assert cache.updates, "historical mode should publish at least one price update"
    latest = cache.updates[-1]
    assert latest["ticker"] == "AAPL"
    assert latest["price"] == pytest.approx(101.5)


def test_replay_mode_uses_replay_speed_for_sleep(monkeypatch):
    cache = StubPriceCache()
    engine = MarketDataEngine(mode="replay", tickers=["AAPL"], price_cache=cache, update_interval=60)
    engine._historical_data = {
        "AAPL": pd.DataFrame(
            {
                "timestamp": [datetime(2024, 1, 1, 9, 30)],
                "open": [100.0],
                "high": [101.0],
                "low": [99.0],
                "close": [100.5],
                "volume": [1000],
            }
        )
    }
    engine._replay_index = {"AAPL": 0}

    sleep_calls: list[float] = []

    async def fake_sleep(seconds: float):
        sleep_calls.append(seconds)
        engine._running = False

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    engine._running = True
    engine.replay_speed = 4.0
    asyncio.run(engine._replay_loop())

    assert sleep_calls, "replay loop should sleep between steps"
    # 60 / 4 would be 15s, but replay mode caps sleep so UI does not appear hung.
    assert sleep_calls[0] == pytest.approx(1.0)


def test_historical_fetch_uses_coarser_interval_for_long_ranges(monkeypatch):
    cache = StubPriceCache()
    engine = MarketDataEngine(mode="historical", tickers=["AAPL"], price_cache=cache)

    class FakeTicker:
        def history(self, **kwargs):
            interval = kwargs["interval"]
            if interval == "1m":
                raise RuntimeError("1m range too long")
            return pd.DataFrame(
                {
                    "Open": [100.0],
                    "High": [101.0],
                    "Low": [99.0],
                    "Close": [100.5],
                    "Volume": [1000],
                },
                index=[datetime(2024, 1, 2, 9, 30)],
            )

    monkeypatch.setattr("regime.simulation.market_data.yf.Ticker", lambda _ticker: FakeTicker())

    df = asyncio.run(engine._fetch_historical_minute_data("AAPL", "2020-01-01", "2024-01-01"))

    assert df is not None
    assert not df.empty
    assert set(["timestamp", "open", "high", "low", "close", "volume"]).issubset(df.columns)


def test_replay_loop_emits_progress_heartbeat_logs(monkeypatch):
    cache = StubPriceCache()
    engine = MarketDataEngine(mode="replay", tickers=["AAPL"], price_cache=cache, update_interval=60)
    rows = 12
    engine._historical_data = {
        "AAPL": pd.DataFrame(
            {
                "timestamp": [datetime(2024, 1, 1, 9, 30) + timedelta(minutes=index) for index in range(rows)],
                "open": [100.0 + (index * 0.1) for index in range(rows)],
                "high": [101.0 + (index * 0.1) for index in range(rows)],
                "low": [99.0 + (index * 0.1) for index in range(rows)],
                "close": [100.5 + (index * 0.1) for index in range(rows)],
                "volume": [1000 + index for index in range(rows)],
            }
        )
    }
    engine._replay_index = {"AAPL": 0}

    info_messages: list[str] = []

    class FakeLogger:
        def info(self, message, *args):
            formatted = message % args if args else message
            info_messages.append(str(formatted))

        def warning(self, message, *args):
            return None

        def error(self, message, *args):
            return None

    async def fake_sleep(_seconds: float):
        if engine._replay_index["AAPL"] >= len(engine._historical_data["AAPL"]):
            engine._running = False

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(market_data, "logger", FakeLogger())

    engine._running = True
    asyncio.run(engine._replay_loop())

    assert any("Replay progress" in message for message in info_messages)
