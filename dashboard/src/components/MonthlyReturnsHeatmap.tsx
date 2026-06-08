import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { calculateMonthlyReturns } from "../lib/chartUtils";

interface Props {
  equityCurve: { date: string; portfolio: number }[];
}

export default function MonthlyReturnsHeatmap({ equityCurve }: Props) {
  const monthlyReturns = calculateMonthlyReturns(equityCurve);

  // Group by year
  const years = Array.from(new Set(monthlyReturns.map(m => m.year))).sort();
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  const getReturn = (year: number, month: string) => {
    const entry = monthlyReturns.find(m => m.year === year && m.month === month);
    return entry?.return;
  };

  const getColor = (ret: number | undefined) => {
    if (ret === undefined) return 'bg-[hsl(var(--muted))]';
    if (ret > 0.05) return 'bg-green-600';
    if (ret > 0.02) return 'bg-green-500';
    if (ret > 0) return 'bg-green-400/50';
    if (ret > -0.02) return 'bg-red-400/50';
    if (ret > -0.05) return 'bg-red-500';
    return 'bg-red-600';
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Monthly Returns</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr>
                <th className="text-left p-1 text-[hsl(var(--muted-foreground))]">Year</th>
                {months.map(m => (
                  <th key={m} className="p-1 text-center text-[hsl(var(--muted-foreground))]">{m}</th>
                ))}
                <th className="p-1 text-center text-[hsl(var(--muted-foreground))]">YTD</th>
              </tr>
            </thead>
            <tbody>
              {years.map(year => {
                const yearReturns = months.map(m => getReturn(year, m)).filter(r => r !== undefined) as number[];
                const ytd = yearReturns.length > 0
                  ? yearReturns.reduce((acc, r) => acc * (1 + r), 1) - 1
                  : undefined;

                return (
                  <tr key={year}>
                    <td className="p-1 font-mono text-[hsl(var(--muted-foreground))]">{year}</td>
                    {months.map(month => {
                      const ret = getReturn(year, month);
                      return (
                        <td
                          key={month}
                          className={`p-1 text-center font-mono ${getColor(ret)}`}
                          title={ret !== undefined ? `${(ret * 100).toFixed(2)}%` : 'N/A'}
                        >
                          {ret !== undefined ? `${(ret * 100).toFixed(1)}` : '-'}
                        </td>
                      );
                    })}
                    <td
                      className={`p-1 text-center font-mono font-bold ${getColor(ytd)}`}
                      title={ytd !== undefined ? `${(ytd * 100).toFixed(2)}%` : 'N/A'}
                    >
                      {ytd !== undefined ? `${(ytd * 100).toFixed(1)}` : '-'}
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
