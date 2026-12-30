import { MantineProvider } from "@mantine/core";
import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AfterDisclosure } from "@/components/AfterDisclosure";

const useMemberAfterDisclosure = vi.fn();
vi.mock("@/api/members", () => ({
  useMemberAfterDisclosure: (...args: unknown[]) => useMemberAfterDisclosure(...args),
}));

const luck = { edge_pct: 1.15, ahead_pct: 51, filing_days: 21, shares: 640, verdict: "could_be_luck" };
const few = { edge_pct: null, ahead_pct: null, filing_days: 3, shares: 4, verdict: "too_few" };
const data = {
  ready: true,
  member: "Ann",
  cost_pct: 0.4,
  min_filing_days: 6,
  first_filed: "2025-02-10",
  last_filed: "2026-12-10",
  tickers_without_prices: 2,
  everyone: { as_of: "2026-12-30", results: 398, stand_out: 7, luck_low: 3, luck_high: 13 },
  rows: [{ days: 7, purchases: luck, sales: few }],
};

const show = () =>
  render(
    <MantineProvider>
      <AfterDisclosure member="Ann" />
    </MantineProvider>,
  );

describe("AfterDisclosure", () => {
  beforeEach(() => useMemberAfterDisclosure.mockReturnValue({ data, isError: false }));

  it("puts the verdict beside the figure and shows none when filings are too few", () => {
    show();
    const [, purchases, sales] = within(screen.getByTestId("members-after-disclosure-table")).getAllByRole("cell");
    expect(purchases).toHaveTextContent("+1.15%could be luckright on 51% of 640 shares, 21 filing days");
    expect(sales).toHaveTextContent(/^too few filings4 shares, 3 filing days$/);
    expect(screen.getByText(/after 0.40% of trading costs/)).toHaveTextContent("No prices for 2 of their tickers");
  });

  it("sets what stands out against luck, with last night's count when there is one", () => {
    const { unmount } = show();
    expect(screen.getByText(/on 30\/12\/2026, 7 of the 398 results/)).toHaveTextContent("usually gives between 3 and 13.");
    unmount();
    useMemberAfterDisclosure.mockReturnValue({ data: { ...data, everyone: null }, isError: false });
    show();
    expect(screen.getByText(/some stand out by luck alone/)).toBeInTheDocument();
  });

  it("says so when there is nothing to follow or the request fails", () => {
    useMemberAfterDisclosure.mockReturnValue({ data: { ...data, first_filed: null }, isError: false });
    const { unmount } = show();
    expect(screen.getByText(/No filing of theirs lists a share/)).toBeInTheDocument();
    unmount();
    useMemberAfterDisclosure.mockReturnValue({ data: undefined, isError: true });
    show();
    expect(screen.getByText(/Could not work out/)).toBeInTheDocument();
  });
});
