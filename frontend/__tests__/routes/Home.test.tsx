import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi, beforeEach } from "vitest";

import { FilterProvider } from "@/components/FilterContext";
import { Home } from "@/routes/Home";

const useHomeSummary = vi.fn();
const useTickerDrilldown = vi.fn();
const useTickerPriceOverlay = vi.fn();
const useDemoStatusMock = vi.fn();

vi.mock("@/api/home", () => ({
  useHomeSummary: (...args: unknown[]) => useHomeSummary(...args),
  netTradeCsvUrl: () => "/api/home/net_trade.csv?lookback=1",
}));

// Off-demo by default: useDemoLock (and therefore the CSV-download gating)
// only kicks in when a test opts a demo status in.
vi.mock("@/api/demo", () => ({
  useDemoStatus: () => useDemoStatusMock(),
}));

vi.mock("@/api/tickerDrilldown", () => ({
  useTickerDrilldown: (...args: unknown[]) => useTickerDrilldown(...args),
}));

vi.mock("@/api/tickers", () => ({
  useTickerPriceOverlay: (...args: unknown[]) => useTickerPriceOverlay(...args),
}));

vi.mock("echarts-for-react", () => ({
  default: ({ "data-testid": testId }: { "data-testid"?: string }) => (
    <div data-testid={testId ?? "echarts-mock"} />
  ),
}));

const sampleData = {
  ready: true,
  hero: {
    transaction_source: "sqlite",
    review_source: "sqlite",
    total_transactions: 100,
    total_members: 10,
    tracked_tickers: 5,
    open_reviews: 2,
    avg_confidence: 0.8,
    avg_confidence_label: "80%",
    active_chambers: "House, Senate",
    amount_low_total: 1000,
    amount_high_total: 5000,
    disclosed_range: "$1K – $5K",
    coverage_from: "2024-01-01",
    coverage_to: "2024-12-31",
    latest_filing: "2024-12-01",
  },
  kpis: [
    {
      key: "transactions",
      label: "Transactions",
      value: 100,
      detail: "Rows",
      sparkline: [10, 11],
      delta: "+1 vs prior month",
    },
  ],
  latest_transactions: [
    {
      member: "Alice",
      chamber: "House",
      party: "D",
      ticker: "AAPL",
      issuer_name: "Apple Inc.",
      transaction_type_label: "Buy",
      transaction_date: "2024-06-01",
      amount_range_raw: "$1K – $15K",
      filing_date: "2024-06-15",
      disclosure_url: "",
    },
    {
      member: "Bob",
      chamber: "House",
      party: "R",
      ticker: "",
      transaction_type_label: "Buy",
      transaction_date: "2024-06-02",
      amount_range_raw: "$1K – $15K",
      filing_date: "2024-06-16",
      disclosure_url: "",
    },
    {
      member: "Carol",
      chamber: "Senate",
      party: "D",
      ticker: "MSFT",
      issuer_name: "Microsoft Corp.",
      transaction_type_label: "Sell (partial)",
      transaction_date: "2024-06-03",
      amount_range_raw: "$50,001 - $100,000",
      filing_date: "2024-06-17",
      disclosure_url: "",
    },
    {
      member: "Dan",
      chamber: "House",
      party: "R",
      ticker: "TSLA",
      issuer_name: "Tesla, Inc.",
      transaction_type_label: "Buy",
      transaction_date: "2024-05-28",
      amount_range_raw: "$1,001 - $15,000",
      filing_date: "2024-06-10",
      disclosure_url: "",
    },
  ],
  breakdown: {
    by_chamber: [{ chamber: "House", transactions: 80 }],
    by_type: [{ transaction_type_label: "Buy", transactions: 60 }],
  },
  monthly_activity: [
    {
      month: "2024-06",
      transactions: 10,
      buy: 6,
      sell: 3,
      other: 1,
      amount_low: 100,
      amount_high: 500,
    },
  ],
  top_members: [{ member: "Alice", transactions: 20, amount_low: 100, amount_high: 500, disclosed_range: "$100 – $500" }],
  top_tickers: [{ ticker: "AAPL", transactions: 15, amount_low: 100, amount_high: 500, disclosed_range: "$100 – $500" }],
  members_leaderboard: [
    {
      member: "Alice",
      trades: 20,
      tickers: 5,
      amount_low: 100,
      amount_high: 500,
      chamber: "House",
      party: "Democrat",
      state: "CA",
    },
  ],
  net_trade_amounts: [
    {
      ticker: "AAPL",
      first_trade: "2024-01-01",
      last_trade: "2024-06-01",
      direction: "Net buying",
      net_amount: 1000,
      net_label: "$1.0K",
      buy_label: "$2.0K",
      sell_label: "$1.0K",
      trades: 5,
    },
  ],
  tickers_available: ["AAPL", "MSFT"],
};

