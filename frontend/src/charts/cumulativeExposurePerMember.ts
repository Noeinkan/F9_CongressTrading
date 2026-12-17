import { format } from "echarts";

import type { TickerCumulativeExposureRow } from "@/api/types";

import { TRADE_TYPE_COLOR as TYPE_COLORS } from "./palette";

// Per-member accent palette — one hue per line on the shared canvas.
const MEMBER_PALETTE = [
  "#0ea5e9", // sky
  "#f59e0b", // amber
  "#10b981", // emerald
  "#a855f7", // violet
  "#ef4444", // red
  "#14b8a6", // teal
  "#f97316", // orange
  "#6366f1", // indigo
  "#84cc16", // lime
  "#ec4899", // pink
  "#06b6d4", // cyan
  "#eab308", // yellow
  "#8b5cf6", // purple
  "#22c55e", // green
  "#0f766e", // dark teal
  "#dc2626", // dark red
];

export function cumulativeMemberColor(index: number): string {
  return MEMBER_PALETTE[index % MEMBER_PALETTE.length] ?? "#94a3b8";
}

/** Collapse near-equal floor/ceiling (matches backend `_RANGE_EPS`). */
const RANGE_EPS = 0.5;

function hasWideRange(lo: number | undefined, hi: number | undefined): boolean {
  return typeof lo === "number" && typeof hi === "number" && Math.abs(hi - lo) > RANGE_EPS;
}

function compactCurrency(v: number): string {
  if (v === 0) return "$0";
  const abs = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  if (abs >= 1_000_000) return `${sign}$${(abs / 1_000_000).toFixed(abs >= 10_000_000 ? 0 : 1)}M`;
  if (abs >= 1_000) return `${sign}$${Math.round(abs / 1_000)}K`;
  return `${sign}$${abs}`;
}

const DAY_MS = 86_400_000;
const tooltipCurrency = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

// Pick a "nice" round axis domain that contains [dataMin, dataMax] and snaps
// to a clean tick interval. The result also covers at least the first
// round-multiple above dataMax and below dataMin so we get whole-number
// ticks (e.g. -$30K, -$20K, -$10K, $0, $10K) instead of $8,371.
function computeSharedDomain(dataMin: number, dataMax: number): {
  min: number;
  max: number;
  interval: number;
} {
  // Always include 0 — buys and sells above/below it are the whole point of
  // the chart.
  const lo = Math.min(0, dataMin);
  const hi = Math.max(0, dataMax);
  if (lo === hi) return { min: 0, max: 1, interval: 1 };

  // Round magnitude up to the next 1, 2, 2.5, 5 × 10^k to get a clean tick
  // interval. We aim for ~4–6 ticks across the range.
  const range = Math.max(1, hi - lo);
  const targetTicks = 5;
  const roughInterval = range / targetTicks;
  const magnitude = Math.pow(10, Math.floor(Math.log10(roughInterval)));
  const normalized = roughInterval / magnitude;
  let niceInterval: number;
  if (normalized < 1.5) niceInterval = 1 * magnitude;
  else if (normalized < 3) niceInterval = 2 * magnitude;
  else if (normalized < 7) niceInterval = 5 * magnitude;
  else niceInterval = 10 * magnitude;

  const niceMin = Math.floor(lo / niceInterval) * niceInterval;
  const niceMax = Math.ceil(hi / niceInterval) * niceInterval;

  return { min: niceMin, max: niceMax, interval: niceInterval };
}

export const CUMULATIVE_EXPOSURE_CHART_HEIGHT = 360;

