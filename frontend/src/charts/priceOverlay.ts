import { formatDate, formatSignedPercent } from "@/utils/format";
import { ownerLabel } from "@/utils/owner";
import { classifyTransaction } from "@/utils/transactions";

import { TRADE_TYPE_COLOR as TYPE_COLORS } from "./palette";
import { amountToSymbolSize } from "./tickerTimeline";

export type PriceBar = { date: string; close: number };
export type PriceTrade = {
  transaction_date: string;
  /** Trading day the marker sits on: the trade date, or the next session. */
  session?: string | null;
  /** Close on `session`; null when the price history does not reach the trade. */
  y: number | null;
  member: string;
  transaction_type_label?: string;
  txn_type_label?: string;
  owner_type?: string;
  amount_range_raw?: string;
  amount_high?: number | null;
  filing_date?: string | null;
  filing_session?: string | null;
  filing_y?: number | null;
  read_from?: string;
  return_pct?: number | null;
};

export const PUBLIC_SERIES = "Made public";
const CLOSE_SERIES = "Close";
/** Trades listed in the tooltip before "+N more". */
const TOOLTIP_ROWS = 6;

/** Sales are a drawn shape, not a rotated one: the legend ignores rotation. */
export const MARKER_SHAPE = {
  buy: "triangle",
  sell: "path://M0,0L10,0L5,10Z",
  other: "diamond",
} as const;

type Marker = { value: [string, number, number]; count: number };

export function typeLabel(t: PriceTrade): string {
  return t.transaction_type_label ?? t.txn_type_label ?? "Unknown";
}

