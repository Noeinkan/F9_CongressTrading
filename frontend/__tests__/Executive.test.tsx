import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FilterProvider } from "@/components/FilterContext";
import { Executive } from "@/routes/Executive";

const useExecutiveFilers = vi.fn();
const useExecutiveFilings = vi.fn();
const useExecutiveHoldings = vi.fn();
const useExecutiveTransactions = vi.fn();

vi.mock("@/api/executive", () => ({
  useExecutiveFilers: (...args: unknown[]) => useExecutiveFilers(...args),
  useExecutiveFilings: (...args: unknown[]) => useExecutiveFilings(...args),
  useExecutiveHoldings: (...args: unknown[]) => useExecutiveHoldings(...args),
  useExecutiveTransactions: (...args: unknown[]) => useExecutiveTransactions(...args),
}));

const sampleFiler = {
  filer_name: "Donald J. Trump",
  latest_filing_date: "2024-08-15",
  filing_count: 3,
  transaction_count: 12,
};

const sampleFiling = {
  filing_type: "278-T",
  filing_date: "2024-08-15",
  doc_id: "oge-2024-q2-trump",
  source_url: "https://oge.example/2024-q2.pdf",
  raw_document_path: "data/raw/executive/trump-2024-q2.pdf",
  transaction_count: 4,
};

const sampleTransaction = {
  chamber: "Executive",
  member: "Donald J. Trump",
  filing_type: "278-T",
  filing_date: "2024-08-15",
  transaction_date: "2024-07-30",
  asset_name_raw: "Apple Inc Common Stock",
  asset_name_normalized: "Apple Inc.",
  asset_type: "Stock",
  issuer_name: "Apple Inc.",
  ticker: "AAPL",
  sector: "Technology",
  industry: "Consumer Electronics",
  transaction_type: "P",
  transaction_type_label: "Buy",
  amount_low: 50001,
  amount_high: 100000,
  amount_range_raw: "$50,001 – $100,000",
  confidence_score: 0.95,
  review_status: "approved",
  source_url: "https://oge.example/2024-q2.pdf",
  raw_document_path: "data/raw/executive/trump-2024-q2.pdf",
  disclosure_url: "https://oge.example/2024-q2.pdf#tx-1",
  doc_id: "oge-2024-q2-trump",
};

const loadedMocks = () => {
  useExecutiveFilers.mockReturnValue({
    data: [sampleFiler],
    isLoading: false,
    isError: false,
  });
  useExecutiveFilings.mockReturnValue({
    data: [sampleFiling],
    isLoading: false,
    isError: false,
  });
  useExecutiveHoldings.mockReturnValue({
    data: [
      {
        asset_name: "Trump Tower",
        value_range: "$5,000,001 – $25,000,000",
        owner_type: "filer",
        asset_type: "Real Estate",
        source_url: "https://oge.example/2024-278e.pdf",
        filing_date: "2024-06-30",
      },
    ],
    isLoading: false,
    isError: false,
  });
  useExecutiveTransactions.mockReturnValue({
    data: {
      rows: [sampleTransaction],
      total: 1,
      summary: {
        ready: true,
        buy_count: 1,
        sell_count: 0,
        exchange_count: 0,
        amount_high_total: 100000,
        amount_high_label: "$100.0K",
      },
      monthly_timeline: [
        {
          month: "2024-07-01",
          count: 1,
          transactions: 1,
          buy: 1,
          sell: 0,
          other: 0,
          amount_low: 50001,
          amount_high: 100000,
        },
      ],
      by_owner_type: { filer: { count: 1, amount_high_total: 100000, amount_high_label: "$100.0K" } },
    },
    isLoading: false,
    isError: false,
  });
};

const emptyMocks = () => {
  useExecutiveFilers.mockReturnValue({
    data: [],
    isLoading: false,
    isError: false,
  });
  useExecutiveFilings.mockReturnValue({
    data: [],
    isLoading: false,
    isError: false,
  });
  useExecutiveHoldings.mockReturnValue({
    data: [],
    isLoading: false,
    isError: false,
  });
  useExecutiveTransactions.mockReturnValue({
    data: { rows: [], total: 0 },
    isLoading: false,
    isError: false,
  });
};

function renderExecutive(initialEntries = ["/executive"]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MantineProvider>
        <MemoryRouter initialEntries={initialEntries}>
          <FilterProvider>
            <Executive />
          </FilterProvider>
        </MemoryRouter>
      </MantineProvider>
    </QueryClientProvider>,
  );
}

