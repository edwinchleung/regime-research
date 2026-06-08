import { Card, CardContent } from "@/components/ui/card";

interface Props {
  label: string;
  value: string | number;
  subtitle?: string;
  color?: string;
}

export default function MetricsCard({ label, value, subtitle, color }: Props) {
  // Determine color class based on value if not explicitly provided
  const getColorClass = () => {
    if (color) return color;

    // Auto-detect positive/negative for numeric values
    if (typeof value === "number") {
      if (value > 0) return "text-positive";
      if (value < 0) return "text-negative";
    }

    // Check string values for signs
    if (typeof value === "string") {
      const numValue = parseFloat(value.replace(/[^0-9.-]/g, ""));
      if (!isNaN(numValue)) {
        if (numValue > 0) return "text-positive";
        if (numValue < 0) return "text-negative";
      }
    }

    return "";
  };

  return (
    <Card className="flex-1 min-w-[140px] bg-[var(--bg-2)] border-[var(--border-default)] hover:border-[var(--border-strong)] transition-all duration-150">
      <CardContent className="pt-4 pb-3 px-4">
        <p className="text-xs text-[var(--text-secondary)] mb-2 uppercase tracking-wider">
          {label}
        </p>
        <p className={`text-2xl font-bold text-data ${getColorClass()}`}>
          {value}
        </p>
        {subtitle && (
          <p className="text-xs text-[var(--text-tertiary)] mt-1">
            {subtitle}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
