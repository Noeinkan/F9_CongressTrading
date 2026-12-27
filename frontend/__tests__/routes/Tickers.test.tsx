import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FilterProvider } from "@/components/FilterContext";
import { Tickers } from "@/routes/Tickers";

const useTickersList = vi.fn();
const useTickerProfile = vi.fn();
const useTickerPriceOverlay = vi.fn();
const useTickerMemberTimeline = vi.fn();
const useTickerCumulativeExposure = vi.fn();

vi.mock("@/api/tickers", () => ({
  useTickersList: (...args: unknown[]) => useTickersList(...args),
  useTickerProfile: (...args: unknown[]) => useTickerProfile(...args),
  useTickerPriceOverlay: (...args: unknown[]) => useTickerPriceOverlay(...args),
  useTickerMemberTimeline: (...args: unknown[]) => useTickerMemberTimeline(...args),
  useTickerCumulativeExposure: (...args: unknown[]) => useTickerCumulativeExposure(...args),
}));

const usePatternsTiming = vi.fn();

vi.mock("@/api/patterns", () => ({
  usePatternsTiming: (...args: unknown[]) => usePatternsTiming(...args),
}));

const useSessionQuery = vi.fn();
const useDemoStatus = vi.fn();

vi.mock("@/api/auth", () => ({
  useSessionQuery: () => useSessionQuery(),
}));

vi.mock("@/api/demo", () => ({
  useDemoStatus: () => useDemoStatus(),
}));

vi.mock("echarts-for-react", () => ({
  default: () => <div data-testid="echarts-mock" />,
}));

function renderTickers(initialEntries = ["/?ticker=AAPL"]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MantineProvider>
        <MemoryRouter initialEntries={initialEntries}>
            <FilterProvider>
            <Tickers />
            </FilterProvider>
            </MemoryRouter>
      </MantineProvider>
    </QueryClientProvider>,
  );
}

