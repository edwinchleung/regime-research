import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface TradeStatsProps {
  stats: {
    total_trades: number;
    win_rate: number;
    avg_win: number;
    avg_loss: number;
    profit_factor: number;
    largest_win: number;
    largest_loss: number;
  };
}

function StatItem({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="flex justify-between items-center py-2 border-b border-[hsl(var(--border))] last:border-0">
      <span className="text-xs text-[hsl(var(--muted-foreground))]">{label}</span>
      <span className={`text-sm font-mono font-semibold ${color || "text-[hsl(var(--foreground))]"}`}>
        {value}
      </span>
    </div>
  );
}

export default function TradeStatistics({ stats }: TradeStatsProps) {
  const winRateColor = stats.win_rate >= 0.6 ? "text-green-400" : stats.win_rate >= 0.4 ? "text-yellow-400" : "text-red-400";
  const pfColor = stats.profit_factor >= 2 ? "text-green-400" : stats.profit_factor >= 1 ? "text-yellow-400" : "text-red-400";

  return (
    <Card>
      <CardHeader>
        <CardTitle>Trade Statistics</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1">
        <StatItem label="Total Trades" value={stats.total_trades.toString()} />
        <StatItem
          label="Win Rate"
          value={`${(stats.win_rate * 100).toFixed(1)}%`}
          color={winRateColor}
        />
        <StatItem
          label="Profit Factor"
          value={stats.profit_factor.toFixed(2)}
          color={pfColor}
        />
        <StatItem
          label="Avg Win"
          value={`${(stats.avg_win * 100).toFixed(2)}%`}
          color="text-green-400"
        />
        <StatItem
          label="Avg Loss"
          value={`${(stats.avg_loss * 100).toFixed(2)}%`}
          color="text-red-400"
        />
        <StatItem
          label="Largest Win"
          value={`${(stats.largest_win * 100).toFixed(2)}%`}
          color="text-green-400"
        />
        <StatItem
          label="Largest Loss"
          value={`${(stats.largest_loss * 100).toFixed(2)}%`}
          color="text-red-400"
        />
      </CardContent>
    </Card>
  );
}
