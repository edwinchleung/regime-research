import {
  ComposedChart, Area, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, ReferenceArea,
} from "recharts";
import type { RegimeDataPoint } from "../types";

interface PricePoint {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

interface Props {
  prices: PricePoint[];
  regimeData?: RegimeDataPoint[];
}

export default function PriceChart({ prices, regimeData }: Props) {
  const bands: { x1: string; x2: string; favorable: boolean }[] = [];
  if (regimeData && regimeData.length > 0) {
    let current = { start: regimeData[0].date, favorable: regimeData[0].online_favorable };
    for (let i = 1; i < regimeData.length; i++) {
      if (regimeData[i].online_favorable !== current.favorable) {
        bands.push({ x1: current.start, x2: regimeData[i - 1].date, favorable: current.favorable });
        current = { start: regimeData[i].date, favorable: regimeData[i].online_favorable };
      }
    }
    bands.push({ x1: current.start, x2: regimeData[regimeData.length - 1].date, favorable: current.favorable });
  }

  return (
    <ResponsiveContainer width="100%" height={400}>
      <ComposedChart data={prices}>
        <CartesianGrid strokeDasharray="3 3" stroke="hsl(217.2 32.6% 17.5%)" />
        <XAxis dataKey="date" tick={{ fontSize: 10 }} interval="preserveStartEnd" />
        <YAxis yAxisId="price" tick={{ fontSize: 10 }} domain={["auto", "auto"]} />
        <YAxis yAxisId="volume" orientation="right" tick={{ fontSize: 10 }} hide />
        <Tooltip contentStyle={{ backgroundColor: "hsl(222.2 84% 4.9%)", border: "1px solid hsl(217.2 32.6% 17.5%)" }} />

        {bands.map((b, i) => (
          <ReferenceArea
            key={i}
            x1={b.x1}
            x2={b.x2}
            yAxisId="price"
            fill={b.favorable ? "#22c55e" : "#ef4444"}
            fillOpacity={0.08}
          />
        ))}

        <Bar yAxisId="volume" dataKey="volume" fill="hsl(217.2 32.6% 17.5%)" opacity={0.3} />
        <Area yAxisId="price" type="monotone" dataKey="close" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.05} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}
