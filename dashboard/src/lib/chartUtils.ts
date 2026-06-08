// Utility functions for chart data processing

export interface ReturnsBin {
  range: string;
  count: number;
  percentage: number;
}

export interface MonthlyReturn {
  month: string;
  year: number;
  return: number;
}

export interface RollingMetric {
  date: string;
  sharpe_30d?: number;
  sharpe_60d?: number;
  sharpe_90d?: number;
}

export interface TradeStats {
  total_trades: number;
  win_rate: number;
  avg_win: number;
  avg_loss: number;
  profit_factor: number;
  largest_win: number;
  largest_loss: number;
}

/**
 * Calculate daily returns from equity curve
 */
export function calculateDailyReturns(equityCurve: { date: string; portfolio: number }[]): number[] {
  const returns: number[] = [];
  for (let i = 1; i < equityCurve.length; i++) {
    const ret = (equityCurve[i].portfolio - equityCurve[i - 1].portfolio) / equityCurve[i - 1].portfolio;
    returns.push(ret);
  }
  return returns;
}

/**
 * Create histogram bins for returns distribution
 */
export function createReturnsHistogram(returns: number[], numBins: number = 30): ReturnsBin[] {
  if (returns.length === 0) return [];

  const min = Math.min(...returns);
  const max = Math.max(...returns);
  const binWidth = (max - min) / numBins;

  const bins: ReturnsBin[] = [];
  for (let i = 0; i < numBins; i++) {
    const binStart = min + i * binWidth;
    const binEnd = binStart + binWidth;
    const count = returns.filter(r => r >= binStart && r < binEnd).length;

    bins.push({
      range: `${(binStart * 100).toFixed(1)}%`,
      count,
      percentage: (count / returns.length) * 100,
    });
  }

  return bins;
}

export function calculateMonthlyReturns(equityCurve: { date: string; portfolio: number }[]): MonthlyReturn[] {
  const monthlyData = new Map<string, { start: number; end: number }>();

  equityCurve.forEach((point) => {
    const date = new Date(point.date);
    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;

    if (!monthlyData.has(key)) {
      monthlyData.set(key, { start: point.portfolio, end: point.portfolio });
    } else {
      monthlyData.get(key)!.end = point.portfolio;
    }
  });

  const results: MonthlyReturn[] = [];
  monthlyData.forEach((value, key) => {
    const [year, month] = key.split('-');
    const monthReturn = (value.end - value.start) / value.start;
    results.push({
      month: new Date(parseInt(year), parseInt(month) - 1).toLocaleString('default', { month: 'short' }),
      year: parseInt(year),
      return: monthReturn,
    });
  });

  return results.sort((a, b) => {
    if (a.year !== b.year) return a.year - b.year;
    return new Date(`${a.month} 1`).getMonth() - new Date(`${b.month} 1`).getMonth();
  });
}

/**
 * Calculate rolling Sharpe ratios
 */
export function calculateRollingMetrics(
  equityCurve: { date: string; portfolio: number }[],
  windows: number[] = [30, 60, 90]
): RollingMetric[] {
  const returns = calculateDailyReturns(equityCurve);
  const results: RollingMetric[] = [];

  for (let i = Math.max(...windows); i < equityCurve.length; i++) {
    const metric: RollingMetric = { date: equityCurve[i].date };

    windows.forEach((window) => {
      if (i >= window) {
        const windowReturns = returns.slice(i - window, i);
        const mean = windowReturns.reduce((a, b) => a + b, 0) / window;
        const std = Math.sqrt(
          windowReturns.reduce((sum, r) => sum + Math.pow(r - mean, 2), 0) / window
        );
        const sharpe = std > 0 ? (mean / std) * Math.sqrt(252) : 0;
        const sharpeKey = `sharpe_${window}d` as "sharpe_30d" | "sharpe_60d" | "sharpe_90d";
        metric[sharpeKey] = sharpe;
      }
    });

    results.push(metric);
  }

  return results;
}

/**
 * Calculate trade statistics from trade logs
 */
type TradeLike = { pnl?: number | null };

export function calculateTradeStats(trades: TradeLike[]): TradeStats {
  if (trades.length === 0) {
    return {
      total_trades: 0,
      win_rate: 0,
      avg_win: 0,
      avg_loss: 0,
      profit_factor: 0,
      largest_win: 0,
      largest_loss: 0,
    };
  }

  const pnls = trades.map((t) => t.pnl ?? 0).filter((p) => p !== 0);
  const wins = pnls.filter(p => p > 0);
  const losses = pnls.filter(p => p < 0);

  const totalWins = wins.reduce((a, b) => a + b, 0);
  const totalLosses = Math.abs(losses.reduce((a, b) => a + b, 0));

  return {
    total_trades: pnls.length,
    win_rate: wins.length / pnls.length,
    avg_win: wins.length > 0 ? totalWins / wins.length : 0,
    avg_loss: losses.length > 0 ? totalLosses / losses.length : 0,
    profit_factor: totalLosses > 0 ? totalWins / totalLosses : 0,
    largest_win: wins.length > 0 ? Math.max(...wins) : 0,
    largest_loss: losses.length > 0 ? Math.min(...losses) : 0,
  };
}

/**
 * Calculate monthly returns from equity curve
 */
