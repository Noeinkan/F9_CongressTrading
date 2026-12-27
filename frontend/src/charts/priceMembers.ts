import { formatDate } from "@/utils/format";
import { classifyTransaction } from "@/utils/transactions";

import { TRADE_TYPE_COLOR } from "./palette";
import { buildPriceOverlayOption, MARKER_SHAPE, typeLabel, type PriceBar, type PriceTrade } from "./priceOverlay";
import { amountToSymbolSize } from "./tickerTimeline";

/**
 * Price on top, one line per member below, on the same dates: one slider moves
 * both and the pointer crosses both. Built on the price overlay's option so the
 * two charts can never draw the same trade differently.
 */

const PRICE_TOP = 24;
const PRICE_HEIGHT = 300;
const GAP = 36;
export const LANE_HEIGHT = 24;
/** Slider, date labels and legend under the lanes. */
const FOOTER = 76;

/** Zoom position in percent of the whole price history. */
export type Zoom = { start: number; end: number };

export type LaneMember = { name: string; trades: number };

type Option = Record<string, unknown>;

/** Members by latest trade, the order of the old timeline. */
export function laneMembers(trades: PriceTrade[]): LaneMember[] {
  const seen = new Map<string, { trades: number; last: string }>();
  for (const t of trades) {
    const m = seen.get(t.member) ?? { trades: 0, last: "" };
    m.trades += 1;
    if (t.transaction_date > m.last) m.last = t.transaction_date;
    seen.set(t.member, m);
  }
  return [...seen]
    .sort(([a, x], [b, y]) => y.last.localeCompare(x.last) || a.localeCompare(b))
    .map(([name, m]) => ({ name, trades: m.trades }));
}

export function priceMembersHeight(lanes: number): number {
  return PRICE_TOP + PRICE_HEIGHT + GAP + lanes * LANE_HEIGHT + FOOTER;
}

/** The member a click points at: a name on the left, or a marker on a lane. */
export function memberFromClick(params: unknown): string | null {
  const p = params as { componentType?: string; value?: unknown };
  if (p.componentType === "yAxis" && typeof p.value === "string") return p.value;
  if (p.componentType === "series" && Array.isArray(p.value) && typeof p.value[1] === "string") {
    return p.value[1];
  }
  return null;
}

export function buildPriceMembersOption(
  bars: PriceBar[],
  trades: PriceTrade[],
  lanes: string[],
  {
    selected = null,
    from = null,
    zoom = null,
    phone = false,
  }: { selected?: string | null; from?: string | null; zoom?: Zoom | null; phone?: boolean } = {},
): Option | null {
  const shown = selected ? trades.filter((t) => t.member === selected) : trades;
  const price = buildPriceOverlayOption(bars, shown, from);
  if (!price || !bars.length) return null;

  const inLanes = trades.filter((t) => lanes.includes(t.member));
  const days = [bars[0]?.date, bars[bars.length - 1]?.date, ...trades.map((t) => t.session ?? t.transaction_date)]
    .filter((d): d is string => Boolean(d))
    .sort();
  // Both date axes get the same ends, or the lanes would stretch to their own trades.
  const time = { type: "time", min: days[0], max: days[days.length - 1] };
  const side = { left: phone ? 96 : 150, right: 24 };
  const laneTop = PRICE_TOP + PRICE_HEIGHT + GAP;

  const laneSeries = [...new Set(inLanes.map(typeLabel))].map((type) => ({
    // The price series' name: the legend then hides a type in both places.
    name: type,
    type: "scatter",
    xAxisIndex: 1,
    yAxisIndex: 1,
    cursor: "pointer",
    symbol: MARKER_SHAPE[classifyTransaction(type)],
    symbolSize: (v: [string, string, number]) => Math.min(LANE_HEIGHT - 6, amountToSymbolSize(v[2] || null) + 2),
    itemStyle: { color: TRADE_TYPE_COLOR[type] ?? "#64748b", borderColor: "#ffffff", borderWidth: 1 },
    data: inLanes
      .filter((t) => typeLabel(t) === type)
      .map((t) => ({
        value: [t.session ?? t.transaction_date, t.member, t.amount_high ?? 0],
        itemStyle: { opacity: selected && t.member !== selected ? 0.15 : 1 },
      })),
  }));

  const slider = (price.dataZoom as Option[])[0] ?? {};
  const { startValue, endValue, ...sliderLook } = slider;
  return {
    ...price,
    grid: [
      { ...side, top: PRICE_TOP, height: PRICE_HEIGHT },
      { ...side, top: laneTop, height: lanes.length * LANE_HEIGHT },
    ],
    xAxis: [
      { ...time, gridIndex: 0 },
      {
        ...time,
        gridIndex: 1,
        axisLine: { show: false },
        axisTick: { show: false },
        // The dates are written once, between the two halves.
        axisLabel: { show: false },
        // ECharts would follow the names here, not the dates, unless told otherwise.
        axisPointer: { show: true, triggerTooltip: true, label: { show: false } },
        splitLine: { show: true, lineStyle: { color: "#e2e8f0", type: "dashed" } },
      },
    ],
    yAxis: [
      { ...(price.yAxis as Option), gridIndex: 0 },
      {
        type: "category",
        gridIndex: 1,
        data: lanes,
        inverse: true,
        triggerEvent: true,
        axisPointer: { show: false },
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: (name?: string) => (selected && name !== selected ? "#94a3b8" : "#1d4ed8"),
          // The title is on every name and would push the surname out.
          formatter: (name: string) => name.replace(/^Hon\.\s+/, ""),
          fontSize: 11,
          fontWeight: 500,
          margin: 12,
          width: side.left - 24,
          overflow: "truncate",
          ellipsis: "…",
          interval: 0,
          hideOverlap: false,
        },
        splitArea: {
          show: true,
          areaStyle: { color: ["rgba(241, 245, 249, 0.55)", "rgba(255, 255, 255, 0)"] },
        },
      },
    ],
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    dataZoom: [
      {
        ...sliderLook,
        xAxisIndex: [0, 1],
        labelFormatter: (v: number) => formatDate(new Date(v).toISOString()),
        ...(zoom ?? { startValue, endValue }),
      },
    ],
    series: [...(price.series as Option[]), ...laneSeries],
  };
}
