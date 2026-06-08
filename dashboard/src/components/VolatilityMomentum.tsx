import {
  ScatterChart, Scatter, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, ZAxis, Cell
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Position } from "../types";

type VolMomentumPoint = {
  ticker: string;
  x: number;
  y: number;
  z: number;
  favorable: boolean;
  alpha: number;
};

type VolMomentumTooltipProps = {
  active?: boolean;
  payload?: Array<{ payload?: VolMomentumPoint }>;
};

function CustomTooltip({ active, payload }: VolMomentumTooltipProps) {
  if (!active || !payload?.length || !payload[0]?.payload) return null;
  const d = payload[0].payload;
  return (
    <div className="bg-[hsl(222.2_84%_4.9%)] border border-[hsl(217.2_32.6%_17.5%)] p-2 rounded text-xs space-y-1">
      <div className="font-semibold">{d.ticker}</div>
      <div className="text-[hsl(var(--muted-foreground))]">Vol: <span className="text-white">{d.x.toFixed(1)}%</span></div>
      <div className="text-[hsl(var(--muted-foreground))]">Momentum: <span className="text-white">{d.y.toFixed(3)}</span></div>
      <div className="text-[hsl(var(--muted-foreground))]">Alpha: <span className={d.alpha >= 0 ? "text-green-400" : "text-red-400"}>{d.alpha.toFixed(3)}</span></div>
      <div className="text-[hsl(var(--muted-foreground))]">Position: <span className="text-white">{d.z.toFixed(1)}%</span></div>
    </div>
  );
}

interface Props {
  positions: Record<string, Position> | null;
}

export default function VolatilityMomentum({ positions }: Props) {
  if (!positions || Object.keys(positions).length === 0) return null;

  const data: VolMomentumPoint[] = Object.entries(positions).map(([ticker, pos]) => ({
    ticker,
    x: pos.realized_vol * 100,   // realized vol %
    y: pos.momentum_score,        // momentum
    z: Math.abs(pos.position) * 100, // position size as bubble size
    favorable: pos.state_is_favorable,
    alpha: pos.alpha_score,
  }));


  return (
    <Card>
      <CardHeader>
        <CardTitle>Volatility vs Momentum</CardTitle>
        <div className="text-xs text-[hsl(var(--muted-foreground))]">
          Bubble size = position size · Green = favorable regime
        </div>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={280}>
          <ScatterChart>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
            <XAxis
              dataKey="x"
              name="Realized Vol"
              tick={{ fontSize: 10 }}
              label={{ value: "Realized Vol (%)", position: "insideBottom", offset: -5, fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
            />
            <YAxis
              dataKey="y"
              name="Momentum"
              tick={{ fontSize: 10 }}
              label={{ value: "Momentum", angle: -90, position: "insideLeft", fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
            />
            <ZAxis dataKey="z" range={[40, 400]} />
            <Tooltip content={<CustomTooltip />} />
            <Scatter data={data} fillOpacity={0.8}>
              {data.map((entry, index) => (
                <Cell
                  key={index}
                  fill={entry.favorable ? "#10b981" : "#ef4444"}
                />
              ))}
            </Scatter>
          </ScatterChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
