"""
config.py — Central configuration for the Market Regime Classifier.

Supports per-asset customization: different date ranges, cost profiles,
and WFO parameters for equities, crypto, forex, and commodities.

Usage:
    # Default (equities)
    config = MasterConfig()

    # Custom universe
    config = MasterConfig(
        data=DataConfig(asset_groups=[
            AssetGroup(name="US Equities", tickers=["SPY", "QQQ", "AAPL"],
                       start_date="2010-01-01"),
            AssetGroup(name="Crypto", tickers=["BTC-USD", "ETH-USD"],
                       start_date="2018-01-01",
                       cost_override=CostOverride(transaction_cost_bps=15, slippage_bps=10)),
            AssetGroup(name="Forex", tickers=["EURUSD=X", "GBPUSD=X"],
                       start_date="2005-01-01",
                       cost_override=CostOverride(transaction_cost_bps=1, slippage_bps=1)),
        ])
    )
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional


@dataclass
class CostOverride:
    """Per-group transaction cost override."""

    transaction_cost_bps: Optional[float] = None
    slippage_bps: Optional[float] = None
    trading_days_per_year: Optional[int] = None


@dataclass
class AssetGroup:
    """
    A group of assets sharing the same date range and cost profile.

    yfinance ticker conventions:
        Stocks/ETFs: "SPY", "AAPL", "MSFT"
        Crypto:      "BTC-USD", "ETH-USD", "SOL-USD"
        Forex:       "EURUSD=X", "GBPUSD=X", "JPYUSD=X"
        Commodities: "GC=F" (gold futures), "CL=F" (crude oil)
        Indices:     "^GSPC" (S&P 500), "^VIX"
    """

    name: str = "Default"
    tickers: List[str] = field(default_factory=lambda: ["SPY", "QQQ", "GLD", "TLT"])
    start_date: str = "2006-01-01"
    end_date: str = ""
    benchmark: str = "SPY"
    # Per-group cost/calendar overrides (None = use global defaults)
    cost_override: Optional[CostOverride] = None


@dataclass
class DataConfig:
    """Data ingestion and universe parameters."""

    asset_groups: List[AssetGroup] = field(
        default_factory=lambda: [
            AssetGroup(
                name="US Equities & ETFs",
                tickers=["SPY", "QQQ", "GLD", "TLT"],
                start_date="2006-01-01",
                benchmark="SPY",
            )
        ]
    )
    # Data frequency
    freq: str = "1d"

    @property
    def all_tickers(self) -> List[str]:
        """Flat list of all tickers across all groups."""
        seen = set()
        tickers = []
        for g in self.asset_groups:
            for t in g.tickers:
                if t not in seen:
                    tickers.append(t)
                    seen.add(t)
        return tickers

    def get_group_for_ticker(self, ticker: str) -> AssetGroup:
        """Find which group a ticker belongs to."""
        for g in self.asset_groups:
            if ticker in g.tickers:
                return g
        return self.asset_groups[0]


@dataclass
class FeatureConfig:
    """Feature engineering hyperparameters."""

    windows_short: int = 5
    windows_medium: int = 21
    windows_long: int = 63
    windows_extra_long: int = 252

    hurst_window: int = 126
    hurst_min_window: int = 8

    adx_period: int = 14
    rsi_period: int = 14
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    bb_period: int = 20
    bb_std: float = 2.0
    atr_period: int = 14
    zscore_window: int = 21
    autocorr_lag: int = 1
    volume_ma_period: int = 20
    correlation_window: int = 63

    # Cross-asset spillover features (Tier 1 enhancement)
    enable_spillover: bool = True
    spillover_tickers: List[str] = field(
        default_factory=lambda: ["^VIX", "HYG", "LQD", "TLT"]
    )


@dataclass
class HMMConfig:
    """Hidden Markov Model hyperparameters."""

    n_states: int = 3
    covariance_type: str = "full"
    n_iter: int = 200
    tol: float = 1e-4
    n_restarts: int = 10
    random_state: int = 42
    confidence_threshold: float = 0.65


@dataclass
class WalkForwardConfig:
    """Walk-Forward Optimization parameters."""

    train_window: int = 252 * 4  # 4 years
    test_window: int = 126  # 6 months
    step_size: int = 63  # 3-month step
    embargo_days: int = 5
    min_train_samples: int = 504  # ~2 years


@dataclass
class EvalConfig:
    """Evaluation and backtesting parameters (global defaults)."""

    transaction_cost_bps: float = 5.0
    slippage_bps: float = 3.0
    risk_free_rate: float = 0.04
    trading_days_per_year: int = 252
    min_regime_duration: int = 3


@dataclass
class MasterConfig:
    """Top-level config aggregator."""

    data: DataConfig = field(default_factory=DataConfig)
    features: FeatureConfig = field(default_factory=FeatureConfig)
    hmm: HMMConfig = field(default_factory=HMMConfig)
    walk_forward: WalkForwardConfig = field(default_factory=WalkForwardConfig)
    evaluation: EvalConfig = field(default_factory=EvalConfig)

    def total_cost_bps(self, ticker: Optional[str] = None) -> float:
        """Total round-trip friction in basis points for a given ticker."""
        tc = self.evaluation.transaction_cost_bps
        sl = self.evaluation.slippage_bps
        if ticker:
            group = self.data.get_group_for_ticker(ticker)
            if group.cost_override:
                if group.cost_override.transaction_cost_bps is not None:
                    tc = group.cost_override.transaction_cost_bps
                if group.cost_override.slippage_bps is not None:
                    sl = group.cost_override.slippage_bps
        return 2 * (tc + sl)

    def trading_days(self, ticker: Optional[str] = None) -> int:
        """Annualization factor for a given ticker."""
        if ticker:
            group = self.data.get_group_for_ticker(ticker)
            if group.cost_override and group.cost_override.trading_days_per_year:
                return group.cost_override.trading_days_per_year
        return self.evaluation.trading_days_per_year


# =============================================================================
# PRESET CONFIGURATIONS — ready-to-use universes
# =============================================================================


def config_equities_only() -> MasterConfig:
    """US equity ETFs — the validated default."""
    return MasterConfig()


def config_multi_asset() -> MasterConfig:
    """Broad multi-asset: equities, bonds, gold, crypto, forex."""
    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name="US Equities",
                    tickers=["SPY", "QQQ", "IWM", "DIA"],
                    start_date="2006-01-01",
                    benchmark="SPY",
                ),
                AssetGroup(
                    name="Bonds & Commodities",
                    tickers=["TLT", "GLD", "USO"],
                    start_date="2006-01-01",
                    benchmark="SPY",
                ),
                AssetGroup(
                    name="Crypto",
                    tickers=["BTC-USD", "ETH-USD"],
                    start_date="2018-01-01",
                    benchmark="BTC-USD",
                    cost_override=CostOverride(
                        transaction_cost_bps=15.0,
                        slippage_bps=10.0,
                        trading_days_per_year=365,
                    ),
                ),
                AssetGroup(
                    name="Forex",
                    tickers=["EURUSD=X", "GBPUSD=X", "JPY=X"],
                    start_date="2005-01-01",
                    benchmark="EURUSD=X",
                    cost_override=CostOverride(
                        transaction_cost_bps=1.0,
                        slippage_bps=1.0,
                        trading_days_per_year=252,
                    ),
                ),
            ]
        )
    )


def config_single_stock(ticker: str, start: str = "2010-01-01") -> MasterConfig:
    """Quick single-stock analysis."""
    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name=ticker, tickers=[ticker], start_date=start, benchmark=ticker
                )
            ]
        )
    )


def config_crypto() -> MasterConfig:
    """Crypto-focused universe."""
    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name="Crypto Majors",
                    tickers=["BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD"],
                    start_date="2020-01-01",
                    benchmark="BTC-USD",
                    cost_override=CostOverride(
                        transaction_cost_bps=15.0,
                        slippage_bps=10.0,
                        trading_days_per_year=365,
                    ),
                )
            ]
        ),
        walk_forward=WalkForwardConfig(
            train_window=365 * 2,  # 2 years (calendar days for crypto)
            test_window=90,
            step_size=45,
            min_train_samples=365,
        ),
    )


def config_forex() -> MasterConfig:
    """Forex majors."""
    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name="G10 FX",
                    tickers=["EURUSD=X", "GBPUSD=X", "JPY=X", "AUDUSD=X", "NZDUSD=X"],
                    start_date="2005-01-01",
                    benchmark="EURUSD=X",
                    cost_override=CostOverride(
                        transaction_cost_bps=1.0, slippage_bps=1.0
                    ),
                )
            ]
        )
    )


def config_hybrid_stocks() -> MasterConfig:
    """
    Phase 2 Hybrid: Top regime-filtered stocks + non-equity diversifiers.

    Combines:
        - SPY as market regime gate
        - 15 top individual stocks (filtered from Phase 1 by alpha > 0.3)
        - GLD for commodity/inflation hedge
        - BTC-USD for crypto diversification

    This captures stock-level regime alpha for the equity allocation
    while maintaining crisis protection through non-correlated assets.
    """
    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name="Stock Selection (Regime-Filtered)",
                    tickers=[
                        "SPY",  # Market gate + equity benchmark
                        # Top stocks by regime alpha (Phase 1 validated)
                        "NVDA",  # Alpha 1.42, Sharpe 2.01 — Tech
                        "CAT",  # Alpha 2.30, Sharpe 1.65 — Industrial
                        "COST",  # Alpha 0.82, Sharpe 2.12 — Consumer
                        "MA",  # Alpha 1.84, Sharpe 1.73 — Finance
                        "LLY",  # Alpha 0.68, Sharpe 1.69 — Pharma
                        "AAPL",  # Alpha 0.54, Sharpe 1.47 — Tech
                        "HD",  # Alpha 1.12, Sharpe 1.40 — Consumer
                        "AMZN",  # Alpha 1.46, Sharpe 1.38 — Tech
                        "JNJ",  # Alpha 3.13, Sharpe 1.35 — Healthcare
                        "CVX",  # Alpha 2.16, Sharpe 1.30 — Energy
                        "META",  # Alpha 0.94, Sharpe 1.29 — Tech
                        "XOM",  # Alpha 2.02, Sharpe 1.18 — Energy
                        "JPM",  # Alpha 0.74, Sharpe 1.14 — Finance
                        "GOOGL",  # Alpha 2.35, Sharpe 1.02 — Tech
                        "HON",  # Alpha 1.91, Sharpe 0.99 — Industrial
                    ],
                    start_date="2015-01-01",
                    benchmark="SPY",
                    cost_override=CostOverride(
                        transaction_cost_bps=5.0,
                        slippage_bps=5.0,
                    ),
                ),
                AssetGroup(
                    name="Commodities",
                    tickers=["GLD"],
                    start_date="2006-01-01",
                    benchmark="SPY",
                ),
                AssetGroup(
                    name="Crypto",
                    tickers=["BTC-USD"],
                    start_date="2018-01-01",
                    benchmark="BTC-USD",
                    cost_override=CostOverride(
                        transaction_cost_bps=15.0,
                        slippage_bps=10.0,
                        trading_days_per_year=365,
                    ),
                ),
            ]
        )
    )


def config_expanded_stocks() -> MasterConfig:
    """
    Phase 2 Expanded: 40 diversified large-cap stocks + SPY gate.

    Selection criteria:
        - All were S&P 500 members by 2012 (liquid, established)
        - Spans 10 GICS sectors for diversification
        - Biased toward companies with strong trending characteristics
        - Excludes utilities & REITs (low vol, weak regime structure)
        - Start date 2012 for more data + 2015-2016 crisis coverage

    WARNING: Survivorship bias present — these are today's winners.
    The backtest is useful for assessing regime filter effectiveness
    per stock, but absolute return numbers are inflated.

    Computational cost: ~40 assets × 2 modes × ~70 folds ≈ 60-90 min.
    """
    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name="Expanded Stock Universe",
                    tickers=[
                        "SPY",  # Market gate / benchmark
                        # --- Technology (8) ---
                        "AAPL",  # Consumer electronics — since 1980
                        "MSFT",  # Software infrastructure — since 1986
                        "GOOGL",  # Internet / search — since 2004
                        "AMZN",  # E-commerce / cloud — since 1997
                        "NVDA",  # Semiconductors — since 1999
                        "META",  # Social media — since 2012 (IPO May 2012)
                        "AVGO",  # Semiconductors — since 2009
                        "ORCL",  # Enterprise software — since 1986
                        # --- Healthcare (5) ---
                        "UNH",  # Health insurance — since 1984
                        "JNJ",  # Pharma/consumer — since 1944
                        "LLY",  # Pharma — since 1952
                        "ABBV",  # Pharma — since 2013 (spun from ABT)
                        "MRK",  # Pharma — since 1946
                        # --- Financials (5) ---
                        "JPM",  # Banking — since 1969
                        "V",  # Payments — since 2008
                        "MA",  # Payments — since 2006
                        "BAC",  # Banking — since 1973
                        "GS",  # Investment banking — since 1999
                        # --- Consumer Discretionary (4) ---
                        "HD",  # Home improvement — since 1981
                        "MCD",  # Fast food — since 1965
                        "NKE",  # Athletic apparel — since 1980
                        "SBUX",  # Coffee — since 1992
                        # --- Consumer Staples (3) ---
                        "PG",  # Household products — since 1890
                        "COST",  # Warehouse retail — since 1985
                        "KO",  # Beverages — since 1919
                        # --- Industrials (4) ---
                        "CAT",  # Heavy machinery — since 1929
                        "HON",  # Aerospace/industrial — since 1927
                        "UPS",  # Logistics — since 1999
                        "DE",  # Agricultural equipment — since 1911
                        # --- Energy (3) ---
                        "XOM",  # Oil major — since 1920
                        "CVX",  # Oil major — since 1926
                        "COP",  # Exploration/production — since 2002
                        # --- Communication Services (2) ---
                        "DIS",  # Entertainment — since 1957
                        "NFLX",  # Streaming — since 2002
                        # --- Materials (2) ---
                        "LIN",  # Industrial gases — since 2018 (was PX before)
                        "SHW",  # Paints/coatings — since 1964
                        # --- Aerospace & Defense (2) ---
                        "LMT",  # Defense — since 1961
                        "RTX",  # Aerospace — since 2020 (was UTX before)
                    ],
                    start_date="2012-01-01",
                    end_date="",
                    benchmark="SPY",
                    cost_override=CostOverride(
                        transaction_cost_bps=5.0,
                        slippage_bps=5.0,
                    ),
                ),
            ]
        )
    )


def config_survivorship_adjusted() -> MasterConfig:
    """
    Phase 3: Survivorship-Bias-Adjusted Universe.

    Starts with the Phase 2 winners (38 stocks) and ADDS 12 known
    underperformers / fallen S&P 500 members. These are stocks that
    were large-cap and in the S&P 500 during our backtest period but
    subsequently declined significantly, got removed from the index,
    or fundamentally underperformed.

    Purpose: If the HMM correctly identifies these as unfavorable
    (low alpha score, excluded by the alpha threshold), it proves the
    strategy would NOT have loaded up on losers even if they were in
    the universe. This partially mitigates survivorship bias.

    The "losers" fall into three categories:
        A) STRUCTURAL DECLINE — former blue-chips that lost competitive
           position (GE, INTC, IBM, WBA, T, VZ)
        B) CYCLICAL VICTIMS — hit hard by specific market events and
           never fully recovered (BA, PARA, DIS is already included)
        C) SECTOR HEADWINDS — industries that faced secular decline
           during the test period (XRX, F, GM)

    If the strategy's Sharpe remains above 3.0 with these added, the
    alpha is not primarily driven by survivorship bias.
    """
    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name="Winners (Phase 2 validated)",
                    tickers=[
                        "SPY",
                        # Tech (8)
                        "AAPL",
                        "MSFT",
                        "GOOGL",
                        "AMZN",
                        "NVDA",
                        "META",
                        "AVGO",
                        "ORCL",
                        # Healthcare (5)
                        "UNH",
                        "JNJ",
                        "LLY",
                        "ABBV",
                        "MRK",
                        # Financials (5)
                        "JPM",
                        "V",
                        "MA",
                        "BAC",
                        "GS",
                        # Consumer Disc (4)
                        "HD",
                        "MCD",
                        "NKE",
                        "SBUX",
                        # Consumer Staples (3)
                        "PG",
                        "COST",
                        "KO",
                        # Industrials (4)
                        "CAT",
                        "HON",
                        "UPS",
                        "DE",
                        # Energy (3)
                        "XOM",
                        "CVX",
                        "COP",
                        # Comm Services (2)
                        "DIS",
                        "NFLX",
                        # Materials (2)
                        "LIN",
                        "SHW",
                        # Aerospace (2)
                        "LMT",
                        "RTX",
                    ],
                    start_date="2012-01-01",
                    end_date="",
                    benchmark="SPY",
                    cost_override=CostOverride(
                        transaction_cost_bps=5.0,
                        slippage_bps=5.0,
                    ),
                ),
                AssetGroup(
                    name="Known Underperformers (Survivorship Bias Test)",
                    tickers=[
                        # --- A) Structural Decline ---
                        "GE",  # Was #1 by market cap. Collapsed from $30→$6 (2017-2020). Restructured.
                        "INTC",  # Dominant chipmaker → lost to AMD/NVDA. Down 60% in 2024 alone.
                        "IBM",  # Tech giant stagnated. Flat/negative returns 2012-2020.
                        "WBA",  # Walgreens — worst S&P 500 stock in 2024 (-65%). Removed from index.
                        "T",  # AT&T — massive dividend trap. Flat for a decade despite high yield.
                        "VZ",  # Verizon — similar to T. Telecom sector structural decline.
                        # --- B) Cyclical Victims ---
                        "BA",  # Boeing — 737 MAX crashes (2018-19), COVID, quality issues. -70% from peak.
                        "PARA",  # Paramount — media disruption. Removed from S&P 500 in 2023.
                        # --- C) Sector Headwinds ---
                        "F",  # Ford — auto industry cyclical, EV transition costs.
                        "GM",  # GM — similar to Ford. Heavy capex, thin margins.
                        "HAL",  # Halliburton — oil services. Crashed with oil in 2014-2016 and 2020.
                        "DVN",  # Devon Energy — E&P. Extreme oil price sensitivity.
                    ],
                    start_date="2012-01-01",
                    end_date="",
                    benchmark="SPY",
                    cost_override=CostOverride(
                        transaction_cost_bps=5.0,
                        slippage_bps=5.0,
                    ),
                ),
            ]
        )
    )


def config_stocks(
    tickers: List[str],
    start_date: str = "2010-01-01",
    end_date: str = "2026-03-15",
    benchmark: str = "SPY",
    transaction_cost_bps: float = 5.0,
    slippage_bps: float = 3.0,
) -> MasterConfig:
    """
    Test multiple individual stocks with shared parameters.

    Usage:
        # Mega-cap tech
        config = config_stocks(["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA"])

        # Sector ETFs
        config = config_stocks(["XLF", "XLE", "XLK", "XLV", "XLI", "XLU"])

        # Value vs growth
        config = config_stocks(["BRK-B", "JPM", "JNJ", "PG", "KO", "WMT"],
                               start_date="2006-01-01")

        # Small-caps (higher costs)
        config = config_stocks(["ROKU", "PLTR", "SOFI", "HOOD"],
                               start_date="2021-01-01",
                               transaction_cost_bps=10, slippage_bps=8)

        # International ETFs
        config = config_stocks(["EWJ", "EWG", "EWU", "FXI", "EWZ", "EEM"])

    Parameters
    ----------
    tickers : list of str
        yfinance ticker symbols.
    start_date : str
        Backtest start date (YYYY-MM-DD).
    end_date : str
        Backtest end date.
    benchmark : str
        Benchmark ticker for cross-asset correlation feature.
        Use "SPY" for US stocks, or the first ticker if no obvious benchmark.
    transaction_cost_bps : float
        One-way transaction cost in basis points (default: 5 for liquid stocks).
    slippage_bps : float
        One-way slippage in basis points (default: 3 for liquid stocks).
    """
    # Auto-select benchmark: use SPY if it's in the list or default,
    # otherwise use the first ticker
    if benchmark not in tickers:
        # Add SPY as benchmark if not already in the list
        all_tickers = [benchmark] + tickers if benchmark == "SPY" else tickers
        actual_benchmark = benchmark if benchmark == "SPY" else tickers[0]
    else:
        all_tickers = tickers
        actual_benchmark = benchmark

    # Remove duplicates while preserving order
    seen = set()
    unique_tickers = []
    for t in all_tickers:
        if t not in seen:
            unique_tickers.append(t)
            seen.add(t)

    return MasterConfig(
        data=DataConfig(
            asset_groups=[
                AssetGroup(
                    name="Stocks",
                    tickers=unique_tickers,
                    start_date=start_date,
                    end_date=end_date,
                    benchmark=actual_benchmark,
                    cost_override=CostOverride(
                        transaction_cost_bps=transaction_cost_bps,
                        slippage_bps=slippage_bps,
                    )
                    if (transaction_cost_bps != 5.0 or slippage_bps != 3.0)
                    else None,
                )
            ]
        )
    )
