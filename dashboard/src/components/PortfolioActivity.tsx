import { useState, useEffect } from "react";
import {
  ComposedChart, Bar, Line, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, Legend
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "../lib/api";
import type { PortfolioData } from "../types";

export default function PortfolioActivity() {
  const [data, setData] = useState<PortfolioData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getPortfolio()
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <Card>
        <CardHeader><CardTitle>Portfolio Activity</CardTitle></CardHeader>
        <CardContent>
          <div className="text-sm text-[hsl(var(--muted-foreground))]">Loading...</div>
        </CardContent>
      </Card>
    );
  }

  if (!data || data.daily_pnl.length === 0) {
    return (
      <Card>
        <CardHeader><CardTitle>Portfolio Activity</CardTitle></CardHeader>
        <CardContent>
          <div className="text-sm text-[hsl(var(--muted-foreground))]">No live portfolio data available</div>
        </CardContent>
      </Card>
    );
  }

  const chartData = data.daily_pnl.slice(-90); // last 90 days

  const tooltipStyle = {
    backgroundColor: "hsl(222.2 84% 4.9%)",
    border: "1px solid hsl(217.2 32.6% 17.5%)"
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Portfolio Activity</CardTitle>
          <div className="flex gap-4 text-xs text-[hsl(var(--muted-foreground))]">
            <span>Equity: <span className="text-[hsl(var(--foreground))] font-mono">${data.equity.toLocaleString()}</span></span>
            <span>Cash: <span className="text-[hsl(var(--foreground))] font-mono">${data.cash.toLocaleString()}</span></span>
            <span>Drawdown: <span className="text-red-400 font-mono">{(data.drawdown_pct * 100).toFixed(2)}%</span></span>
            <span>Total Trades: <span className="text-[hsl(var(--foreground))] font-mono">{data.total_trades}</span></span>
          </div>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={250}>
            <ComposedChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
              <XAxis dataKey="date" tick={{ fontSize: 9 }} interval="preserveStartEnd" />
              <YAxis yAxisId="equity" tick={{ fontSize: 10 }} orientation="left" />
              <YAxis yAxisId="orders" tick={{ fontSize: 10 }} orientation="right" />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line yAxisId="equity" type="monotone" dataKey="equity" stroke="#3b82f6" dot={false} name="Equity" strokeWidth={2} />
              <Bar yAxisId="orders" dataKey="n_orders" fill="#a855f7" fillOpacity={0.6} name="Orders" />
            </ComposedChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Exposure & Active Positions</CardTitle>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={200}>
            <ComposedChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
              <XAxis dataKey="date" tick={{ fontSize: 9 }} interval="preserveStartEnd" />
              <YAxis yAxisId="exposure" tick={{ fontSize: 10 }} orientation="left" tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`} />
              <YAxis yAxisId="active" tick={{ fontSize: 10 }} orientation="right" />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar yAxisId="exposure" dataKey="total_exposure" fill="#10b981" fillOpacity={0.5} name="Exposure ($)" />
              <Line yAxisId="active" type="monotone" dataKey="n_active" stroke="#f59e0b" dot={false} name="Active Positions" strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </div>
  );
}
