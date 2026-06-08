"""Enhancement diagnostics reporting."""

from typing import Dict


def print_enhancement_report(diagnostics: Dict):
    """Print enhancement diagnostics."""
    print(f"\n  --- Alpha Enhancements ---")

    # Multi-timeframe
    if diagnostics.get("multi_timeframe_enabled"):
        print(f"  Multi-Timeframe Stacking: ENABLED")
        ws = diagnostics.get("weekly_signals", {})
        if ws:
            print(f"    {'Ticker':<12} {'Mean':>8} {'Std':>8} {'% Bullish':>10}")
            for ticker, stats in sorted(
                ws.items(), key=lambda x: x[1]["mean"], reverse=True
            ):
                print(
                    f"    {ticker:<12} {stats['mean']:>8.3f} {stats['std']:>8.3f} "
                    f"{stats['pct_bullish']:>9.1f}%"
                )
    else:
        print(f"  Multi-Timeframe Stacking: OFF")

    # Momentum
    if diagnostics.get("momentum_enabled"):
        print(f"  Momentum Overlay: ENABLED")
        ms = diagnostics.get("momentum_avg_scores", {})
        if ms:
            sorted_ms = sorted(ms.items(), key=lambda x: x[1], reverse=True)
            top = sorted_ms[:3]
            bot = sorted_ms[-3:]
            print(f"    Top momentum: {', '.join(f'{t}({s:+.2f})' for t, s in top)}")
            print(f"    Bottom:       {', '.join(f'{t}({s:+.2f})' for t, s in bot)}")
    else:
        print(f"  Momentum Overlay: OFF")

    # Spillover
    if diagnostics.get("spillover_enabled"):
        print(f"  Cross-Asset Spillover: ENABLED (requires full pipeline rerun)")
    else:
        print(f"  Cross-Asset Spillover: OFF")

    # Exposure impact
    before = diagnostics.get("avg_exposure_before", 0)
    after = diagnostics.get("avg_exposure_after", 0)
    change = diagnostics.get("exposure_change_pct", 0)
    if before > 0:
        print(f"  Exposure: {before:.2f} → {after:.2f} ({change:+.1f}%)")
