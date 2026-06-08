import { useCallback, useRef, useState } from "react";
import { useSimulationStore } from "../store";
import { api } from "../lib/api";
import type { WsProgressEvent, SimulationResult } from "../types";

export function useSimulation() {
  const [events, setEvents] = useState<WsProgressEvent[]>([]);
  const [isRunning, setIsRunning] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const { setResult, setSimId } = useSimulationStore();

  const stop = useCallback(() => {
    wsRef.current?.close();
    if (pollRef.current) clearInterval(pollRef.current);
    setIsRunning(false);
  }, []);

  const run = useCallback(async () => {
    setEvents([]);
    setIsRunning(true);

    try {
      const { sim_id } = await api.runSimulation();
      setSimId(sim_id);

      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${proto}//${window.location.host}/ws/simulation/${sim_id}`);
      wsRef.current = ws;

      ws.onmessage = (e) => {
        const event: WsProgressEvent = JSON.parse(e.data);
        if (event.type === "ping") return;
        setEvents((prev) => [...prev, event]);

        if (event.type === "complete") {
          const result: SimulationResult = {
            metrics: event.metrics!,
            positions: event.positions ?? null,
            equity_curve: event.equity_curve ?? [],
            drawdown_series: event.drawdown_series ?? [],
          };
          setResult(result);
          setIsRunning(false);
        }
        if (event.type === "error") {
          setIsRunning(false);
        }
      };

      ws.onerror = () => {
        if (pollRef.current) return; // Already polling
        // Fallback to polling
        pollRef.current = setInterval(async () => {
          try {
            const status = await api.getSimulation(sim_id);
            if (status.status === "complete" && status.result) {
              setResult(status.result as SimulationResult);
              setIsRunning(false);
              if (pollRef.current) clearInterval(pollRef.current);
            } else if (status.status === "error") {
              setIsRunning(false);
              if (pollRef.current) clearInterval(pollRef.current);
            }
          } catch { /* ignore */ }
        }, 5000);
      };
    } catch (err) {
      setIsRunning(false);
      setEvents((prev) => [...prev, { type: "error", message: String(err) }]);
    }
  }, [setResult, setSimId]);

  return { run, stop, events, isRunning };
}
