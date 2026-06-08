import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

export function usePrices(ticker: string | null) {
  return useQuery({
    queryKey: ["prices", ticker],
    queryFn: () => api.getPrices(ticker!),
    enabled: !!ticker,
    refetchInterval: 60_000,
  });
}

export function useRegime(ticker: string | null) {
  return useQuery({
    queryKey: ["regime", ticker],
    queryFn: () => api.getRegime(ticker!),
    enabled: !!ticker,
  });
}