function renderHome(initialEntries = ["/"]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MantineProvider>
        <MemoryRouter initialEntries={initialEntries}>
            <FilterProvider>
            <Home />
            </FilterProvider>
            </MemoryRouter>
      </MantineProvider>
    </QueryClientProvider>,
  );
}

describe("Home route", () => {
  beforeEach(() => {
    useHomeSummary.mockReset();
    useTickerDrilldown.mockReset();
    useTickerPriceOverlay.mockReset();
    useDemoStatusMock.mockReset();
    useDemoStatusMock.mockReturnValue({ data: { enabled: false } });
    useTickerDrilldown.mockReturnValue({
      data: {
        ticker_timeline: [],
        ticker_cumulative: { ticker: "", members: [], truncated: false, rows: [] },
      },
      isLoading: false,
      isError: false,
    });
    useTickerPriceOverlay.mockReturnValue({
      data: { ticker: "AAPL", ready: false, bars: [], trades: [] },
      isLoading: false,
      isError: false,
    });
  });

  it("shows loading state", () => {
    useHomeSummary.mockReturnValue({ data: undefined, isLoading: true, isError: false });
    renderHome();
    expect(screen.getByTestId("page-loading")).toBeInTheDocument();
  });

  it("keeps filing details and charts available when switching chambers", async () => {
    useHomeSummary.mockReturnValue({
      data: {
        ...sampleData,
        filing_activity: {
          all_time_trades: 100,
          coverage: { members: 5, filings: 2, first_filing: "2024-06-15", latest_filing: "2024-06-17" },
          timeliness: {
            deadline_days: 45, dated_trades: 10, late_trades: 1, late_share_label: "10%", median_delay_days: 20,
            late_filers: [{ member: "Carol", trades: 2, late_trades: 1, worst_days_late: 9 }],
          },
          reports: [{
            member: "Carol", chamber: "Senate", party: "Democrat", state: "CA", doc_id: "s1",
            filing_date: "2024-06-17", traded_from: "2024-06-03", traded_to: "2024-06-03",
            disclosure_url: "", trades: 2, tickers: 1, disclosed_range: "$15K",
          }],
        },
      },
      isLoading: false,
      isError: false,
    });
    renderHome(["/?lookback=2&quarters=1,2"]);
    const user = userEvent.setup();
    const switcher = within(screen.getByTestId("home-chamber-control"));
    await user.click(switcher.getByRole("radio", { name: "Senate" }));

    const scope = { chamber: "senate", lookback: "2y", quarters: "1,2" };
    expect(useHomeSummary).toHaveBeenLastCalledWith(scope);
    expect(useTickerDrilldown).toHaveBeenLastCalledWith("AAPL", scope);
    expect(useTickerPriceOverlay).toHaveBeenLastCalledWith("AAPL", scope);
    expect(screen.getByTestId("kpi-tile-late")).toHaveTextContent("10%");
    expect(screen.getByTestId("home-filing-row")).toHaveTextContent("D-CA");
    expect(screen.getByTestId("home-late-row")).toHaveTextContent("9 days late");
    expect(screen.getByTestId("home-filings")).toHaveTextContent("accept its terms");
    expect(screen.getByTestId("home-latest-sort-filing_date")).toHaveTextContent("Filed");
    expect(screen.getByTestId("home-net-trade")).toBeInTheDocument();
    expect(screen.getByTestId("home-top-members")).toBeInTheDocument();
    expect(screen.getByTestId("home-top-tickers")).toBeInTheDocument();

    await user.click(switcher.getByRole("radio", { name: "House" }));
    expect(useHomeSummary).toHaveBeenLastCalledWith({ ...scope, chamber: "house" });
    await user.click(switcher.getByRole("radio", { name: "Both chambers" }));
    expect(useHomeSummary).toHaveBeenLastCalledWith({ ...scope, chamber: "both" });
  });

  it("renders hero and KPI strip when data resolves", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    await waitFor(() => {
      expect(screen.getByTestId("home-page")).toBeInTheDocument();
    });
    expect(screen.getByTestId("home-hero")).toBeInTheDocument();
    const kpi = screen.getByTestId("kpi-tile-transactions");
    expect(within(kpi).getByText("+1 vs prior month")).toBeInTheDocument();
    expect(within(kpi).getByTestId("mini-sparkline")).toBeInTheDocument();
  });

  it("renders the members leaderboard with a clickable link to the profile", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    await waitFor(() => {
      expect(screen.getByTestId("home-leaderboard-table")).toBeInTheDocument();
    });
    const row = screen.getByTestId("home-leaderboard-row");
    const link = within(row).getByRole("link", { name: "Alice" });
    expect(link).toHaveAttribute("href", "/members?member=Alice");
  });

  it("does not call drilldown hook until ticker is available", () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    expect(useTickerDrilldown).toHaveBeenCalledWith("AAPL", expect.any(Object));
    expect(useTickerPriceOverlay).toHaveBeenCalledWith("AAPL", expect.any(Object));
  });

  it("links Open on Tickers to the selected drill-down symbol", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    const user = userEvent.setup();
    renderHome();
    await waitFor(() => {
      expect(screen.getByTestId("home-drilldown")).toBeInTheDocument();
    });
    await user.click(within(screen.getByTestId("home-drilldown")).getByText("Ticker drill-down"));
    await waitFor(() => {
      expect(screen.getByTestId("home-open-tickers")).toBeInTheDocument();
    });
    expect(screen.getByTestId("home-open-tickers")).toHaveAttribute("href", "/tickers?ticker=AAPL");
    expect(screen.getByTestId("home-drilldown-tickers-link")).toHaveAttribute("href", "/tickers");
  });

  it("renders the price overlay when Polygon bars are available", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    useTickerPriceOverlay.mockReturnValue({
      data: {
        ticker: "AAPL",
        ready: true,
        bars: [{ date: "2024-06-01", close: 190 }],
        trades: [
          {
            transaction_date: "2024-06-02",
            y: 191,
            member: "Alice",
            transaction_type: "P",
            transaction_type_label: "Buy",
          },
        ],
      },
      isLoading: false,
      isError: false,
    });
    const user = userEvent.setup();
    renderHome();
    await waitFor(() => screen.getByTestId("home-drilldown"));
    await user.click(within(screen.getByTestId("home-drilldown")).getByText("Ticker drill-down"));
    await waitFor(() => {
      expect(screen.getByTestId("home-price-overlay")).toBeInTheDocument();
    });
    expect(screen.queryByTestId("home-no-polygon")).not.toBeInTheDocument();
  });

  it("shows the no-Polygon fallback when cache is empty", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    const user = userEvent.setup();
    renderHome();
    await waitFor(() => screen.getByTestId("home-drilldown"));
    await user.click(within(screen.getByTestId("home-drilldown")).getByText("Ticker drill-down"));
    await waitFor(() => {
      expect(screen.getByTestId("home-no-polygon")).toBeInTheDocument();
    });
  });

  it("renders the latest activity table with issuer name next to the ticker", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    await waitFor(() => {
      expect(screen.getByTestId("home-latest-table")).toBeInTheDocument();
    });
    const table = screen.getByTestId("home-latest-table");
    expect(within(table).getByText("AAPL")).toBeInTheDocument();
    expect(within(table).getByText("Apple Inc.")).toBeInTheDocument();
    expect(within(table).getByText("—")).toBeInTheDocument();
  });

  it("toggles net trade chart/table and enables CSV only in table view", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome(["/?net_view=chart"]);
    const user = userEvent.setup();
    expect(screen.getByTestId("net-trade-chart")).toBeInTheDocument();
    expect(screen.getByTestId("home-net-download")).toHaveAttribute("data-disabled", "true");
    await user.click(screen.getByText("Table"));
    expect(screen.getByTestId("home-net-table")).toBeInTheDocument();
    expect(screen.getByTestId("home-net-download")).not.toHaveAttribute("data-disabled", "true");
    const tickerLink = within(screen.getByTestId("home-net-table")).getByRole("link", {
      name: "AAPL",
    });
    expect(tickerLink).toHaveAttribute("href", "/tickers?ticker=AAPL");
  });

  it("renders a clickable ticker link that navigates to the Tickers page", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    await waitFor(() => {
      expect(screen.getByTestId("home-latest-table")).toBeInTheDocument();
    });
    const aaplLinks = screen.getAllByTestId("home-latest-ticker");
    expect(aaplLinks.length).toBeGreaterThan(0);
    // The AAPL ticker row should link to /tickers?ticker=AAPL.
    const aaplLink = aaplLinks.find((el) => el.textContent === "AAPL");
    expect(aaplLink).toBeDefined();
    expect(aaplLink).toHaveAttribute("href", "/tickers?ticker=AAPL");
  });

  it("color-codes the Type badge: buy rows render distinctly from sell rows", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    await waitFor(() => {
      expect(screen.getByTestId("home-latest-table")).toBeInTheDocument();
    });
    const typeBadges = screen.getAllByTestId("home-latest-type");
    const buys = typeBadges.filter((b) => b.getAttribute("data-direction") === "buy");
    const sells = typeBadges.filter((b) => b.getAttribute("data-direction") === "sell");
    expect(buys.length).toBeGreaterThan(0);
    expect(sells.length).toBeGreaterThan(0);
    // Mantine maps the `color` prop to a CSS variable on the Badge root. The
    // buy/sell badges should differ in either className, data attributes, or
    // inline style — assert they are not byte-identical.
    const firstBuy = buys[0];
    const firstSell = sells[0];
    expect(firstBuy).toBeDefined();
    expect(firstSell).toBeDefined();
    const buySig = `${firstBuy!.className}|${firstBuy!.getAttribute("data-direction") ?? ""}|${
      firstBuy!.getAttribute("style") ?? ""
    }`;
    const sellSig = `${firstSell!.className}|${firstSell!.getAttribute("data-direction") ?? ""}|${
      firstSell!.getAttribute("style") ?? ""
    }`;
    expect(buySig).not.toBe(sellSig);
  });

  it("emphasises larger disclosed ranges through the badge background", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    await waitFor(() => {
      expect(screen.getByTestId("home-latest-table")).toBeInTheDocument();
    });
    const rows = screen.getAllByTestId("home-latest-row");
    const danRow = rows.find((r) => r.textContent?.includes("Dan"));
    const carolRow = rows.find((r) => r.textContent?.includes("Carol"));
    expect(danRow).toBeDefined();
    expect(carolRow).toBeDefined();
    // Carol's range high is $100,000; Dan's high is $15,000.
    const carolBadge = within(carolRow!).getByTestId("home-latest-type");
    const danBadge = within(danRow!).getByTestId("home-latest-type");
    const carolTint = Number.parseFloat(carolBadge.style.getPropertyValue("--home-trade-emphasis"));
    const danTint = Number.parseFloat(danBadge.style.getPropertyValue("--home-trade-emphasis"));
    expect(carolTint).toBeGreaterThan(danTint);
    expect(danBadge.style.opacity).toBe("");
  });

  it("respects the Rows size selector", async () => {
    const manyRows = Array.from({ length: 100 }, (_, i) => ({
      member: `Member ${i}`,
      chamber: "House",
      party: "D",
      ticker: "AAPL",
      issuer_name: "Apple Inc.",
      transaction_type_label: i % 2 === 0 ? "Buy" : "Sell",
      transaction_date: `2024-06-${String((i % 28) + 1).padStart(2, "0")}`,
      amount_range_raw: "$1K – $15K",
      filing_date: "2024-06-15",
      disclosure_url: "",
    }));
    useHomeSummary.mockReturnValue({
      data: { ...sampleData, latest_transactions: manyRows },
      isLoading: false,
      isError: false,
    });
    renderHome();
    const user = userEvent.setup();
    await waitFor(() => {
      expect(screen.getByTestId("home-latest-table")).toBeInTheDocument();
    });
    expect(screen.getAllByTestId("home-latest-row")).toHaveLength(25);
    await user.click(screen.getByRole("radio", { name: "50" }));
    expect(screen.getAllByTestId("home-latest-row")).toHaveLength(50);
    await user.click(screen.getByRole("radio", { name: "75" }));
    expect(screen.getAllByTestId("home-latest-row")).toHaveLength(75);
    await user.click(screen.getByRole("radio", { name: "100" }));
    expect(screen.getAllByTestId("home-latest-row")).toHaveLength(100);
    await user.click(screen.getByRole("radio", { name: "25" }));
    expect(screen.getAllByTestId("home-latest-row")).toHaveLength(25);
  });

  it("colors the Range cell by trade direction", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    await waitFor(() => {
      expect(screen.getByTestId("home-latest-table")).toBeInTheDocument();
    });
    const ranges = screen.getAllByTestId("home-latest-range");
    const buyRange = ranges.find((el) => el.getAttribute("data-direction") === "buy");
    const sellRange = ranges.find((el) => el.getAttribute("data-direction") === "sell");
    expect(buyRange).toBeDefined();
    expect(sellRange).toBeDefined();
    expect(buyRange).toHaveClass("home-trade-amount");
    expect(sellRange).toHaveClass("home-trade-amount");
  });

  it("sorts the latest table by member when the Member header is clicked", async () => {
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome();
    const user = userEvent.setup();
    await waitFor(() => {
      expect(screen.getByTestId("home-latest-table")).toBeInTheDocument();
    });
    await user.click(screen.getByTestId("home-latest-sort-member"));
    let memberCells = screen
      .getAllByTestId("home-latest-row")
      .map((row) => row.querySelector("td a")?.textContent);
    // Default sort key is transaction_date desc, then we click Member once -> asc.
    expect(memberCells).toEqual(["Alice", "Bob", "Carol", "Dan"]);
    // Click again -> desc.
    await user.click(screen.getByTestId("home-latest-sort-member"));
    memberCells = screen
      .getAllByTestId("home-latest-row")
      .map((row) => row.querySelector("td a")?.textContent);
    expect(memberCells).toEqual(["Dan", "Carol", "Bob", "Alice"]);
  });

  it("blocks navigation and shows a hint on a locked CSV download in the demo", async () => {
    useDemoStatusMock.mockReturnValue({
      data: {
        enabled: true,
        locked: [
          { feature: "csv_export", label: "CSV downloads", message: "CSV needs full access." },
        ],
      },
    });
    useHomeSummary.mockReturnValue({ data: sampleData, isLoading: false, isError: false });
    renderHome(["/?net_view=table"]);
    await waitFor(() => {
      expect(screen.getByTestId("home-net-table")).toBeInTheDocument();
    });
    const link = screen.getByTestId("home-net-download");
    const clickEvent = new MouseEvent("click", { bubbles: true, cancelable: true });
    link.dispatchEvent(clickEvent);
    expect(clickEvent.defaultPrevented).toBe(true);
    expect(screen.getByTestId("home-net-download-lock-hint")).toBeInTheDocument();
  });
});
