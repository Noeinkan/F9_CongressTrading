import { MantineProvider } from "@mantine/core";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DirectionBadge } from "@/components/DirectionBadge";
import { ScanHolds } from "@/components/ScanHolds";

const useScanHolds = vi.fn();
const approve = vi.fn();
const dismiss = vi.fn();
const demoStatus = vi.fn();

vi.mock("@/api/demo", () => ({ useDemoStatus: () => demoStatus() }));
vi.mock("@/api/scans", () => ({
  useScanHolds: (...args: unknown[]) => useScanHolds(...args),
  useApproveScanHold: () => ({ mutateAsync: approve, isPending: false }),
  useDismissScanHold: () => ({ mutateAsync: dismiss, isPending: false }),
}));

const row = {
  id: 7,
  reason: "buy/sell box unclear",
  source_page: 3,
  transaction_date: "2025-08-01",
  owner_type: "spouse",
  asset_name_raw: "APPLE INC",
  transaction_type: "P",
  amount_range_raw: "$1,001 - $15,000",
  member: "Hon. Paper Filer",
  filing_date: "2025-09-01",
  doc_id: "8220001",
  pdf_url: "https://example.test/8220001.pdf#page=3",
};

function holds(...rows: (typeof row)[]) {
  useScanHolds.mockReturnValue({
    data: {
      rows,
      total: rows.length,
      limit: 25,
      offset: 0,
      trade_types: ["P", "S", "S (partial)", "E"],
      amounts: ["$1,001 - $15,000", "$15,001 - $50,000"],
    },
  });
}

function show(node: React.ReactNode) {
  return render(
    <MantineProvider>
      <MemoryRouter>{node}</MemoryRouter>
    </MantineProvider>,
  );
}

describe("ScanHolds", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    demoStatus.mockReturnValue({ data: { enabled: false } });
    approve.mockResolvedValue({ ok: true });
    dismiss.mockResolvedValue({ ok: true });
  });

  it("is hidden when nothing waits", () => {
    holds();
    show(<ScanHolds />);
    expect(screen.queryByTestId("scan-holds-card")).not.toBeInTheDocument();
  });

  it("links to the PDF page and confirms the corrected values", async () => {
    holds(row);
    show(<ScanHolds />);
    expect(screen.getByRole("link", { name: "PDF page 3" })).toHaveAttribute("href", row.pdf_url);
    const asset = screen.getByRole("textbox", { name: "Asset name" });
    await userEvent.clear(asset);
    await userEvent.type(asset, "Apple Inc");
    await userEvent.click(screen.getByTestId("scan-approve-7"));
    await waitFor(() =>
      expect(approve).toHaveBeenCalledWith({
        id: 7,
        values: {
          asset_name: "Apple Inc",
          transaction_date: "2025-08-01",
          transaction_type: "P",
          amount_range: "$1,001 - $15,000",
          owner_type: "spouse",
        },
      }),
    );
  });

  it("cannot confirm a row with a missing field, but can discard it", async () => {
    holds({ ...row, transaction_type: "" });
    show(<ScanHolds />);
    expect(screen.getByTestId("scan-approve-7")).toBeDisabled();
    await userEvent.click(screen.getByTestId("scan-dismiss-7"));
    expect(dismiss).toHaveBeenCalledWith(7);
  });
});

describe("scanned mark", () => {
  it("shows only on trades read from a scan", () => {
    const { unmount } = show(<DirectionBadge label="Buy" readFrom="scan" />);
    expect(screen.getByTestId("scanned-mark")).toHaveTextContent("Scanned");
    unmount();
    show(<DirectionBadge label="Buy" readFrom="" />);
    expect(screen.queryByTestId("scanned-mark")).not.toBeInTheDocument();
  });
});
