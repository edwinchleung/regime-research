import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface Props {
  alphaScores: Record<string, number>;
  rawSharpe: number;
  portfolioSharpe: number;
  bnhSharpe: number;
}

export default function StrategyComparison({ alphaScores, rawSharpe, portfolioSharpe, bnhSharpe }: Props) {
  const alphaData = Object.entries(alphaScores)
    .map(([ticker, score]) => ({ ticker, score }))
    .sort((a, b) => b.score - a.score);

  const sharpeData = [
    { name: "Portfolio", value: portfolioSharpe, color: "#3b82f6" },
    { name: "Binary Filter", value: rawSharpe, color: "#a855f7" },
    { name: "Buy & Hold", value: bnhSharpe, color: "#6b7280" },
  ];

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      <Card>
        <CardHeader>
          <CardTitle>Sharpe Comparison</CardTitle>
          <div className="text-xs text-[hsl(var(--muted-foreground))]">Strategy vs benchmark</div>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={sharpeData} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
              <XAxis type="number" tick={{ fontSize: 10 }} />
              <YAxis dataKey="name" type="category" tick={{ fontSize: 11 }} width={90} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "hsl(222.2 84% 4.9%)",
                  border: "1px solid hsl(217.2 32.6% 17.5%)"
                }}
                formatter={(value) => {
                  const n = typeof value === "number" ? value : Number(value ?? 0);
                  return [n.toFixed(3), "Sharpe"];
                }}
              />
              <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                {sharpeData.map((entry, index) => (
                  <Cell key={index} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      {alphaData.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Alpha Scores</CardTitle>
            <div className="text-xs text-[hsl(var(--muted-foreground))]">Per-asset alpha contribution</div>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={alphaData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
                <XAxis type="number" tick={{ fontSize: 10 }} />
                <YAxis dataKey="ticker" type="category" tick={{ fontSize: 10 }} width={50} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "hsl(222.2 84% 4.9%)",
                    border: "1px solid hsl(217.2 32.6% 17.5%)"
                  }}
                  formatter={(value) => {
                    const n = typeof value === "number" ? value : Number(value ?? 0);
                    return [n.toFixed(3), "Alpha"];
                  }}
                />
                <Bar dataKey="score" radius={[0, 4, 4, 0]}>
                  {alphaData.map((entry, index) => (
                    <Cell key={index} fill={entry.score >= 0 ? "#10b981" : "#ef4444"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
