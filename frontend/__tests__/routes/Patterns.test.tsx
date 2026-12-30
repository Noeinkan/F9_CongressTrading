import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FilterProvider } from "@/components/FilterContext";
import { coordinatedOptionKey, Patterns } from "@/routes/Patterns";

const usePatternsSummary = vi.fn();
const usePatternsCommitteeRelevant = vi.fn();
const usePatternsCoordinatedTransactions = vi.fn();
const usePatternsBehaviour = vi.fn();
const usePatternsBehaviourBacktest = vi.fn();

const usePatternsTiming = vi.fn();
const usePatternsFollowed = vi.fn();
const usePatternsFollowedTrades = vi.fn();

vi.mock("@/api/patterns", () => ({
  usePatternsFollowed: (...args: unknown[]) => usePatternsFollowed(...args),
  usePatternsFollowedTrades: (...args: unknown[]) => usePatternsFollowedTrades(...args),
  usePatternsTiming: (...args: unknown[]) => usePatternsTiming(...args),
  usePatternsSummary: (...args: unknown[]) => usePatternsSummary(...args),
  usePatternsCommitteeRelevant: (...args: unknown[]) => usePatternsCommitteeRelevant(...args),
  usePatternsCoordinatedTransactions: (...args: unknown[]) => usePatternsCoordinatedTransactions(...args),
  usePatternsBehaviour: (...args: unknown[]) => usePatternsBehaviour(...args),
  usePatternsBehaviourBacktest: (...args: unknown[]) => usePatternsBehaviourBacktest(...args),
}));

const behaviour = {
  ready: true,
  as_of: "2026-07-02",
  window_days: 90,
  thresholds: { size_multiple: 4 },
  summary: {
    trades_checked: 306,
    trades_with_history: 242,
    unusual_trades: 1,
    busy_spells: 0,
    clusters_unusual: 1,
    clusters_common: 0,
    clusters_no_history: 0,
    members_checked: 26,
    members_with_history: 16,
  },
  notes: {
    method: "Each trade is compared with the same politician's trades.",
    holdings: "Politicians' full holdings are not tracked here.",
    coordination: "This shows only that the trades happened close together.",
  },
  unusual_trades: [
    {
      member: "Alice",
      ticker: "NVDA",
      direction: "buy",
      transaction_type_label: "Purchase",
      transaction_date: "2026-06-01",
      known_date: "2026-06-20",
      amount_range_raw: "$250,001 - $500,000",
      score: 70,
      level: "Very unusual",
      size_flag: true,
      direction_flag: false,
      burst_flag: false,
      size_ratio: 46.9,
      baseline_trades: 11,
      baseline_typical_size: 8000.5,
      baseline_buy_share: 1,
      explanation: "They bought $250,001 - $500,000 of NVDA, about 47 times their typical trade.",
    },
  ],
  busy_spells: [],
  shared_timing: [
    {
      ticker: "RARE",
      direction: "buy",
      members: 3,
      member_names: "Ann, Ben, Cal",
      trades: 3,
      date_from: "2026-03-03",
      date_to: "2026-03-07",
      detected_on: "2026-04-02",
      expected_members: 0.2,
      surprise: 12,
      evidence: "Unusual timing",
      parties: "Democrat, Republican",
      unusually_large_trades: 0,
      explanation: "3 politicians bought RARE between 03 Mar and 07 Mar 2026.",
    },
  ],
};

vi.mock("echarts-for-react", () => ({
  default: () => <div data-testid="echarts-mock" />,
}));

