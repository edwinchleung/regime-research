"""
Market data engine for fetching real-time and historical price data.
"""

import asyncio
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import yfinance as yf

from ..utils.logging import get_logger
from .price_cache import PriceCache

logger = get_logger(__name__)

MAX_REPLAY_STEP_INTERVAL_SECONDS = 1.0
REPLAY_PROGRESS_LOG_EVERY_STEPS = 10


def _parse_ymd(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def _select_yahoo_interval(start_date: str, end_date: str) -> str:
    """Select Yahoo interval that is likely valid for the requested date span."""
    span_days = max((_parse_ymd(end_date) - _parse_ymd(start_date)).days, 0)

    # Yahoo limits for intraday bars are strict; choose coarser bars for long spans.
    if span_days <= 7:
        return "1m"
    if span_days <= 60:
        return "5m"
    if span_days <= 730:
        return "1h"
    return "1d"


class MarketDataEngine:
    """
    Market data engine for fetching minute-bar data.

    Supports multiple modes:
    - historical: Load historical minute data for backtesting
    - live: Fetch real-time data from market data providers
    - replay: Step through historical data at configurable speed
    """

    def __init__(
        self,
        mode: str,
        tickers: List[str],
        price_cache: PriceCache,
        data_source: str = "yahoo",
        update_interval: int = 60,
        backtest_start: Optional[str] = None,
        backtest_end: Optional[str] = None,
        replay_speed: float = 1.0,
    ):
        """
        Initialize market data engine.

        Args:
            mode: Data mode (historical, live, replay)
            tickers: List of ticker symbols
            price_cache: PriceCache instance for storing prices
            data_source: Data provider (yahoo, alphavantage, csv)
            update_interval: Seconds between updates
            backtest_start: Historical data start date (YYYY-MM-DD)
            backtest_end: Historical data end date (YYYY-MM-DD)
            replay_speed: Replay speed multiplier (1.0 = real-time)
        """
        self.mode = mode
        self.tickers = tickers
        self.price_cache = price_cache
        self.data_source = data_source
        self.update_interval = update_interval
        self.backtest_start = backtest_start
        self.backtest_end = backtest_end
        self.replay_speed = replay_speed

        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._historical_data: Dict[str, pd.DataFrame] = {}
        self._replay_index: Dict[str, int] = {}

    async def start(self) -> None:
        """Start the market data engine."""
        if self._running:
            logger.warning("Market data engine already running")
            return

        self._running = True
        logger.info(f"Starting market data engine in {self.mode} mode")

        if self.mode == "historical":
            await self._load_historical_data(self.backtest_start, self.backtest_end)
            await self._publish_historical_latest_prices()
        elif self.mode == "replay":
            await self._load_historical_data(self.backtest_start, self.backtest_end)
            self._task = asyncio.create_task(self._replay_loop())
        elif self.mode == "live":
            self._task = asyncio.create_task(self._live_loop())

    async def stop(self) -> None:
        """Stop the market data engine."""
        if not self._running:
            return

        self._running = False
        logger.info("Stopping market data engine")

        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _load_historical_data(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> None:
        """Load historical minute data for all tickers."""
        logger.info(f"Loading historical data for {len(self.tickers)} tickers")

        for ticker in self.tickers:
            try:
                df = await self._fetch_historical_minute_data(ticker, start_date, end_date)
                if df is not None and not df.empty:
                    self._historical_data[ticker] = df
                    self._replay_index[ticker] = 0
                    logger.info(f"Loaded {len(df)} bars for {ticker}")
                else:
                    logger.warning(f"No data loaded for {ticker}")
            except Exception as e:
                logger.error(f"Failed to load data for {ticker}: {e}")

    async def _publish_historical_latest_prices(self) -> None:
        """Publish last available historical bar into cache for static historical snapshots."""
        for ticker in self.tickers:
            df = self._historical_data.get(ticker)
            if df is None or df.empty:
                continue

            row = df.iloc[-1]
            await self.price_cache.update_price(
                ticker=ticker,
                price=row["close"],
                volume=int(row["volume"]),
                timestamp=row["timestamp"],
                ohlc={
                    "open": row["open"],
                    "high": row["high"],
                    "low": row["low"],
                },
            )

    async def _fetch_historical_minute_data(
        self,
        ticker: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Optional[pd.DataFrame]:
        """
        Fetch historical minute data for a ticker.

        Args:
            ticker: Ticker symbol
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)

        Returns:
            DataFrame with OHLCV data
        """
        try:
            # Use yfinance for historical data
            # Note: yfinance minute data limited to last 7-30 days
            if start_date is None:
                start_date = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
            if end_date is None:
                end_date = datetime.now().strftime("%Y-%m-%d")

            ticker_obj = yf.Ticker(ticker)
            preferred_interval = _select_yahoo_interval(start_date, end_date)
            intervals_to_try = [preferred_interval]
            if preferred_interval != "1d":
                intervals_to_try.append("1d")

            df = None
            for interval in intervals_to_try:
                try:
                    candidate = ticker_obj.history(
                        start=start_date,
                        end=end_date,
                        interval=interval,
                        auto_adjust=True,
                    )
                except Exception as interval_error:
                    logger.warning(
                        "Failed to fetch %s data for %s (%s -> %s): %s",
                        interval,
                        ticker,
                        start_date,
                        end_date,
                        interval_error,
                    )
                    continue

                if candidate.empty:
                    logger.warning(
                        "No %s data returned for %s (%s -> %s)",
                        interval,
                        ticker,
                        start_date,
                        end_date,
                    )
                    continue

                df = candidate
                break

            if df is None or df.empty:
                logger.warning(f"No data returned for {ticker}")
                return None

            # Standardize column names
            df = df.rename(columns={
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            })

            df = df[["open", "high", "low", "close", "volume"]]
            df.index.name = "timestamp"
            df = df.reset_index()

            return df

        except Exception as e:
            logger.error(f"Error fetching data for {ticker}: {e}")
            return None

    async def _replay_loop(self) -> None:
        """Replay historical data at configured speed."""
        logger.info("Starting replay loop")

        while self._running:
            try:
                # Update all tickers
                for ticker in self.tickers:
                    if ticker not in self._historical_data:
                        continue

                    df = self._historical_data[ticker]
                    idx = self._replay_index[ticker]

                    if idx >= len(df):
                        logger.info(f"Replay complete for {ticker}")
                        continue

                    # Get current bar
                    row = df.iloc[idx]
                    await self.price_cache.update_price(
                        ticker=ticker,
                        price=row["close"],
                        volume=int(row["volume"]),
                        timestamp=row["timestamp"],
                        ohlc={
                            "open": row["open"],
                            "high": row["high"],
                            "low": row["low"],
                        },
                    )

                    self._replay_index[ticker] += 1
                    if self._replay_index[ticker] % REPLAY_PROGRESS_LOG_EVERY_STEPS == 0:
                        logger.info(
                            "Replay progress %s: step=%s/%s ts=%s",
                            ticker,
                            self._replay_index[ticker],
                            len(df),
                            row["timestamp"],
                        )

                # Wait for next replay step (scaled by replay speed), but cap delay so replay appears responsive.
                raw_step_interval = self.update_interval / max(self.replay_speed, 0.1)
                step_interval = min(raw_step_interval, MAX_REPLAY_STEP_INTERVAL_SECONDS)
                await asyncio.sleep(step_interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in replay loop: {e}")
                await asyncio.sleep(5)

    async def _live_loop(self) -> None:
        """Fetch live market data continuously."""
        logger.info("Starting live data loop")

        while self._running:
            try:
                # Fetch latest prices for all tickers
                for ticker in self.tickers:
                    try:
                        price_data = await self._fetch_live_price(ticker)
                        if price_data:
                            await self.price_cache.update_price(
                                ticker=ticker,
                                price=price_data["price"],
                                volume=price_data.get("volume", 0),
                                timestamp=price_data.get("timestamp"),
                                ohlc=price_data.get("ohlc"),
                            )
                    except Exception as e:
                        logger.error(f"Error fetching live price for {ticker}: {e}")

                # Wait for next update
                await asyncio.sleep(self.update_interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in live loop: {e}")
                await asyncio.sleep(5)

    async def _fetch_live_price(self, ticker: str) -> Optional[Dict]:
        """
        Fetch current live price for a ticker.

        Returns:
            Dict with price, volume, timestamp, and optional OHLC
        """
        try:
            ticker_obj = yf.Ticker(ticker)
            info = ticker_obj.info

            price = info.get("currentPrice") or info.get("regularMarketPrice")
            if price is None:
                return None

            return {
                "price": price,
                "volume": info.get("volume", 0),
                "timestamp": datetime.now(),
                "ohlc": {
                    "open": info.get("regularMarketOpen", price),
                    "high": info.get("regularMarketDayHigh", price),
                    "low": info.get("regularMarketDayLow", price),
                },
            }

        except Exception as e:
            logger.error(f"Error fetching live price for {ticker}: {e}")
            return None

    async def get_latest_prices(self) -> Dict[str, float]:
        """Get latest prices from cache."""
        return await self.price_cache.get_latest_prices()

    def is_running(self) -> bool:
        """Check if engine is running."""
        return self._running