describe("Tickers route", () => {
  beforeEach(() => {
    vi.unstubAllEnvs();
    vi.stubEnv("VITE_SEARCHFORALPHA_URL", "https://alpha.example.test/");
    vi.stubEnv("VITE_13F_URL", "http://127.0.0.1:5173");
    // Signed in: the dashboard has one account, the owner's.
    useSessionQuery.mockReturnValue({ data: { authenticated: true, auth_required: true, user: "owner" } });
    useDemoStatus.mockReturnValue({ data: { enabled: false }, isLoading: false });
    useTickersList.mockReturnValue({
      data: {
        ready: true,
        rows: [{ ticker: "AAPL" }],
        total: 1,
        page: 1,
        page_size: 200,
        total_pages: 1,
        sort: { column: "trades", order: "desc" },
        search: "",
        source: "sqlite",
      },
      isLoading: false,
      isError: false,
    });
    useTickerProfile.mockReturnValue({
      data: {
        ready: true,
        ticker: "AAPL",
        issuer: { issuer_name: "Apple Inc", ticker: "AAPL", sector: "Tech", industry: "", asset_type: "" },
        kpis: { trades: 5, members: 2, buy: 3, sell: 2, disclosed_range: "$1K – $5K" },
        disclosed_range: "$1K – $5K",
        members: [{ member: "Alice", buy: 1, sell: 0, call: 0, put: 0, exchange: 0, trades: 1, disclosed_range: "$1K", first_trade: null, last_trade: null, chamber: "House", party: "D" }],
        transactions: [],
        transactions_total: 0,
        transactions_limit: 200,
        source: "sqlite",
      },
      isLoading: false,
      isError: false,
    });
    useTickerPriceOverlay.mockReturnValue({
      data: { ready: false, ticker: "AAPL", bars: [], trades: [] },
      isLoading: false,
      isError: false,
    });
    useTickerMemberTimeline.mockReturnValue({
      data: { ticker: "AAPL", members: ["Alice"], rows: [] },
      isLoading: false,
      isError: false,
    });
    usePatternsTiming.mockReturnValue({ data: undefined });
    useTickerCumulativeExposure.mockReturnValue({
      data: { ticker: "AAPL", members: [], truncated: false, rows: [] },
      isLoading: false,
      isError: false,
    });
  });

  it("on a phone, one field opens any typed symbol", async () => {
    Element.prototype.scrollIntoView = vi.fn();
    const matchMedia = window.matchMedia;
    window.matchMedia = ((query: string) => ({
      ...matchMedia(query),
      matches: query.includes("max-width: 575.98px"),
    })) as typeof window.matchMedia;
    try {
      const user = userEvent.setup();
      renderTickers(["/?ticker=AAPL&ticker_override=TSLA"]);
      const field = screen.getByTestId("tickers-select");
      expect(field).toHaveValue("TSLA");
      await user.click(field);
      await user.type(field, "zzqq");
      await user.click(await screen.findByText("Open ZZQQ"));
      await waitFor(() => expect(field).toHaveValue("ZZQQ"));
      expect(useTickerProfile).toHaveBeenLastCalledWith("ZZQQ", expect.anything());
    } finally {
      window.matchMedia = matchMedia;
    }
  });

  it("isolates one member and shows their timing", async () => {
    Element.prototype.scrollIntoView = vi.fn();
    const base = { session: "2026-01-05", y: 90, transaction_type_label: "Buy", amount_high: 15000 };
    useTickerPriceOverlay.mockReturnValue({
      data: {
        ready: true,
        ticker: "AAPL",
        bars: [{ date: "2026-01-05", close: 90 }, { date: "2026-01-06", close: 91 }],
        trades: ["Alice", "Bob"].map((member) => ({ ...base, member, transaction_date: "2026-01-05" })),
      },
      isLoading: false,
    });
    const row = { member: "Alice", trades: 40, days: 20, score: 64.6, verdict: "better", ticker_trades: 1, ticker_score: 80 };
    usePatternsTiming.mockReturnValue({ data: { rows: [row] } });
    const user = userEvent.setup();
    renderTickers();
    expect(await screen.findByTestId("tickers-who-traded-timing")).toHaveTextContent("65");
    expect(screen.queryByTestId("price-members-summary")).toBeNull();
    await user.click(screen.getByTestId("price-members-select"));
    await user.click(await screen.findByText("Alice (1)"));
    const summary = await screen.findByTestId("price-members-summary");
    expect(summary).toHaveTextContent("Timing 65/100 over all stocks (better than chance, 40 trades)");
    expect(summary).toHaveTextContent("80/100 on AAPL (1 trade)");
    expect(within(summary).getByRole("link")).toHaveAttribute("href", "/members?member=Alice");
  });

  it("cycles tickers with prev/next arrows", async () => {
    useTickersList.mockReturnValue({
      data: {
        ready: true,
        rows: [{ ticker: "AAPL" }, { ticker: "MSFT" }, { ticker: "NVDA" }],
        total: 3,
        page: 1,
        page_size: 200,
        total_pages: 1,
        sort: { column: "trades", order: "desc" },
        search: "",
        source: "sqlite",
      },
      isLoading: false,
      isError: false,
    });
    const user = userEvent.setup();
    renderTickers(["/?ticker=AAPL"]);
    await waitFor(() => {
      expect(screen.getByTestId("tickers-nav-position")).toHaveTextContent("1 / 3");
    });
    await user.click(screen.getByTestId("tickers-next"));
    await waitFor(() => {
      expect(screen.getByTestId("tickers-nav-position")).toHaveTextContent("2 / 3");
    });
    expect(screen.getByTestId("tickers-select")).toHaveValue("MSFT");
    await user.click(screen.getByTestId("tickers-prev"));
    await waitFor(() => {
      expect(screen.getByTestId("tickers-nav-position")).toHaveTextContent("1 / 3");
    });
  });

  it("renders ticker profile sections", async () => {
    renderTickers();
    await waitFor(() => {
      expect(screen.getByTestId("tickers-page")).toBeInTheDocument();
    });
    expect(screen.getByTestId("tickers-who-traded")).toBeInTheDocument();
    expect(screen.getByTestId("tickers-cumulative")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Alice" })).toHaveAttribute(
      "href",
      "/members?member=Alice",
    );
    expect(useTickersList).toHaveBeenCalledWith(
      expect.objectContaining({ include_returns: false }),
    );
  });

  it("does not block the page shell on list load when deep-linked", async () => {
    useTickersList.mockReturnValue({
      data: undefined,
      isLoading: true,
      isError: false,
    });
    useTickerProfile.mockReturnValue({
      data: undefined,
      isLoading: true,
      isError: false,
    });
    renderTickers(["/?ticker=AAPL"]);
    await waitFor(() => {
      expect(screen.getByTestId("tickers-page")).toBeInTheDocument();
    });
    expect(screen.getByTestId("tickers-profile-loading")).toBeInTheDocument();
    expect(screen.queryByTestId("page-loading")).not.toBeInTheDocument();
  });

  it("renders 'n/a' for non-equity trades in the Trade history table", async () => {
    useTickerProfile.mockReturnValue({
      data: {
        ready: true,
        ticker: "UTWO",
        issuer: { issuer_name: "US Treasury Note 2/15/2033", ticker: "UTWO", sector: "", industry: "", asset_type: "" },
        kpis: { trades: 1, members: 1, buy: 1, sell: 0, disclosed_range: "$1K – $15K" },
        disclosed_range: "$1K – $15K",
        members: [],
        transactions: [
          {
            member: "Alice",
            chamber: "House",
            party: "D",
            ticker: "UTWO",
            transaction_type: "P",
            transaction_type_label: "Buy",
            transaction_date: "2026-03-27",
            filing_date: "2026-04-07",
            amount_low: 1000,
            amount_high: 15000,
            amount_range_raw: "$1K – $15K",
            issuer_name: "US Treasury Note 2/15/2033",
            return_pct: null,
            est_pnl_usd: null,
            is_non_equity: true,
          },
        ],
        transactions_total: 1,
        transactions_limit: 200,
        source: "sqlite",
      },
      isLoading: false,
      isError: false,
    });
    renderTickers(["/?ticker=UTWO"]);
    await waitFor(() => screen.getByTestId("tickers-trade-history-table"));
    const cell = screen.getByTestId("tickers-trade-history-return");
    expect(cell).toHaveTextContent("n/a");
    const memberLink = within(screen.getByTestId("tickers-trade-history-table")).getByRole(
      "link",
      { name: "Alice" },
    );
    expect(memberLink).toHaveAttribute("href", "/members?member=Alice");
  });

  it("links to the SearchForAlpha Lab dashboard with the active ticker", async () => {
    renderTickers();
    await waitFor(() => screen.getByTestId("tickers-page"));
    const link = screen.getByTestId("tickers-open-searchforalpha");
    expect(link).toHaveAttribute("href", "https://alpha.example.test/ticker/AAPL?from=congress");
    // Same tab: the sibling offers a "Back to Congress Trading" link.
    expect(link).not.toHaveAttribute("target");
  });

  it("links to the 13F Screener holders search with the active ticker", async () => {
    renderTickers();
    await waitFor(() => screen.getByTestId("tickers-page"));
    expect(screen.getByTestId("tickers-open-13f")).toHaveAttribute(
      "href",
      "http://127.0.0.1:5173/holdings-search?q=AAPL&from=congress",
    );
  });

  it("shows no sibling links on the public demo", async () => {
    useDemoStatus.mockReturnValue({ data: { enabled: true }, isLoading: false });
    renderTickers();
    await waitFor(() => screen.getByTestId("tickers-page"));
    expect(screen.queryByTestId("tickers-open-searchforalpha")).toBeNull();
    expect(screen.queryByTestId("tickers-open-13f")).toBeNull();
  });

  it("shows no sibling links to a visitor who is not signed in", async () => {
    useSessionQuery.mockReturnValue({ data: { authenticated: false, auth_required: true, user: null } });
    renderTickers();
    await waitFor(() => screen.getByTestId("tickers-page"));
    expect(screen.queryByTestId("tickers-open-searchforalpha")).toBeNull();
  });

  it("hides a sibling this build has no URL for", async () => {
    vi.stubEnv("VITE_13F_URL", "");
    renderTickers();
    await waitFor(() => screen.getByTestId("tickers-page"));
    expect(screen.getByTestId("tickers-open-searchforalpha")).toBeInTheDocument();
    expect(screen.queryByTestId("tickers-open-13f")).toBeNull();
  });

  it("disables the SearchForAlpha button when no ticker is selected", async () => {
    useTickersList.mockReturnValue({
      data: { ready: true, rows: [], total: 0, page: 1, page_size: 200, total_pages: 1, sort: { column: "trades", order: "desc" }, search: "", source: "sqlite" },
      isLoading: false,
      isError: false,
    });
    renderTickers(["/"]);
    await waitFor(() => screen.getByTestId("tickers-page"));
    const link = screen.getByTestId("tickers-open-searchforalpha");
    expect(link).toHaveAttribute("href", "https://alpha.example.test/?from=congress");
    expect(link).toHaveAttribute("data-disabled", "true");
    expect(link).toHaveAttribute("aria-disabled", "true");
  });

  it("filters the trade history table by amount-range bucket", async () => {
    useTickerProfile.mockReturnValue({
      data: {
        ready: true,
        ticker: "AAPL",
        issuer: { issuer_name: "Apple Inc", ticker: "AAPL", sector: "Tech", industry: "", asset_type: "" },
        kpis: { trades: 3, members: 2, buy: 2, sell: 1, disclosed_range: "$1K – $1M" },
        disclosed_range: "$1K – $1M",
        members: [],
        transactions: [
          {
            member: "Alice",
            chamber: "House",
            party: "D",
            ticker: "AAPL",
            transaction_type: "P",
            transaction_type_label: "Buy",
            transaction_date: "2026-01-10",
            filing_date: "2026-01-20",
            amount_low: 1000,
            amount_high: 15000,
            amount_range_raw: "$1K – $15K",
            issuer_name: "Apple Inc",
            return_pct: 0.05,
            est_pnl_usd: 250,
            is_non_equity: false,
          },
          {
            member: "Bob",
            chamber: "Senate",
            party: "R",
            ticker: "AAPL",
            transaction_type: "S",
            transaction_type_label: "Sell",
            transaction_date: "2026-02-05",
            filing_date: "2026-02-15",
            amount_low: 500001,
            amount_high: 1000000,
            amount_range_raw: "$500K – $1M",
            issuer_name: "Apple Inc",
            return_pct: 0.12,
            est_pnl_usd: 90000,
            is_non_equity: false,
          },
          {
            member: "Carol",
            chamber: "House",
            party: "D",
            ticker: "AAPL",
            transaction_type: "P",
            transaction_type_label: "Buy",
            transaction_date: "2026-03-01",
            filing_date: "2026-03-12",
            amount_low: 250001,
            amount_high: 500000,
            amount_range_raw: "$250K – $500K",
            issuer_name: "Apple Inc",
            return_pct: -0.02,
            est_pnl_usd: -8000,
            is_non_equity: false,
          },
        ],
        transactions_total: 3,
        transactions_limit: 200,
        source: "sqlite",
      },
      isLoading: false,
      isError: false,
    });
    const user = userEvent.setup();
    renderTickers();
    await waitFor(() => screen.getByTestId("tickers-trade-history-table"));
    expect(screen.getAllByTestId("tickers-trade-history-row")).toHaveLength(3);

    // Open the filter accordion and pick the $500K – $1M bucket.
    await user.click(
      screen.getByRole("button", { name: /Filter by disclosed amount range/i }),
    );
    await user.click(
      screen.getByTestId("tickers-amount-range-filter-item-500k-1m"),
    );

    const rows = screen.getAllByTestId("tickers-trade-history-row");
    expect(rows).toHaveLength(1);
    const onlyRow = rows[0]!;
    expect(within(onlyRow).getByText("Bob")).toBeInTheDocument();
    expect(within(onlyRow).getByText("$500K – $1M")).toBeInTheDocument();

    // Clear filter -> all rows return.
    await user.click(screen.getByTestId("tickers-amount-range-filter-reset"));
    expect(screen.getAllByTestId("tickers-trade-history-row")).toHaveLength(3);
  });
});