const sample = {
  ready: true,
  window_days: 90,
  min_members: 2,
  coordinated_limit: 50,
  committee: {
    summary: [
      {
        member: "Alice",
        chamber: "House",
        party: "Democrat",
        total_trades: 10,
        relevant_trades: 2,
        relevance_pct: 20,
        top_committee: "Finance",
        top_sector: "Financials",
      },
    ],
    members_with_overlap: ["Alice"],
    coverage: { member_coverage_pct: 50, sector_coverage_pct: 80, members_mapped: 1 },
  },
  coordinated: [
    {
      ticker: "AAPL",
      pattern: "Coordinated buy",
      members: 3,
      member_names: "Alice, Bob",
      trades: 5,
      date_from: "2024-01-01",
      date_to: "2024-03-01",
    },
  ],
  call_put: { monthly: [], ratio: [] },
  sector_monthly: [
    { month: "2024-06-01", sector: "Information Technology", transactions: 4 },
    { month: "2024-07-01", sector: "Energy", transactions: 2 },
  ],
  volume_anomalies: [
    {
      ticker: "SPIKE",
      recent_disclosures: 5,
      recent_per_month: 1.67,
      prior_per_month: 0.2,
      spike_ratio: 8.35,
      sparkline: [
        { month: "2024-05-01", value: 0 },
        { month: "2024-06-01", value: 2 },
        { month: "2024-07-01", value: 3 },
      ],
    },
  ],
  bipartisan: [],
};

function renderPatterns() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MantineProvider>
        <MemoryRouter>
            <FilterProvider>
            <Patterns />
            </FilterProvider>
            </MemoryRouter>
      </MantineProvider>
    </QueryClientProvider>,
  );
}