function tradeDay(t: PriceTrade): string {
  return t.session ?? t.transaction_date;
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function price(value: number): string {
  return `$${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function groupBy(trades: PriceTrade[], key: (t: PriceTrade) => string | null | undefined) {
  const out = new Map<string, PriceTrade[]>();
  for (const t of trades) {
    const k = key(t);
    if (!k) continue;
    out.set(k, [...(out.get(k) ?? []), t]);
  }
  return out;
}

/** One marker per day, so trades made the same day never hide each other. */
function markers(
  byDay: Map<string, PriceTrade[]>,
  y: (t: PriceTrade) => number | null | undefined,
): Marker[] {
  return [...byDay].flatMap(([day, rows]) => {
    const at = rows[0] ? y(rows[0]) : null;
    if (at == null) return [];
    const total = rows.reduce((sum, t) => sum + (t.amount_high ?? 0), 0);
    return [{ value: [day, at, total] as [string, number, number], count: rows.length }];
  });
}

const countLabel = {
  show: true,
  position: "top",
  color: "#334155",
  fontSize: 11,
  fontWeight: 600,
  formatter: (p: { data: Marker }) => (p.data.count > 1 ? `×${p.data.count}` : ""),
};

/** First day of the selected period, counted back from the last price. */
export function periodStart(lookback: string | null, lastDay: string): string | null {
  if (lookback === null) return null;
  if (lookback === "ytd") return `${lastDay.slice(0, 4)}-01-01`;
  const m = /^(\d+)([my])$/.exec(lookback);
  if (!m) return null;
  const d = new Date(`${lastDay}T00:00:00Z`);
  const day = d.getUTCDate();
  d.setUTCDate(1);
  d.setUTCMonth(d.getUTCMonth() - Number(m[1]) * (m[2] === "y" ? 12 : 1));
  const monthEnd = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
  d.setUTCDate(Math.min(day, monthEnd));
  return d.toISOString().slice(0, 10);
}

function tooltipRows(title: string, rows: PriceTrade[], line: (t: PriceTrade) => string): string {
  if (!rows.length) return "";
  const shown = rows.slice(0, TOOLTIP_ROWS).map(line).join("");
  const more = rows.length - TOOLTIP_ROWS;
  return (
    `<div style="margin-top:6px;font-weight:600">${title}</div>${shown}` +
    (more > 0 ? `<div>+${more} more</div>` : "")
  );
}

function describe(t: PriceTrade): string {
  const color = TYPE_COLORS[typeLabel(t)] ?? "#64748b";
  const scanned = t.read_from === "scan" ? " · scanned" : "";
  return (
    `<div><span style="color:${color};font-weight:600">${escapeHtml(typeLabel(t))}</span> ` +
    `${escapeHtml(t.member)} · ${ownerLabel(t.owner_type)}` +
    `${t.amount_range_raw ? ` · ${escapeHtml(t.amount_range_raw)}` : ""}${scanned}`
  );
}

export function buildPriceOverlayOption(
  bars: PriceBar[],
  trades: PriceTrade[],
  from: string | null = null,
): Record<string, unknown> | null {
  if (!bars.length && !trades.length) return null;

  const drawn = trades.filter((t) => t.y != null);
  const closeOn = new Map(bars.map((b) => [b.date, b.close]));
  const tradedOn = groupBy(drawn, tradeDay);
  const publicOn = groupBy(trades, (t) => (t.filing_y == null ? null : t.filing_session));

  const types = [...new Set(drawn.map(typeLabel))];
  const tradeSeries = types.map((type) => ({
    name: type,
    type: "scatter",
    // Direction is in the shape as well as the colour.
    symbol: MARKER_SHAPE[classifyTransaction(type)],
    symbolSize: (v: number[]) => amountToSymbolSize(v[2] || null) + 3,
    data: markers(groupBy(drawn.filter((t) => typeLabel(t) === type), tradeDay), (t) => t.y),
    label: countLabel,
    labelLayout: { hideOverlap: true },
    itemStyle: { color: TYPE_COLORS[type] ?? "#64748b", borderColor: "#ffffff", borderWidth: 1 },
    z: 4,
  }));

  const publicMarkers = markers(publicOn, (t) => t.filing_y);
  const firstBar = bars[0]?.date;
  // A period longer than the price history simply shows all of it.
  const startValue = from && firstBar && from > firstBar ? from : firstBar;

  return {
    grid: { left: 64, right: 24, top: 24, bottom: 104 },
    xAxis: { type: "time" },
    yAxis: {
      type: "value",
      // Fit the prices in view; starting at zero flattens the line.
      scale: true,
      axisLabel: { formatter: (v: number) => `$${v.toLocaleString("en-US")}` },
    },
    legend: { bottom: 0 },
    dataZoom: bars.length
      ? [
          {
            type: "slider",
            startValue,
            endValue: bars[bars.length - 1]?.date,
            bottom: 36,
            height: 24,
            labelFormatter: (v: number) => formatDate(new Date(v).toISOString()),
          },
        ]
      : [],
    series: [
      ...(bars.length
        ? [
            {
              name: CLOSE_SERIES,
              type: "line",
              data: bars.map((b) => [b.date, b.close]),
              showSymbol: false,
              lineStyle: { color: "#20344a", width: 2 },
              itemStyle: { color: "#20344a" },
            },
          ]
        : []),
      ...(publicMarkers.length
        ? [
            {
              name: PUBLIC_SERIES,
              type: "scatter",
              symbol: "circle",
              symbolSize: 9,
              data: publicMarkers,
              itemStyle: { color: "#ffffff", borderColor: "#64748b", borderWidth: 2 },
              z: 3,
            },
          ]
        : []),
      ...tradeSeries,
    ],
    tooltip: {
      trigger: "axis",
      confine: true,
      extraCssText: "max-width:min(480px,75vw);white-space:normal",
      axisPointer: { type: "line" },
      formatter: (params: { seriesName: string; value: [string, number] }[]) => {
        const point = params.find((p) => p.seriesName === CLOSE_SERIES) ?? params[0];
        if (!point) return "";
        const day = point.value[0];
        const close = closeOn.get(day);
        return (
          `<div style="font-weight:600">${formatDate(day)}${close == null ? "" : ` · ${price(close)}`}</div>` +
          tooltipRows("Traded", tradedOn.get(day) ?? [], (t) => {
            const facts = [
              t.transaction_date === day ? "" : `traded ${formatDate(t.transaction_date)}`,
              t.filing_date ? `public ${formatDate(t.filing_date)}` : "",
              t.return_pct == null ? "" : `return ${formatSignedPercent(t.return_pct)}`,
            ].filter(Boolean);
            return `${describe(t)}${facts.length ? `<br/><span style="color:#64748b">${facts.join(" · ")}</span>` : ""}</div>`;
          }) +
          tooltipRows(
            PUBLIC_SERIES,
            publicOn.get(day) ?? [],
            (t) =>
              `${describe(t)}<br/><span style="color:#64748b">traded ${formatDate(t.transaction_date)}</span></div>`,
          )
        );
      },
    },
  };
}