describe("Executive route", () => {
  beforeEach(() => {
    useExecutiveFilers.mockReset();
    useExecutiveFilings.mockReset();
    useExecutiveHoldings.mockReset();
    useExecutiveTransactions.mockReset();
    loadedMocks();
  });

  it("renders the header card with filer info and a link to the source filing", async () => {
    renderExecutive();
    await waitFor(() => {
      expect(screen.getByTestId("executive-page")).toBeInTheDocument();
    });
    const header = screen.getByTestId("executive-header");
    expect(within(header).getByText("Donald J. Trump")).toBeInTheDocument();
    expect(within(header).getByText("15/08/2024")).toBeInTheDocument();
    expect(within(header).getByText(/3 filings/)).toBeInTheDocument();
    expect(within(header).getByText(/12 transactions/)).toBeInTheDocument();
    const link = screen.getByTestId("executive-source-link");
    expect(link).toHaveAttribute("href", "https://oge.example/2024-q2.pdf");
  });

  it("renders the transactions table with the mock row data", async () => {
    renderExecutive();
    await waitFor(() => {
      expect(screen.getByTestId("executive-tx-table")).toBeInTheDocument();
    });
    const rows = screen.getAllByTestId("executive-tx-row");
    expect(rows).toHaveLength(1);
    const table = screen.getByTestId("executive-tx-table");
    expect(within(table).getByText("Apple Inc Common Stock")).toBeInTheDocument();
    expect(within(table).getByText("Buy")).toBeInTheDocument();
    expect(within(table).getByText("AAPL")).toBeInTheDocument();
    expect(within(table).getByText("approved")).toBeInTheDocument();
  });

  it("exposes the transaction-type filters; the period comes from the top bar", async () => {
    renderExecutive();
    await waitFor(() => {
      expect(screen.getByTestId("executive-type-filter")).toBeInTheDocument();
    });
    expect(screen.queryByTestId("executive-lookback")).not.toBeInTheDocument();
    expect(screen.getByTestId("executive-type-filter")).toBeInTheDocument();
    expect(screen.getByTestId("executive-filing-filter")).toBeInTheDocument();
    expect(screen.getByTestId("executive-owner-filter")).toBeInTheDocument();
  });

  it("renders holdings table from the holdings API payload", async () => {
    renderExecutive();
    await waitFor(() => {
      expect(screen.getByTestId("executive-holdings-table")).toBeInTheDocument();
    });
    expect(screen.getByText("Trump Tower")).toBeInTheDocument();
    expect(screen.getAllByTestId("executive-holdings-row")).toHaveLength(1);
  });

  it("keeps All time lookback and passes null lookback to the API", async () => {
    renderExecutive(["/executive?lookback=all"]);
    await waitFor(() => {
      expect(screen.getByTestId("executive-page")).toBeInTheDocument();
    });
    const withAll = useExecutiveTransactions.mock.calls.find((call) => {
      const p = call[0] as { lookback?: string | null } | undefined;
      return p != null && p.lookback === null;
    });
    expect(withAll).toBeTruthy();
  });

  it("passes the shared time frame from the URL to the API", async () => {
    renderExecutive(["/executive?lookback=6m"]);
    await waitFor(() => {
      expect(screen.getByTestId("executive-page")).toBeInTheDocument();
    });
    const with6m = useExecutiveTransactions.mock.calls.find((call) => {
      const p = call[0] as { lookback?: string | null } | undefined;
      return p?.lookback === "6m";
    });
    expect(with6m).toBeTruthy();
  });

  it("renders monthly activity and owner charts when analytics are present", async () => {
    renderExecutive();
    await waitFor(() => {
      expect(screen.getByTestId("executive-monthly-card")).toBeInTheDocument();
    });
    expect(screen.getByTestId("executive-owner-card")).toBeInTheDocument();
    expect(screen.getByTestId("executive-kpi-strip")).toBeInTheDocument();
  });

  it("renders an empty state when the API returns no filers and no filings", async () => {
    emptyMocks();
    renderExecutive();
    await waitFor(() => {
      expect(screen.getByTestId("executive-empty")).toBeInTheDocument();
    });
    expect(screen.getByTestId("executive-empty")).toHaveTextContent(
      /No Executive filings ingested yet/,
    );
    expect(screen.queryByTestId("executive-tx-table")).not.toBeInTheDocument();
  });

  it("explains OCR re-ingest when filings exist but transactions are empty", async () => {
    useExecutiveFilers.mockReturnValue({
      data: [{ ...sampleFiler, transaction_count: 0 }],
      isLoading: false,
      isError: false,
    });
    useExecutiveFilings.mockReturnValue({
      data: [{ ...sampleFiling, transaction_count: 0 }],
      isLoading: false,
      isError: false,
    });
    useExecutiveHoldings.mockReturnValue({ data: [], isLoading: false, isError: false });
    useExecutiveTransactions.mockReturnValue({
      data: {
        rows: [],
        total: 0,
        summary: { ready: false },
        monthly_timeline: [],
        by_owner_type: {},
      },
      isLoading: false,
      isError: false,
    });
    renderExecutive();
    await waitFor(() => {
      expect(screen.getByTestId("executive-tx-empty-hint")).toBeInTheDocument();
    });
    expect(screen.getByTestId("executive-tx-empty-hint")).toHaveTextContent(/force-reparse/);
  });
});
