import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { api } from "../lib/api";

export default function TradesPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["trades"],
    queryFn: api.getTrades,
  });

  if (isLoading) return <div className="text-[hsl(var(--muted-foreground))]">Loading...</div>;
  if (!data) return null;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4">
        <Badge variant={data.kill_switch_active ? "destructive" : "outline"}>
          Kill Switch: {data.kill_switch_active ? "ACTIVE" : "Inactive"}
        </Badge>
        <span className="text-sm text-[hsl(var(--muted-foreground))]">
          Total trades: {data.total_trades}
        </span>
      </div>

      {data.logs.length === 0 ? (
        <div className="text-[hsl(var(--muted-foreground))] text-center mt-10">
          No trade logs yet.
        </div>
      ) : (
        data.logs.map((log, i) => (
          <Card key={i}>
            <CardHeader className="py-3">
              <CardTitle className="text-sm font-normal">
                <span className="text-[hsl(var(--muted-foreground))]">{log.timestamp}</span>
                <Badge variant="outline" className="ml-2">{log.mode}</Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Ticker</TableHead>
                    <TableHead>Action</TableHead>
                    <TableHead className="text-right">Current</TableHead>
                    <TableHead className="text-right">Target</TableHead>
                    <TableHead className="text-right">Delta</TableHead>
                    <TableHead className="text-right">$ Amount</TableHead>
                    <TableHead className="text-right">Cost (bps)</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {log.orders.map((order, j) => (
                    <TableRow key={j}>
                      <TableCell className="font-medium">{order.ticker}</TableCell>
                      <TableCell>
                        <span className={order.action === "BUY" ? "text-green-400" : "text-red-400"}>
                          {order.action}
                        </span>
                      </TableCell>
                      <TableCell className="text-right">{(order.current_position * 100).toFixed(1)}%</TableCell>
                      <TableCell className="text-right">{(order.target_position * 100).toFixed(1)}%</TableCell>
                      <TableCell className="text-right">{(order.delta * 100).toFixed(1)}%</TableCell>
                      <TableCell className="text-right">${order.dollar_amount.toFixed(0)}</TableCell>
                      <TableCell className="text-right">{order.estimated_cost_bps.toFixed(1)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        ))
      )}
    </div>
  );
}
