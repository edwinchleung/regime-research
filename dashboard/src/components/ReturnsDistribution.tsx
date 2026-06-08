import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, ReferenceLine } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { calculateDailyReturns, createReturnsHistogram } from "../lib/chartUtils";

interface Props {
  equityCurve: { date: string; portfolio: number }[];
}

export default function ReturnsDistribution({ equityCurve }: Props) {
  const returns = calculateDailyReturns(equityCurve);
  const histogram = createReturnsHistogram(returns, 40);

  const mean = returns.reduce((a, b) => a + b, 0) / returns.length;
  const std = Math.sqrt(returns.reduce((sum, r) => sum + Math.pow(r - mean, 2), 0) / returns.length);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Returns Distribution</CardTitle>
        <div className="text-xs text-[hsl(var(--muted-foreground))] space-x-4">
          <span>μ: {(mean * 100).toFixed(3)}%</span>
          <span>σ: {(std * 100).toFixed(3)}%</span>
          <span>Skew: {calculateSkewness(returns).toFixed(2)}</span>
          <span>Kurt: {calculateKurtosis(returns).toFixed(2)}</span>
        </div>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={250}>
          <BarChart data={histogram}>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
            <XAxis
              dataKey="range"
              tick={{ fontSize: 9 }}
              interval={Math.floor(histogram.length / 8)}
            />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip
              contentStyle={{
                backgroundColor: "hsl(222.2 84% 4.9%)",
                border: "1px solid hsl(217.2 32.6% 17.5%)"
              }}
              formatter={(value) => {
                const n = typeof value === "number" ? value : Number(value ?? 0);
                return [`${n.toFixed(0)} days`, "Count"];
              }}
            />
            <ReferenceLine x={`${(mean * 100).toFixed(1)}%`} stroke="#3b82f6" strokeDasharray="3 3" />
            <Bar dataKey="count" fill="#3b82f6" fillOpacity={0.8} />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

function calculateSkewness(data: number[]): number {
  const n = data.length;
  const mean = data.reduce((a, b) => a + b, 0) / n;
  const std = Math.sqrt(data.reduce((sum, x) => sum + Math.pow(x - mean, 2), 0) / n);
  const skew = data.reduce((sum, x) => sum + Math.pow((x - mean) / std, 3), 0) / n;
  return skew;
}

function calculateKurtosis(data: number[]): number {
  const n = data.length;
  const mean = data.reduce((a, b) => a + b, 0) / n;
  const std = Math.sqrt(data.reduce((sum, x) => sum + Math.pow(x - mean, 2), 0) / n);
  const kurt = data.reduce((sum, x) => sum + Math.pow((x - mean) / std, 4), 0) / n - 3;
  return kurt;
}
