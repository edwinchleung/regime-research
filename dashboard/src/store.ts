import { create } from "zustand";
import type { SimulationResult } from "./types";

interface SimulationStore {
  result: SimulationResult | null;
  simId: string | null;
  setResult: (result: SimulationResult) => void;
  setSimId: (id: string) => void;
  clear: () => void;
}

export const useSimulationStore = create<SimulationStore>((set) => ({
  result: null,
  simId: null,
  setResult: (result) => set({ result }),
  setSimId: (id) => set({ simId: id }),
  clear: () => set({ result: null, simId: null }),
}));