export function buildCumulativeExposurePerMemberOption(
  rows: TickerCumulativeExposureRow[],
  orderedMembers: string[],
  { visibleMembers = orderedMembers, showRanges = false, compact = false } = {},
): Record<string, unknown> | null {
  const selected = new Set(visibleMembers);
  const plottedMembers = orderedMembers.filter((member) => selected.has(member));
  const visibleRows = rows.filter((row) => selected.has(row.member));
  const firstRow = rows[0];
  if (!firstRow || !visibleRows.length || !plottedMembers.length) return null;

  // Keep the same time window while the dollar scale follows the selection.
  const firstDate = Date.parse(rows.reduce(
    (earliest, row) => row.transaction_date < earliest ? row.transaction_date : earliest,
    firstRow.transaction_date,
  ));
  const lastDate = Date.parse(rows.reduce(
    (latest, row) => row.transaction_date > latest ? row.transaction_date : latest,
    firstRow.transaction_date,
  ));
  const datePadding = firstDate === lastDate ? DAY_MS : 0;
  const dataMin = visibleRows.reduce(
    (min, row) => Math.min(min, row.cumulative_net, showRanges ? row.cumulative_low : 0),
    0,
  );
  const dataMax = visibleRows.reduce(
    (max, row) => Math.max(max, row.cumulative_net, showRanges ? row.cumulative_high : 0),
    0,
  );
  const sharedYDomain = computeSharedDomain(dataMin, dataMax);

  const series: Record<string, unknown>[] = [];

  // One $0 reference for the whole canvas.
  series.push({
    type: "line",
    name: "__zero__",
    data: [],
    silent: true,
    showSymbol: false,
    legendHoverLink: false,
    tooltip: { show: false },
    markLine: {
      symbol: "none",
      silent: true,
      label: { show: false },
      lineStyle: { color: "#94a3b8", type: "dashed", width: 1.25 },
      data: [{ yAxis: 0 }],
    },
  });

  plottedMembers.forEach((member, i) => {
    const accent = cumulativeMemberColor(orderedMembers.indexOf(member));
    const memberRows = visibleRows
      .filter((r) => r.member === member)
      .sort((a, b) => a.transaction_date.localeCompare(b.transaction_date));
    const last = memberRows[memberRows.length - 1];
    const plotRows = last && Date.parse(last.transaction_date) < lastDate
      ? [...memberRows, { ...last, transaction_date: new Date(lastDate).toISOString().slice(0, 10) }]
      : memberRows;
    const lineData = plotRows.map((r) => [Date.parse(r.transaction_date), r.cumulative_net]);

    // Stack the width on the floor even when the floor is negative.
    const hasBand = showRanges && memberRows.some((r) => hasWideRange(r.cumulative_low, r.cumulative_high));
    if (hasBand) {
      const lowData = plotRows.map((r) => [Date.parse(r.transaction_date), r.cumulative_low]);
      const bandHeight = plotRows.map((r) => [
        Date.parse(r.transaction_date),
        Math.max(0, r.cumulative_high - r.cumulative_low),
      ]);
      series.push({
        name: member,
        type: "line",
        step: "end",
        data: lowData,
        showSymbol: false,
        symbol: "none",
        lineStyle: { opacity: 0, width: 0 },
        areaStyle: { opacity: 0 },
        stack: `band-${i}`,
        silent: true,
        tooltip: { show: false },
        legendHoverLink: false,
        z: 1,
        animationDuration: 250,
      });
      series.push({
        name: member,
        type: "line",
        step: "end",
        data: bandHeight,
        showSymbol: false,
        symbol: "none",
        lineStyle: { opacity: 0, width: 0 },
        areaStyle: { color: accent, opacity: 0.14 },
        stack: `band-${i}`,
        stackStrategy: "all",
        silent: true,
        tooltip: { show: false },
        legendHoverLink: false,
        z: 1,
        animationDuration: 250,
      });
    }

    // Stepped cumulative midpoint.
    series.push({
      name: member,
      type: "line",
      step: "end",
      data: lineData,
      showSymbol: false,
      lineStyle: { color: accent, width: 2.25, opacity: 0.95 },
      itemStyle: { color: accent },
      z: 2,
      animationDuration: 250,
      emphasis: { focus: "series", lineStyle: { width: 3.5 } },
    });

    // Per-transaction markers colored by txn type.
    if (memberRows.length) {
      const markerData = memberRows.map((r) => ({
        name: r.txn_type_label ?? "Trade",
        value: [Date.parse(r.transaction_date), r.cumulative_net],
        cumulative_low: r.cumulative_low,
        cumulative_high: r.cumulative_high,
        itemStyle: {
          color: TYPE_COLORS[r.txn_type_label ?? "Unknown"] ?? "#64748b",
          borderColor: "#ffffff",
          borderWidth: 1.5,
        },
      }));
      series.push({
        name: member,
        type: "scatter",
        data: markerData,
        symbolSize: 7,
        z: 3,
        itemStyle: { borderColor: "#ffffff", borderWidth: 1.5 },
        emphasis: { scale: 1.4, focus: "series" },
        legendHoverLink: false,
        tooltip: { show: true },
      });
    }
  });

  return {
    useUTC: true,
    grid: {
      left: compact ? 52 : 64,
      right: 20,
      top: 20,
      bottom: 50,
      containLabel: false,
    },
    xAxis: {
      type: "time",
      min: firstDate - datePadding,
      max: lastDate + datePadding,
      minInterval: DAY_MS,
      splitNumber: compact ? 3 : 6,
      name: "Transaction date",
      nameLocation: "middle",
      nameGap: 28,
      nameTextStyle: {
        color: "#0f172a",
        fontSize: 12,
        fontWeight: 600,
      },
      axisLabel: {
        fontSize: 12,
        color: "#334155",
        fontWeight: 500,
        hideOverlap: true,
      },
      axisLine: { onZero: false, lineStyle: { color: "#94a3b8" } },
      axisTick: { show: true },
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      min: sharedYDomain.min,
      max: sharedYDomain.max,
      interval: sharedYDomain.interval,
      axisLabel: {
        fontSize: 12,
        color: "#0f172a",
        fontWeight: 600,
        formatter: (v: number) => compactCurrency(v),
        hideOverlap: true,
      },
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: {
        show: true,
        lineStyle: { color: "#e2e8f0", type: "solid" },
      },
    },
    series,
    tooltip: {
      trigger: "item",
      confine: true,
      backgroundColor: "rgba(15, 23, 42, 0.95)",
      borderColor: "transparent",
      textStyle: { color: "#f8fafc", fontSize: 12 },
      extraCssText: "box-shadow: 0 4px 14px rgba(15, 23, 42, 0.2); border-radius: 6px;",
      formatter: (params: {
        seriesName?: string;
        name?: string;
        value: [number, number] | number;
        data?: {
          name?: string;
          cumulative_low?: number;
          cumulative_high?: number;
        };
      }) => {
        if (!Array.isArray(params.value)) return "";
        const [time, net] = params.value;
        const date = new Date(time).toISOString().slice(0, 10);
        const member = params.seriesName ?? "";
        if (member === "__zero__") return "";
        const type = params.data?.name ?? "";
        const typeColor = TYPE_COLORS[type] ?? "#94a3b8";
        const lo = params.data?.cumulative_low;
        const hi = params.data?.cumulative_high;
        const netLine =
          typeof lo === "number" && typeof hi === "number" && hasWideRange(lo, hi)
            ? `${tooltipCurrency.format(net)} midpoint<br/><span style="opacity:0.85;font-weight:400;">${tooltipCurrency.format(lo)} to ${tooltipCurrency.format(hi)}</span>`
            : `${tooltipCurrency.format(net)} net`;
        const typeBlock = type
          ? `<div style="display:flex;align-items:center;gap:6px;">
            <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${typeColor};"></span>
            <span>${format.encodeHTML(type)}</span>
          </div>`
          : "";
        return `
          <div style="font-weight:600;margin-bottom:2px;">${format.encodeHTML(member)}</div>
          <div style="opacity:0.8;font-size:11px;margin-bottom:4px;">${format.encodeHTML(date)}</div>
          ${typeBlock}
          <div style="margin-top:4px;font-weight:600;">${netLine}</div>
        `;
      },
    },
    animationDuration: 400,
  };
}