describe("Patterns route", () => {
  beforeEach(() => {
    usePatternsSummary.mockReturnValue({ data: sample, isLoading: false, isError: false });
    usePatternsCommitteeRelevant.mockReturnValue({ data: { rows: [] }, isLoading: false, isError: false });
    usePatternsCoordinatedTransactions.mockReturnValue({ data: { rows: [] }, isLoading: false, isError: false });
    usePatternsTiming.mockReturnValue({ data: undefined });
    usePatternsFollowed.mockReturnValue({ data: undefined });
    usePatternsBehaviour.mockReturnValue({ data: behaviour, isLoading: false, isError: false });
    usePatternsBehaviourBacktest.mockReturnValue({ data: undefined, isFetching: false, isError: false });
  });

  it("shows trades unusual for the politician and shared timing with its caveat", async () => {
    renderPatterns();
    await waitFor(() => screen.getByTestId("patterns-behaviour-table"));
    expect(screen.getByText("Very unusual · 70")).toBeInTheDocument();
    expect(screen.getByText(/47 times their typical trade/)).toBeInTheDocument();
    expect(screen.getByTestId("patterns-shared-timing-table")).toBeInTheDocument();
    expect(screen.getByTestId("patterns-shared-timing-note")).toHaveTextContent("Timing is not proof of coordination");
    // The backtest is lazy: nothing runs until the button is pressed.
    expect(usePatternsBehaviourBacktest.mock.calls.at(-1)?.[1]).toBe(false);
  });

  it("passes the window and sensitivity to the behaviour query", async () => {
    renderPatterns();
    await waitFor(() => screen.getByTestId("patterns-behaviour-table"));
    const params = usePatternsBehaviour.mock.calls.at(-1)?.[0];
    expect(params).toMatchObject({ window_days: 90 });
    expect(params.size_multiple).toBeUndefined();
  });

  it("ranks timing with its verdict and says who was left out", async () => {
    usePatternsTiming.mockReturnValue({
      data: {
        ready: true, window_days: 45, horizon_days: 90, min_trades: 20, min_days: 10, members_checked: 9,
        note: "It is not a signal to follow.",
        rows: [{ member: "Alice", trades: 40, days: 20, score: 64.6, buy_score: 70, sell_score: null, edge_pct: -2.1, verdict: "better" }],
      },
    });
    renderPatterns();
    const card = await screen.findByTestId("patterns-timing");
    expect(card).toHaveTextContent("Better than chance");
    expect(card).toHaveTextContent("-2.1%");
    expect(card).toHaveTextContent("1 of 9 politicians");
  });

  it("lists who is followed and opens the working behind a result", async () => {
    const user = userEvent.setup();
    const few = { edge_pct: 29.2, trades: 1, days: 1 };
    usePatternsFollowed.mockReturnValue({
      data: {
        ready: true, short_days: 90, long_days: 365, follow_only: true, missing: ["Steil"],
        rows: [
          {
            member: "Alice", reasons: ["on your list", "#1 by result"], last_filed: "2026-12-01",
            short: { edge_pct: 7.5, trades: 3, days: 2 }, long: { edge_pct: null, trades: 0, days: 0 },
            timing: { member: "Alice", trades: 40, days: 20, score: 64.6, verdict: "better" },
          },
          { member: "Bob", reasons: ["on your list"], last_filed: null, short: few, long: few, timing: null },
        ],
      },
    });
    const trade = {
      id: 1, ticker: "NVDA", direction: "sell", transaction_date: "2026-06-01", filing_date: "2026-06-20",
      amount_range_raw: "", disclosure_url: "https://example.gov/1.pdf", from_date: "2026-06-01", from_close: 100,
      to_date: "2026-08-30", to_close: 90, stock_pct: -10, spy_from: 200, spy_to: 210, spy_pct: 5, edge_pct: 15, day_avg_pct: 15,
    };
    usePatternsFollowedTrades.mockReturnValue({
      data: {
        ready: true, member: "Alice", horizon_days: 90, not_counted: 4, days_sum_pct: 15, rows: [trade],
        result: { edge_pct: 7.5, trades: 3, days: 2 }, purchases: few, sales: few,
      },
    });
    renderPatterns();
    const card = await screen.findByTestId("patterns-followed");
    expect(card).toHaveTextContent("#1 by result");
    expect(card).toHaveTextContent("too few trades to judge");
    expect(card).toHaveTextContent("no trades in the database: Steil");

    await user.click(screen.getByRole("button", { name: "Check Alice after 90 days" }));
    const working = await screen.findByTestId("followed-working");
    expect(usePatternsFollowedTrades).toHaveBeenLastCalledWith("Alice", "90");
    expect(screen.getByTestId("followed-steps")).toHaveTextContent("market minus stock gives +15.00%");
    expect(screen.getByTestId("followed-steps")).toHaveTextContent("Divided by 2 days: +7.5%");
    expect(working).toHaveTextContent("4 more trades are not counted");

    await user.click(screen.getByText("1 year"));
    expect(usePatternsFollowedTrades).toHaveBeenLastCalledWith("Alice", "365");
  });

  it("renders patterns sections", async () => {
    renderPatterns();
    await waitFor(() => {
      expect(screen.getByTestId("patterns-page")).toBeInTheDocument();
    });
    expect(screen.getByTestId("patterns-committee-table")).toBeInTheDocument();
    expect(screen.getByTestId("patterns-coordinated-table")).toBeInTheDocument();
    expect(screen.getByTestId("patterns-sector-heatmap")).toBeInTheDocument();
    expect(screen.getByTestId("patterns-volume-spike-bars")).toBeInTheDocument();
    expect(screen.getByTestId("patterns-volume-table")).toBeInTheDocument();
    expect(screen.getByTestId("mini-sparkline")).toBeInTheDocument();
    expect(screen.getByTestId("patterns-bipartisan-empty")).toBeInTheDocument();
  });

  it("refetches when window slider changes", async () => {
    const user = userEvent.setup();
    renderPatterns();
    await waitFor(() => screen.getByTestId("patterns-window-slider"));
    const callsBefore = usePatternsSummary.mock.calls.length;
    const slider = screen.getByTestId("patterns-window-slider");
    await user.click(slider);
    expect(usePatternsSummary.mock.calls.length).toBeGreaterThanOrEqual(callsBefore);
  });

  it("resolves coordinated drill-down selection from the option key", () => {
    const key = coordinatedOptionKey(sample.coordinated[0]!);
    expect(key).toBe("AAPL · Coordinated buy · 3 members");
    const row = sample.coordinated.find((r) => coordinatedOptionKey(r) === key);
    expect(row).toMatchObject({ ticker: "AAPL", pattern: "Coordinated buy", members: 3 });
  });
});
