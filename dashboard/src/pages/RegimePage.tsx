import { useState, useMemo } from "react";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend } from "recharts";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useQuery, useQueries } from "@tanstack/react-query";
import { api } from "../lib/api";
import { usePrices, useRegime } from "../hooks/usePrices";
import PriceChart from "../components/PriceChart";
import type { RegimeDataPoint } from "../types";

export default function RegimePage() {
  const { data: config } = useQuery({ queryKey: ["config"], queryFn: api.getConfig });
  const tickers = useMemo(() => {
    const dedupedTickers: string[] = [];
    const configData = config as { data?: { asset_groups?: Array<{ tickers?: string[] }> } } | undefined;
    if (configData?.data?.asset_groups) {
      for (const g of configData.data.asset_groups) {
        for (const t of g.tickers || []) {
          if (!dedupedTickers.includes(t)) dedupedTickers.push(t);
        }
      }
    }
    return dedupedTickers;
  }, [config]);

  const [ticker, setTicker] = useState<string | null>(null);
  const selectedTicker = ticker && tickers.includes(ticker) ? ticker : (tickers[0] ?? null);

  const { data: priceData } = usePrices(selectedTicker);
  const { data: regimeData } = useRegime(selectedTicker);

  const labelMap: Record<number, string> = {};
  if (regimeData?.data) {
    for (const d of regimeData.data) {
      labelMap[d.online_state] = d.online_label;
    }
  }

  const heatmapTickers = tickers.slice(0, 20);
  const latestRegime = regimeData?.data?.[regimeData.data.length - 1];
  const latestConfidence = latestRegime
    ? Math.max(
        latestRegime.online_prob_state_0 ?? 0,
        latestRegime.online_prob_state_1 ?? 0,
        latestRegime.online_prob_state_2 ?? 0,
      )
    : null;
  const lookbackDays = regimeData?.data ? Math.min(60, regimeData.data.length) : 0;
  const favorableShare = regimeData?.data?.length
    ? regimeData.data.slice(-lookbackDays).filter((d) => d.online_favorable).length / lookbackDays
    : null;

  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Regime Intelligence</h2>
          <p className="text-sm text-[hsl(var(--muted-foreground))]">
            Monitor how market state classification evolves over time, and how each state maps to risk-on or risk-off behavior.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm text-[hsl(var(--muted-foreground))]">Asset:</span>
          <Select value={selectedTicker || ""} onValueChange={(v) => v && setTicker(v)}>
            <SelectTrigger className="w-40">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {tickers.map((t) => (
                <SelectItem key={t} value={t}>{t}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          {latestRegime && (
            <div className="flex flex-wrap gap-2 text-xs">
              <span className="rounded-md border px-2 py-1 text-[hsl(var(--muted-foreground))]">
                Current: <span className="font-medium text-foreground">{latestRegime.online_label}</span>
              </span>
              <span className="rounded-md border px-2 py-1 text-[hsl(var(--muted-foreground))]">
                Confidence: <span className="font-medium text-foreground">{latestConfidence ? `${(latestConfidence * 100).toFixed(0)}%` : "—"}</span>
              </span>
              <span className="rounded-md border px-2 py-1 text-[hsl(var(--muted-foreground))]">
                Favorable ({lookbackDays}d): <span className="font-medium text-foreground">{favorableShare !== null ? `${(favorableShare * 100).toFixed(0)}%` : "—"}</span>
              </span>
            </div>
          )}
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>{selectedTicker || "—"} — Price + Regime Overlay</CardTitle>
          <CardDescription>
            Price action is shaded by inferred regime to show where trend behavior aligns with favorable or unfavorable state transitions.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {priceData?.data ? (
            <PriceChart
              prices={priceData.data as Array<{ date: string; open: number; high: number; low: number; close: number; volume: number }>}
              regimeData={regimeData?.data}
            />
          ) : (
            <div className="text-[hsl(var(--muted-foreground))] h-[400px] flex items-center justify-center">Loading...</div>
          )}
        </CardContent>
      </Card>

      {regimeData?.data && (
        <Card>
          <CardHeader>
            <CardTitle>{selectedTicker || "—"} — State Probabilities</CardTitle>
            <CardDescription>
              Stacked probabilities show model conviction across all hidden states; sharper dominance indicates clearer market structure.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={250}>
              <AreaChart data={regimeData.data}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} interval="preserveStartEnd" />
                <YAxis tick={{ fontSize: 10 }} domain={[0, 1]} />
                <Tooltip contentStyle={{ backgroundColor: "hsl(222.2 84% 4.9%)", border: "1px solid hsl(217.2 32.6% 17.5%)" }} />
                <Legend />
                <Area
                  type="monotone" dataKey="online_prob_state_0" stackId="1"
                  stroke="#22c55e" fill="#22c55e" fillOpacity={0.6}
                  name={labelMap[0] || "State 0"}
                />
                <Area
                  type="monotone" dataKey="online_prob_state_1" stackId="1"
                  stroke="#eab308" fill="#eab308" fillOpacity={0.6}
                  name={labelMap[1] || "State 1"}
                />
                <Area
                  type="monotone" dataKey="online_prob_state_2" stackId="1"
                  stroke="#ef4444" fill="#ef4444" fillOpacity={0.6}
                  name={labelMap[2] || "State 2"}
                />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Regime Heatmap</CardTitle>
          <CardDescription>
            Cross-asset snapshot of the latest {lookbackDays || 60} observations. Green blocks indicate favorable regimes; red blocks indicate defensive regimes.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <RegimeHeatmap tickers={heatmapTickers} />
        </CardContent>
      </Card>
    </div>
  );
}

function RegimeHeatmap({ tickers }: { tickers: string[] }) {
  const maxColumns = 60;
  const queries = useQueries({
    queries: tickers.map((t) => ({
      queryKey: ["regime", t],
      queryFn: () => api.getRegime(t),
      staleTime: 300_000,
    })),
  });

  const loaded = queries.filter((q) => q.data);
  if (loaded.length === 0) return <div className="text-[hsl(var(--muted-foreground))]">Loading heatmap...</div>;

  return (
    <div className="overflow-x-auto">
      <div className="flex gap-px">
        <div className="flex flex-col gap-px pr-2">
          {tickers.map((t, i) => (
            <div key={t} className="h-4 text-[10px] text-[hsl(var(--muted-foreground))] flex items-center">
              {queries[i]?.data ? t : ""}
            </div>
          ))}
        </div>
        <div className="flex flex-col gap-px">
          {tickers.map((t, ti) => {
            const data = queries[ti]?.data?.data;
            if (!data) return <div key={t} className="h-4" />;
            const last60 = data.slice(-maxColumns);
            return (
              <div key={t} className="flex gap-px h-4">
                {last60.map((d: RegimeDataPoint, di: number) => (
                  <div
                    key={di}
                    className="w-2 h-4 rounded-sm"
                    style={{ backgroundColor: d.online_favorable ? "#22c55e" : "#ef4444", opacity: 0.7 }}
                    title={`${t} ${d.date}: ${d.online_label}`}
                  />
                ))}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
