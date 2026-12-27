import { describe, expect, it } from "vitest";

import { buildPriceMembersOption, laneMembers, memberFromClick } from "@/charts/priceMembers";
import type { PriceTrade } from "@/charts/priceOverlay";

const bars = [
  { date: "2026-11-02", close: 80 },
  { date: "2026-11-27", close: 90 },
  { date: "2026-12-21", close: 100 },
];
const trade = (member: string, day: string): PriceTrade => ({
  transaction_date: day,
  session: day,
  y: 90,
  member,
  transaction_type_label: "Buy",
  amount_high: 15000,
});
const trades = [trade("Ann", "2026-11-02"), trade("Bob", "2026-11-27"), trade("Ann", "2026-11-03")];

type Point = { value: [string, string | number, number]; itemStyle?: { opacity: number } };
type Option = {
  series: { name: string; type: string; xAxisIndex?: number; data: Point[] }[];
  xAxis: { min: string; max: string }[];
  dataZoom: Record<string, unknown>[];
};
const build = (opts = {}) =>
  buildPriceMembersOption(bars, trades, ["Bob", "Ann"], opts) as unknown as Option;
const onPrice = (o: Option) => o.series.find((s) => s.name === "Buy" && !s.xAxisIndex);
const onLanes = (o: Option) => o.series.find((s) => s.name === "Buy" && s.xAxisIndex === 1);

describe("price and member lanes", () => {
  it("orders members by latest trade and counts their trades", () => {
    expect(laneMembers(trades)).toEqual([
      { name: "Bob", trades: 1 },
      { name: "Ann", trades: 2 },
    ]);
  });

  it("puts both halves on the same dates and one slider", () => {
    const o = build();
    expect(o.xAxis[0]?.min).toBe(o.xAxis[1]?.min);
    expect(o.xAxis[0]?.max).toBe(o.xAxis[1]?.max);
    expect(o.dataZoom).toHaveLength(1);
    expect(o.dataZoom[0]?.xAxisIndex).toEqual([0, 1]);
  });

  it("isolates one member on the price and fades the others below", () => {
    const o = build({ selected: "Ann" });
    expect(onPrice(o)?.data).toHaveLength(2);
    expect(onLanes(o)?.data.map((p) => [p.value[1], p.itemStyle?.opacity])).toEqual([
      ["Ann", 1],
      ["Bob", 0.15],
      ["Ann", 1],
    ]);
  });

  it("keeps the slider position it is given", () => {
    const slider = build({ zoom: { start: 40, end: 60 } }).dataZoom[0];
    expect(slider).toMatchObject({ start: 40, end: 60 });
    expect(slider).not.toHaveProperty("startValue");
  });

  it("reads the member from a name or a lane marker, not from a price marker", () => {
    expect(memberFromClick({ componentType: "yAxis", value: "Ann" })).toBe("Ann");
    expect(memberFromClick({ componentType: "series", value: ["2026-11-02", "Ann", 1] })).toBe("Ann");
    expect(memberFromClick({ componentType: "series", value: ["2026-11-02", 90, 1] })).toBeNull();
  });
});
