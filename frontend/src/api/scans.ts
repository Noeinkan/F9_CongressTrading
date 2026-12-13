import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "./client";
import type { ScanHoldsResponse } from "./types";

export type ScanApproval = {
  asset_name: string;
  transaction_date: string;
  transaction_type: string;
  amount_range: string;
  owner_type: string | null;
};

export function useScanHolds(limit: number, offset: number) {
  return useQuery({
    queryKey: ["scan-holds", limit, offset],
    queryFn: () =>
      apiFetch<ScanHoldsResponse>(`/api/review/scans?limit=${limit}&offset=${offset}`),
    placeholderData: keepPreviousData,
  });
}

export function useApproveScanHold() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, values }: { id: number; values: ScanApproval }) =>
      apiFetch<{ ok: boolean }>(`/api/review/scans/${id}/approve`, { method: "POST", body: values }),
    // A confirmed row is a new trade, so every page may change.
    onSuccess: () => void queryClient.invalidateQueries(),
  });
}

export function useDismissScanHold() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) =>
      apiFetch<{ ok: boolean }>(`/api/review/scans/${id}/dismiss`, { method: "POST" }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["scan-holds"] }),
  });
}
