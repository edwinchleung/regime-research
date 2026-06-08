import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Position } from "../types";

interface Props {
  positions: Record<string, Position> | null;
}

export default function PositionDetails({ positions }: Props) {
  if (!positions || Object.keys(positions).length === 0) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Position Details</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="text-sm text-[hsl(var(--muted-foreground))]">No position data available</div>
        </CardContent>
      </Card>
    );
  }

  const positionEntries = Object.entries(positions).sort((a, b) =>
    Math.abs(b[1].position) - Math.abs(a[1].position)
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>Position Details</CardTitle>
        <div className="text-xs text-[hsl(var(--muted-foreground))]">
          Current positions with regime states and signals
        </div>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-[hsl(var(--border))]">
                <th className="text-left p-2 text-[hsl(var(--muted-foreground))]">Ticker</th>
                <th className="text-right p-2 text-[hsl(var(--muted-foreground))]">Position</th>
                <th className="text-center p-2 text-[hsl(var(--muted-foreground))]">State</th>
                <th className="text-right p-2 text-[hsl(var(--muted-foreground))]">Prob</th>
                <th className="text-right p-2 text-[hsl(var(--muted-foreground))]">Vol Scalar</th>
                <th className="text-right p-2 text-[hsl(var(--muted-foreground))]">Real Vol</th>
                <th className="text-right p-2 text-[hsl(var(--muted-foreground))]">Momentum</th>
                <th className="text-right p-2 text-[hsl(var(--muted-foreground))]">Alpha</th>
              </tr>
            </thead>
            <tbody>
              {positionEntries.map(([ticker, pos]) => {
                const posColor = pos.position > 0 ? 'text-green-400' : pos.position < 0 ? 'text-red-400' : 'text-[hsl(var(--muted-foreground))]';
                const stateColor = pos.state_is_favorable ? 'bg-green-500/20 text-green-400' : 'bg-red-500/20 text-red-400';
                const alphaColor = pos.alpha_score >= 0 ? 'text-green-400' : 'text-red-400';
                const momentumColor = pos.momentum_score >= 0 ? 'text-green-400' : 'text-red-400';

                return (
                  <tr key={ticker} className="border-b border-[hsl(var(--border))] hover:bg-[hsl(var(--muted))]">
                    <td className="p-2 font-mono font-semibold">{ticker}</td>
                    <td className={`p-2 text-right font-mono ${posColor}`}>
                      {pos.position.toFixed(3)}
                    </td>
                    <td className="p-2 text-center">
                      <span className={`px-2 py-1 rounded text-xs ${stateColor}`}>
                        {pos.state_label}
                      </span>
                    </td>
                    <td className="p-2 text-right font-mono">
                      {(pos.raw_prob * 100).toFixed(1)}%
                    </td>
                    <td className="p-2 text-right font-mono">
                      {pos.vol_scalar.toFixed(2)}
                    </td>
                    <td className="p-2 text-right font-mono">
                      {(pos.realized_vol * 100).toFixed(1)}%
                    </td>
                    <td className={`p-2 text-right font-mono ${momentumColor}`}>
                      {pos.momentum_score.toFixed(3)}
                    </td>
                    <td className={`p-2 text-right font-mono ${alphaColor}`}>
                      {pos.alpha_score.toFixed(3)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}
