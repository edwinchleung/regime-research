const BASE = "";

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export const api = {
  getConfig: () => fetchJson<Record<string, unknown>>("/api/config"),
  getLiveStatus: () => fetchJson<Record<string, unknown>>("/api/simulation/status"),
  updateLiveConfig: (data: Record<string, unknown>) =>
    fetchJson<Record<string, unknown>>("/api/simulation/update-config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }),
  updateConfig: (data: Record<string, unknown>) =>
    fetchJson<Record<string, unknown>>("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }),
  runSimulation: () => fetchJson<{ sim_id: string }>("/api/simulation/run", { method: "POST" }),
  getSimulation: (id: string) =>
    fetchJson<{ sim_id: string; status: string; result: unknown }>(`/api/simulation/${id}`),
  loadSimulationFromDisk: () =>
    fetchJson<{ sim_id: string; status: string; result: unknown }>("/api/simulation/load-from-disk"),
  getPortfolio: () => fetchJson<import("../types").PortfolioData>("/api/portfolio"),
  getPrices: (ticker: string) =>
    fetchJson<{ ticker: string; data: unknown[] }>(`/api/assets/${ticker}/prices`),
  getRegime: (ticker: string) =>
    fetchJson<{ ticker: string; data: import("../types").RegimeDataPoint[] }>(
      `/api/assets/${ticker}/regime`
    ),
  getTrades: () => fetchJson<import("../types").TradesData>("/api/trades"),
};
