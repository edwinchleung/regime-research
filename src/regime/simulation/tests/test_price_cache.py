"""
Tests for PriceCache.
"""

import asyncio

from regime.simulation.price_cache import PriceCache


def test_price_cache_basic() -> None:
    """Test basic price cache operations."""

    async def _run() -> None:
        cache = PriceCache(max_history=10)

        await cache.update_price("AAPL", 150.0, volume=1000)

        price = await cache.get_price("AAPL")
        assert price == 150.0

        prices = await cache.get_latest_prices()
        assert prices == {"AAPL": 150.0}

    asyncio.run(_run())


def test_price_cache_history() -> None:
    """Test price history storage."""

    async def _run() -> None:
        cache = PriceCache(max_history=5)

        for i in range(10):
            await cache.update_price(
                "AAPL",
                100.0 + i,
                volume=1000 * i,
                ohlc={"open": 100.0 + i, "high": 101.0 + i, "low": 99.0 + i},
            )

        df = await cache.get_bars("AAPL")

        assert len(df) == 5
        assert df["close"].iloc[-1] == 109.0

    asyncio.run(_run())


def test_price_cache_multiple_tickers() -> None:
    """Test cache with multiple tickers."""

    async def _run() -> None:
        cache = PriceCache()

        tickers = ["AAPL", "MSFT", "GOOGL"]
        for ticker in tickers:
            await cache.update_price(ticker, 100.0)

        prices = await cache.get_latest_prices()
        assert len(prices) == 3
        assert all(ticker in prices for ticker in tickers)

        ticker_list = await cache.get_tickers()
        assert set(ticker_list) == set(tickers)

    asyncio.run(_run())


def test_price_cache_stale_detection() -> None:
    """Test stale data detection."""

    async def _run() -> None:
        cache = PriceCache()

        await cache.update_price("AAPL", 150.0)

        is_stale = await cache.is_stale("AAPL", max_age_seconds=10)
        assert not is_stale

        is_stale = await cache.is_stale("MSFT", max_age_seconds=10)
        assert is_stale

    asyncio.run(_run())


def test_price_cache_clear() -> None:
    """Test cache clearing."""

    async def _run() -> None:
        cache = PriceCache()

        await cache.update_price("AAPL", 150.0)
        await cache.update_price("MSFT", 250.0)

        await cache.clear_ticker("AAPL")
        prices = await cache.get_latest_prices()
        assert "AAPL" not in prices
        assert "MSFT" in prices

        await cache.clear_all()
        prices = await cache.get_latest_prices()
        assert len(prices) == 0

    asyncio.run(_run())


def test_price_cache_stats() -> None:
    """Test cache statistics."""

    async def _run() -> None:
        cache = PriceCache(max_history=100)

        for i in range(5):
            await cache.update_price(f"TICKER{i}", 100.0 + i)

        stats = await cache.get_cache_stats()
        assert stats["total_tickers"] == 5
        assert stats["total_bars"] == 5
        assert stats["max_history_per_ticker"] == 100

    asyncio.run(_run())
