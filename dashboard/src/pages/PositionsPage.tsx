import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSimulationStore } from "../store";

export default function PositionsPage() {
  const result = useSimulationStore((s) => s.result);

  if (!result?.positions) {
    return (
      <div className="text-[hsl(var(--muted-foreground))] text-center mt-20">
        {result ? "Paper trade data unavailable for this run." : "No simulation results yet. Run a simulation first."}
      </div>
    );
  }

  const entries = Object.entries(result.positions)
    .sort(([, a], [, b]) => b.alpha_score - a.alpha_score);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Positions ({entries.length} assets)</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Ticker</TableHead>
                <TableHead className="text-right">Position %</TableHead>
                <TableHead className="text-right">Alpha</TableHead>
                <TableHead>Regime</TableHead>
                <TableHead className="text-right">Raw Prob</TableHead>
                <TableHead className="text-right">Vol Scalar</TableHead>
                <TableHead className="text-right">Momentum</TableHead>
                <TableHead className="text-right">Realized Vol</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {entries.map(([ticker, pos]) => (
                <TableRow
                  key={ticker}
                  className={pos.state_is_favorable ? "bg-green-950/20" : "bg-red-950/20"}
                >
                  <TableCell className="font-medium">{ticker}</TableCell>
                  <TableCell className="text-right">{(pos.position * 100).toFixed(1)}%</TableCell>
                  <TableCell className="text-right">{pos.alpha_score.toFixed(2)}</TableCell>
                  <TableCell>
                    <span className={`text-xs px-2 py-0.5 rounded ${pos.state_is_favorable ? "bg-green-900 text-green-300" : "bg-red-900 text-red-300"}`}>
                      {pos.state_label}
                    </span>
                  </TableCell>
                  <TableCell className="text-right">{pos.raw_prob.toFixed(3)}</TableCell>
                  <TableCell className="text-right">{pos.vol_scalar.toFixed(2)}</TableCell>
                  <TableCell className="text-right">{pos.momentum_score.toFixed(3)}</TableCell>
                  <TableCell className="text-right">{(pos.realized_vol * 100).toFixed(1)}%</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  );
}
