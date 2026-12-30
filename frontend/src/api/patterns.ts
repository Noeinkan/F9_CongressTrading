import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "./client";
import { buildPatternsSearch, buildPeriodSearch } from "./params";
import type {
  BehaviourBacktestParams,
  BehaviourBacktestResponse,
  BehaviourParams,
  BehaviourResponse,
  FollowedHorizon,
  FollowedResponse,
  FollowedTradesResponse,
  PatternsCoordinatedTxRow,
  PatternsParams,
  PatternsSummaryResponse,
  PeriodParams,
  TimingResponse,
} from "./types";

export function usePatternsSummary(params?: PatternsParams) {
  return useQuery({
    queryKey: ["patterns", "summary", params ?? {}],
    queryFn: () =>
      apiFetch<PatternsSummaryResponse>(`/api/patterns/summary${buildPatternsSearch(params)}`),
  });
}

export function usePatternsCommitteeRelevant(member: string | null, params?: PeriodParams) {
  const normalized = member?.trim() ?? "";
  return useQuery({
    queryKey: ["patterns", "committee_relevant", normalized, params ?? {}],
    queryFn: () => {
      const period = buildPeriodSearch(params);
      const suffix = period ? `&${period.slice(1)}` : "";
      return apiFetch<{ member: string; assignments_loaded: boolean; rows: import("./types").PatternsCommitteeDrillRow[] }>(
        `/api/patterns/committee_relevant?member=${encodeURIComponent(normalized)}${suffix}`,
      );
    },
    enabled: normalized.length > 0,
  });
}

/** Period params plus any extra defined keys, as one query string. */
function behaviourSearch(params: Record<string, string | number | null | undefined> & PeriodParams): string {
  const search = new URLSearchParams(buildPeriodSearch(params).replace(/^\?/, ""));
  for (const [key, value] of Object.entries(params)) {
    if (key === "lookback" || key === "quarters" || key === "chamber") continue;
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export function usePatternsBehaviour(params: BehaviourParams) {
  return useQuery({
    queryKey: ["patterns", "behaviour", params],
    queryFn: () => apiFetch<BehaviourResponse>(`/api/patterns/behaviour${behaviourSearch(params)}`),
  });
}

/** Lazy: the backtest only runs once the user asks for it (``enabled``). */
export function usePatternsBehaviourBacktest(params: BehaviourBacktestParams, enabled: boolean) {
  return useQuery({
    queryKey: ["patterns", "behaviour_backtest", params],
    queryFn: () =>
      apiFetch<BehaviourBacktestResponse>(`/api/patterns/behaviour_backtest${behaviourSearch(params)}`),
    enabled,
  });
}

/** Timing scores: the ranking, or everyone who traded `ticker` when one is given. */
export function usePatternsTiming(params: PeriodParams & { ticker?: string }, enabled = true) {
  return useQuery({
    queryKey: ["patterns", "timing", params],
    queryFn: () => apiFetch<TimingResponse>(`/api/patterns/timing${behaviourSearch(params)}`),
    enabled,
    staleTime: 5 * 60_000,
  });
}

/** Who the Telegram alerts follow. Whole history: the period filter does not apply. */
export function usePatternsFollowed() {
  return useQuery({
    queryKey: ["patterns", "followed"],
    queryFn: () => apiFetch<FollowedResponse>("/api/patterns/followed"),
    staleTime: 5 * 60_000,
  });
}

/** The trades and prices behind one person's result. */
export function usePatternsFollowedTrades(member: string, horizon: FollowedHorizon) {
  return useQuery({
    queryKey: ["patterns", "followed_trades", member, horizon],
    queryFn: () =>
      apiFetch<FollowedTradesResponse>(
        `/api/patterns/followed/trades?member=${encodeURIComponent(member)}&horizon=${horizon}`,
      ),
    staleTime: 5 * 60_000,
  });
}

export type CoordinatedTxParams = PeriodParams & {
  ticker: string;
  pattern: string;
  window_days?: number;
  limit?: number;
};

export function usePatternsCoordinatedTransactions(params: CoordinatedTxParams | null) {
  const enabled = Boolean(params?.ticker && params?.pattern);
  return useQuery({
    queryKey: ["patterns", "coordinated_transactions", params ?? {}],
    queryFn: () => {
      if (!params) throw new Error("missing params");
      const search = new URLSearchParams({
        ticker: params.ticker,
        pattern: params.pattern,
      });
      if (params.window_days !== undefined) {
        search.set("window_days", String(params.window_days));
      }
      if (params.limit !== undefined) {
        search.set("limit", String(params.limit));
      }
      const period = buildPeriodSearch(params);
      const suffix = period ? `&${period.slice(1)}` : "";
      return apiFetch<{ rows: PatternsCoordinatedTxRow[] }>(
        `/api/patterns/coordinated_transactions?${search.toString()}${suffix}`,
      );
    },
    enabled,
  });
}
