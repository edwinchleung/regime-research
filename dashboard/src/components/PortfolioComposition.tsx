import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Position } from "../types";

interface Props {
  positions: Record<string, Position> | null;
}

type PositionSlice = {
  name: string;
  value: number;
  position: number;
  favorable: boolean;
};

type PieTooltipProps = {
  active?: boolean;
  payload?: Array<{ name?: string; value?: number; payload?: PositionSlice }>;
};

function CustomTooltip({ active, payload }: PieTooltipProps) {
  if (!active || !payload?.length || !payload[0]?.payload) return null;

  const d = payload[0];
  const details = d.payload;
  if (!details) return null;

  const weight = typeof d.value === "number" ? d.value : Number(d.value ?? 0);

  return (
    <div className="bg-[hsl(222.2_84%_4.9%)] border border-[hsl(217.2_32.6%_17.5%)] p-2 rounded text-xs">
      <div className="font-semibold">{d.name}</div>
      <div className="text-[hsl(var(--muted-foreground))]">
        Weight: <span className="text-white">{weight.toFixed(1)}%</span>
      </div>
      <div className="text-[hsl(var(--muted-foreground))]">
        Direction: <span className={details.position > 0 ? "text-green-400" : "text-red-400"}>
          {details.position > 0 ? "Long" : "Short"}
        </span>
      </div>
      <div className="text-[hsl(var(--muted-foreground))]">
        Regime: <span className={details.favorable ? "text-green-400" : "text-red-400"}>
          {details.favorable ? "Favorable" : "Unfavorable"}
        </span>
      </div>
    </div>
  );
}

const COLORS = [
  "#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6",
  "#ec4899", "#06b6d4", "#84cc16", "#f97316", "#6366f1"
];

export default function PortfolioComposition({ positions }: Props) {
  if (!positions || Object.keys(positions).length === 0) return null;

  const positionData = Object.entries(positions)
    .filter(([, pos]) => Math.abs(pos.position) > 0.001)
    .map(([ticker, pos]) => ({
      name: ticker,
      value: Math.abs(pos.position) * 100,
      position: pos.position,
      favorable: pos.state_is_favorable,
    }))
    .sort((a, b) => b.value - a.value);

  if (positionData.length === 0) {
    return (
      <Card>
        <CardHeader><CardTitle>Portfolio Composition</CardTitle></CardHeader>
        <CardContent>
          <div className="text-sm text-[hsl(var(--muted-foreground))]">No active positions</div>
        </CardContent>
      </Card>
    );
  }


  return (
    <Card>
      <CardHeader>
        <CardTitle>Portfolio Composition</CardTitle>
        <div className="text-xs text-[hsl(var(--muted-foreground))]">
          Position weights by absolute value
        </div>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={280}>
          <PieChart>
            <Pie
              data={positionData}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="50%"
              outerRadius={90}
              innerRadius={50}
              label={({ name, value }) => `${name} ${value.toFixed(0)}%`}
              labelLine={{ stroke: "hsl(var(--muted-foreground))", strokeWidth: 1 }}
            >
              {positionData.map((_, index) => (
                <Cell key={index} fill={COLORS[index % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip content={<CustomTooltip />} />
          </PieChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
