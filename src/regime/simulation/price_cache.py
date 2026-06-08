"""
Thread-safe price cache for real-time market data storage.
"""

import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd


@dataclass
class PriceBar:
    """Single minute price bar."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int


class PriceCache:
    """
    Thread-safe cache for storing latest prices and recent price history.

    Maintains a sliding window of recent price bars for each ticker,
    providing fast access for portfolio calculations and technical indicators.
    """

    def __init__(self, max_history: int = 1000):
        """
        Initialize price cache.

        Args:
            max_history: Maximum number of bars to keep per ticker
        """
        self._prices: Dict[str, float] = {}  # Latest close price per ticker
        self._bars: Dict[str, deque] = {}  # Recent bars per ticker
        self._last_update: Dict[str, datetime] = {}  # Last update time per ticker
        self._max_history = max_history
        self._lock = asyncio.Lock()

    async def update_price(
        self,
        ticker: str,
        price: float,
        volume: int = 0,
        timestamp: Optional[datetime] = None,
        ohlc: Optional[Dict[str, float]] = None,
    ) -> None:
        """
        Update price for a ticker.

        Args:
            ticker: Ticker symbol
            price: Current/close price
            volume: Trading volume
            timestamp: Price timestamp (defaults to now)
            ohlc: Optional dict with 'open', 'high', 'low' keys
        """
        async with self._lock:
            if timestamp is None:
                timestamp = datetime.now()

            self._prices[ticker] = price
            self._last_update[ticker] = timestamp

            # Create price bar
            if ohlc:
                bar = PriceBar(
                    timestamp=timestamp,
                    open=ohlc.get("open", price),
                    high=ohlc.get("high", price),
                    low=ohlc.get("low", price),
                    close=price,
                    volume=volume,
                )
            else:
                bar = PriceBar(
                    timestamp=timestamp,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    volume=volume,
                )

            # Add to history
            if ticker not in self._bars:
                self._bars[ticker] = deque(maxlen=self._max_history)

            self._bars[ticker].append(bar)

    async def get_latest_prices(self) -> Dict[str, float]:
        """Get latest prices for all tickers."""
        async with self._lock:
            return self._prices.copy()

    async def get_price(self, ticker: str) -> Optional[float]:
        """Get latest price for a specific ticker."""
        async with self._lock:
            return self._prices.get(ticker)

    async def get_bars(self, ticker: str, lookback: int = None) -> pd.DataFrame:
        """
        Get recent price bars for a ticker as DataFrame.

        Args:
            ticker: Ticker symbol
            lookback: Number of bars to return (None for all)

        Returns:
            DataFrame with columns: timestamp, open, high, low, close, volume
        """
        async with self._lock:
            if ticker not in self._bars:
                return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

            bars = list(self._bars[ticker])
            if lookback:
                bars = bars[-lookback:]

            if not bars:
                return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

            data = []
            for bar in bars:
                data.append({
                    "timestamp": bar.timestamp,
                    "open": bar.open,
                    "high": bar.high,
                    "low": bar.low,
                    "close": bar.close,
                    "volume": bar.volume,
                })

            return pd.DataFrame(data)

    async def get_last_update(self, ticker: str) -> Optional[datetime]:
        """Get timestamp of last update for a ticker."""
        async with self._lock:
            return self._last_update.get(ticker)

    async def is_stale(self, ticker: str, max_age_seconds: int = 300) -> bool:
        """
        Check if ticker data is stale.

        Args:
            ticker: Ticker symbol
            max_age_seconds: Maximum age in seconds before considering stale

        Returns:
            True if data is older than max_age_seconds or missing
        """
        last_update = await self.get_last_update(ticker)
        if last_update is None:
            return True

        age = (datetime.now() - last_update).total_seconds()
        return age > max_age_seconds

    async def get_tickers(self) -> List[str]:
        """Get list of all tickers in cache."""
        async with self._lock:
            return list(self._prices.keys())

    async def clear_ticker(self, ticker: str) -> None:
        """Remove all data for a ticker."""
        async with self._lock:
            self._prices.pop(ticker, None)
            self._bars.pop(ticker, None)
            self._last_update.pop(ticker, None)

    async def clear_all(self) -> None:
        """Clear all cached data."""
        async with self._lock:
            self._prices.clear()
            self._bars.clear()
            self._last_update.clear()

    async def get_cache_stats(self) -> Dict[str, int]:
        """Get cache statistics."""
        async with self._lock:
            return {
                "total_tickers": len(self._prices),
                "total_bars": sum(len(bars) for bars in self._bars.values()),
                "max_history_per_ticker": self._max_history,
            }
