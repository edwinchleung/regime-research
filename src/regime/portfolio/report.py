"""Portfolio reporting utilities."""

from typing import Dict


def print_portfolio_report(results: Dict):
    m = results["metrics"]

    print(f"\n{'=' * 85}")
    print(f" INTEGRATED PORTFOLIO REPORT (v2)")
    print(
        f" Assets: {m['n_assets']} | Prob Sizing + Vol Target + Alpha Risk Parity + DD Brake + Cash Return"
    )
    print(f"{'=' * 85}")

    print(
        f"\n  {'Metric':<22} {'Portfolio':>12} {'Pre-Brake':>12} {'BinaryFilt':>12} {'Buy&Hold':>12}"
    )
    print(f"  {'-' * 70}")

    for metric in [
        "sharpe",
        "sortino",
        "annual_return",
        "annual_vol",
        "max_drawdown",
        "calmar",
    ]:
        pv = m.get(f"portfolio_{metric}", 0)
        rv = m.get(f"raw_{metric}", m.get(f"portfolio_{metric}", 0))
        bv = m.get(f"binary_{metric}", 0)
        hv = m.get(f"bnh_{metric}", 0)

        if metric == "sortino":
            rv = ""  # Don't have raw sortino
        if metric == "calmar":
            rv = ""

        if "return" in metric or "vol" in metric or "drawdown" in metric:
            rv_str = f"{rv:>11.2%}" if isinstance(rv, (int, float)) else f"{'':>12}"
            print(f"  {metric:<22} {pv:>11.2%} {rv_str} {bv:>11.2%} {hv:>11.2%}")
        else:
            rv_str = f"{rv:>12.3f}" if isinstance(rv, (int, float)) else f"{'':>12}"
            print(f"  {metric:<22} {pv:>12.3f} {rv_str} {bv:>12.3f} {hv:>12.3f}")

    # Alpha scores
    alpha_scores = m.get("alpha_scores", {})
    if alpha_scores:
        print(
            f"\n  Regime Alpha Scores (higher = regime filter works better for this asset):"
        )
        sorted_alpha = sorted(alpha_scores.items(), key=lambda x: x[1], reverse=True)
        for ticker, score in sorted_alpha:
            bar = "█" * int(score * 5) if score > 0 else "·"
            print(f"    {ticker:<12} {score:>6.2f}  {bar}")

    # Per-asset
    per_asset = m.get("per_asset", {})
    if per_asset:
        print(f"\n  Per-Asset Contribution:")
        print(
            f"  {'Ticker':<12} {'Sharpe':>8} {'Ann Ret':>9} {'Ann Vol':>9} "
            f"{'Avg Pos':>8} {'Alpha':>7}"
        )
        print(f"  {'-' * 56}")
        for ticker, stats in per_asset.items():
            print(
                f"  {ticker:<12} "
                f"{stats['sharpe']:>8.3f} "
                f"{stats['annual_return']:>8.2%} "
                f"{stats['annual_vol']:>8.2%} "
                f"{stats['avg_position']:>8.2f} "
                f"{stats.get('alpha_score', 0):>7.2f}"
            )

    # Summary
    port_sharpe = m.get("portfolio_sharpe", 0)
    raw_sharpe = m.get("raw_sharpe", 0)
    binary_sharpe = m.get("binary_sharpe", 0)
    bnh_sharpe = m.get("bnh_sharpe", 0)

    print(f"\n  Summary:")
    print(f"    Portfolio vs Binary Filter: {port_sharpe - binary_sharpe:+.3f} Sharpe")
    print(f"    Portfolio vs Buy & Hold:    {port_sharpe - bnh_sharpe:+.3f} Sharpe")
    print(
        f"    Drawdown brake effect:      {port_sharpe - raw_sharpe:+.3f} Sharpe "
        f"({m.get('raw_max_drawdown', 0):.1%} → {m.get('portfolio_max_drawdown', 0):.1%} MaxDD)"
    )

    port_dd = m.get("portfolio_max_drawdown", 0)
    bnh_dd = m.get("bnh_max_drawdown", 0)
    print(f"    Portfolio MaxDD vs BnH:     {bnh_dd - port_dd:+.1%}")

    # Enhancement diagnostics
    enh = m.get("enhancement_diagnostics", {})
    if enh:
        try:
            from regime.enhancements.report import print_enhancement_report

            print_enhancement_report(enh)
        except ImportError:
            pass
