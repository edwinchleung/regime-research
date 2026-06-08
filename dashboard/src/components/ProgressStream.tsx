import { useEffect, useRef } from "react";
import type { WsProgressEvent } from "../types";

interface Props {
  events: WsProgressEvent[];
}

export default function ProgressStream({ events }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [events]);

  return (
    <div className="bg-[hsl(var(--muted))] rounded-lg p-4 h-64 overflow-y-auto font-mono text-xs">
      {events.length === 0 && (
        <span className="text-[hsl(var(--muted-foreground))]">Waiting for events...</span>
      )}
      {events.map((e, i) => (
        <div key={i} className="py-0.5">
          {e.type === "progress" && (
            <span className="text-blue-400">
              [{e.pct}%] {e.ticker} — {e.stage}
            </span>
          )}
          {e.type === "stage_complete" && (
            <span className="text-green-400">✓ {e.stage} complete ({e.elapsed_s?.toFixed(1)}s)</span>
          )}
          {e.type === "complete" && (
            <span className="text-green-300 font-bold">Simulation complete!</span>
          )}
          {e.type === "error" && (
            <span className="text-red-400">Error: {e.message}</span>
          )}
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  );
}
