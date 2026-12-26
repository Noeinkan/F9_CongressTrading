import { describe, expect, it } from "vitest";

import { buildPriceOverlayOption, periodStart, type PriceTrade } from "@/charts/priceOverlay";

const bars = [
  { date: "2026-11-25", close: 82.79 },
  { date: "2026-11-27", close: 91.88 },
  { date: "2026-12-21", close: 148.5 },
];
const trade = (over: Partial<PriceTrade> = {}): PriceTrade => ({
  transaction_date: "2026-11-27",
  session: "2026-11-27",
  y: 91.88,
  member: "Jane <b>Doe</b>",
  transaction_type_label: "Buy",
  owner_type: "dependent",
  amount_range_raw: "$1,001 - $15,000",
  amount_high: 15000,
  filing_date: "2026-12-21",
  filing_session: "2026-12-21",
  filing_y: 148.5,
  return_pct: 61.6,
  ...over,
});

type Series = { name: string; data: { count: number }[]; symbol?: string };
type Option = {
  series: Series[];
  dataZoom: { startValue: string }[];
  tooltip: { formatter: (p: unknown) => string };
};
const build = (trades: PriceTrade[], from: string | null = null) =>
  buildPriceOverlayOption(bars, trades, from) as unknown as Option;
const hover = (o: Option, day: string) =>
  o.tooltip.formatter([{ seriesName: "Close", value: [day, 1] }]);

describe("buildPriceOverlayOption", () => {
  it("merges same-day trades into one counted marker and lists both", () => {
    const o = build([trade(), trade({ member: "John Roe" })]);
    const buy = o.series.find((s) => s.name === "Buy");
    expect(buy?.data).toHaveLength(1);
    expect(buy?.data[0]?.count).toBe(2);
    const html = hover(o, "2026-11-27");
    expect(html).toContain("John Roe");
    expect(html).toContain("Dependent");
    expect(html).toContain("public 21/12/2026");
    expect(html).toContain("+61.6%");
    expect(html).not.toContain("<b>Doe");
  });

  it("marks the day a trade became public", () => {
    const o = build([trade()]);
    expect(o.series.some((s) => s.name === "Made public")).toBe(true);
    expect(hover(o, "2026-12-21")).toContain("traded 27/11/2026");
  });

  it("points sales down and leaves out trades with no price", () => {
    const o = build([trade({ transaction_type_label: "Sell" }), trade({ y: null })]);
    expect(o.series.find((s) => s.name === "Sell")?.symbol).toMatch(/^path:/);
    expect(o.series.some((s) => s.name === "Buy")).toBe(false);
  });

  it("opens on the selected period, or on all prices when they are fewer", () => {
    expect(build([], "2026-11-26").dataZoom[0]?.startValue).toBe("2026-11-26");
    expect(build([], "2025-12-21").dataZoom[0]?.startValue).toBe("2026-11-25");
  });
});

describe("periodStart", () => {
  it.each([
    ["3m", "2026-05-31", "2026-02-28"],
    ["1y", "2026-12-24", "2025-12-24"],
    ["ytd", "2026-12-24", "2026-01-01"],
    [null, "2026-12-24", null],
  ])("%s from %s", (token, last, want) => {
    expect(periodStart(token, last as string)).toBe(want);
  });
});
