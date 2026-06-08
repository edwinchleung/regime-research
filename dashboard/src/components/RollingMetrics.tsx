import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, ReferenceLine, Legend } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { calculateRollingMetrics } from "../lib/chartUtils";

interface Props {
  equityCurve: { date: string; portfolio: number }[];
}

export default function RollingMetrics({ equityCurve }: Props) {
  const data = calculateRollingMetrics(equityCurve);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Rolling Sharpe Ratio</CardTitle>
        <div className="text-xs text-[hsl(var(--muted-foreground))]">
          Annualized Sharpe over rolling windows
        </div>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={250}>
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
            <XAxis dataKey="date" tick={{ fontSize: 10 }} interval="preserveStartEnd" />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip
              contentStyle={{
                backgroundColor: "hsl(222.2 84% 4.9%)",
                border: "1px solid hsl(217.2 32.6% 17.5%)"
              }}
              formatter={(value, name) => {
                const n = typeof value === "number" ? value : Number(value ?? 0);
                return [n.toFixed(2), String(name ?? "")];
              }}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <ReferenceLine y={0} stroke="hsl(217.2 32.6% 17.5%)" />
            <ReferenceLine y={1} stroke="#10b981" strokeDasharray="3 3" strokeOpacity={0.5} />
            <Line type="monotone" dataKey="sharpe_30d" stroke="#3b82f6" dot={false} name="30d" strokeWidth={1.5} />
            <Line type="monotone" dataKey="sharpe_60d" stroke="#a855f7" dot={false} name="60d" strokeWidth={1.5} />
            <Line type="monotone" dataKey="sharpe_90d" stroke="#10b981" dot={false} name="90d" strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}
