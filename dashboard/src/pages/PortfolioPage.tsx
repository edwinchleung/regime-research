import { useState, useEffect, useRef } from "react";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import MetricsCard from "../components/MetricsCard";
import ReturnsDistribution from "../components/ReturnsDistribution";
import MonthlyReturnsHeatmap from "../components/MonthlyReturnsHeatmap";
import RollingMetrics from "../components/RollingMetrics";
import TradeStatistics from "../components/TradeStatistics";
import StrategyComparison from "../components/StrategyComparison";
import PositionDetails from "../components/PositionDetails";
import PortfolioActivity from "../components/PortfolioActivity";
import VolatilityMomentum from "../components/VolatilityMomentum";
import PortfolioComposition from "../components/PortfolioComposition";
import { useSimulationStore } from "../store";
import { api } from "../lib/api";
import { calculateTradeStats } from "../lib/chartUtils";
import type { SimulationResult } from "../types";

const SERIES_CONFIG = [
  { key: "portfolio", label: "Portfolio", color: "#3b82f6" },
  { key: "binary", label: "Binary Filter", color: "#a855f7" },
  { key: "bnh", label: "Buy & Hold", color: "#6b7280" },
] as const;

export default function PortfolioPage() {
  const result = useSimulationStore((s) => s.result);
  const setResult = useSimulationStore((s) => s.setResult);
  const [activeSeries, setActiveSeries] = useState<Set<string>>(new Set(["portfolio", "binary", "bnh"]));
  const [loading, setLoading] = useState(!result);
  const [error, setError] = useState<string | null>(null);
  const hasAttemptedDiskLoad = useRef(false);

  // Try to load results from disk on mount if no results in store
  useEffect(() => {
    if (result || hasAttemptedDiskLoad.current) return;

    hasAttemptedDiskLoad.current = true;
    api.loadSimulationFromDisk()
      .then((response) => {
        if (response.status === "complete" && response.result) {
          setResult(response.result as SimulationResult);
        }
      })
      .catch((err) => {
        console.error("Failed to load from disk:", err);
        setError(err.message || "Failed to load results");
      })
      .finally(() => {
        setLoading(false);
      });
  }, [result, setResult]);

  if (loading) {
    return (
      <div className="text-[hsl(var(--muted-foreground))] text-center mt-20">
        Loading simulation results from disk...
      </div>
    );
  }

  if (error) {
    return (
      <div className="text-center mt-20">
        <div className="text-[hsl(var(--muted-foreground))] mb-4">
          {error}
        </div>
        <div className="text-sm text-[hsl(var(--muted-foreground))]">
          Run <code className="bg-[hsl(var(--muted))] px-2 py-1 rounded">regime-pipeline --config survivorship</code> first,
          or use the Simulation page to run a new simulation.
        </div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="text-[hsl(var(--muted-foreground))] text-center mt-20">
        No simulation results yet. Run a simulation first.
      </div>
    );
  }

  const { metrics, equity_curve, drawdown_series, positions } = result;

  const toggleSeries = (key: string) => {
    setActiveSeries((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const dd = Math.abs(metrics.portfolio_max_drawdown);
  const ddTier = dd >= 0.3 ? "red" : dd >= 0.2 ? "orange" : dd >= 0.1 ? "yellow" : "green";
  const ddColors: Record<string, string> = {
    green: "text-green-400",
    yellow: "text-yellow-400",
    orange: "text-orange-400",
    red: "text-red-400",
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-3">
        <MetricsCard label="Sharpe" value={metrics.portfolio_sharpe.toFixed(3)} />
        <MetricsCard label="Sortino" value={metrics.portfolio_sortino.toFixed(3)} />
        <MetricsCard label="Calmar" value={metrics.portfolio_calmar.toFixed(3)} />
        <MetricsCard label="Annual Return" value={`${(metrics.portfolio_annual_return * 100).toFixed(1)}%`} />
        <MetricsCard label="Annual Vol" value={`${(metrics.portfolio_annual_vol * 100).toFixed(1)}%`} />
        <MetricsCard
          label="Max Drawdown"
          value={`${(metrics.portfolio_max_drawdown * 100).toFixed(1)}%`}
          color={ddColors[ddTier]}
          subtitle={`Brake: ${ddTier}`}
        />
      </div>

      <div className="flex gap-2">
        {SERIES_CONFIG.map((s) => (
          <Button
            key={s.key}
            size="sm"
            variant={activeSeries.has(s.key) ? "default" : "outline"}
            onClick={() => toggleSeries(s.key)}
            style={{ borderColor: s.color }}
          >
            {s.label}
          </Button>
        ))}
      </div>

      <Card>
        <CardHeader><CardTitle>Equity Curve</CardTitle></CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={350}>
            <AreaChart data={equity_curve}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
              <XAxis dataKey="date" tick={{ fontSize: 10 }} interval="preserveStartEnd" />
              <YAxis tick={{ fontSize: 10 }} />
              <Tooltip contentStyle={{ backgroundColor: "hsl(222.2 84% 4.9%)", border: "1px solid hsl(217.2 32.6% 17.5%)" }} />
              {SERIES_CONFIG.filter((s) => activeSeries.has(s.key)).map((s) => (
                <Area key={s.key} type="monotone" dataKey={s.key} stroke={s.color} fill={s.color} fillOpacity={0.1} />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Drawdown</CardTitle></CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={200}>
            <AreaChart data={drawdown_series}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
              <XAxis dataKey="date" tick={{ fontSize: 10 }} interval="preserveStartEnd" />
              <YAxis tick={{ fontSize: 10 }} tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`} />
              <Tooltip contentStyle={{ backgroundColor: "hsl(222.2 84% 4.9%)", border: "1px solid hsl(217.2 32.6% 17.5%)" }} />
              <Area type="monotone" dataKey="drawdown" stroke="#ef4444" fill="#ef4444" fillOpacity={0.2} />
            </AreaChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <StrategyComparison
        alphaScores={metrics.alpha_scores}
        rawSharpe={metrics.raw_sharpe}
        portfolioSharpe={metrics.portfolio_sharpe}
        bnhSharpe={metrics.bnh_sharpe}
      />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <ReturnsDistribution equityCurve={equity_curve} />
        <RollingMetrics equityCurve={equity_curve} />
      </div>

      <MonthlyReturnsHeatmap equityCurve={equity_curve} />

      <TradeStatistics
        stats={calculateTradeStats(equity_curve.map((point, i) => {
          if (i === 0) return { pnl: 0 };
          return {
            pnl: (point.portfolio - equity_curve[i - 1].portfolio) / equity_curve[i - 1].portfolio
          };
        }))}
      />

      {positions && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <PortfolioComposition positions={positions} />
          <VolatilityMomentum positions={positions} />
        </div>
      )}

      {positions && <PositionDetails positions={positions} />}

      <PortfolioActivity />
    </div>
  );
}
