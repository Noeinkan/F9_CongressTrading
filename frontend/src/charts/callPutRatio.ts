import { formatMonthTick } from "@/utils/format";

import { monthKey, monthRange } from "./months";

export type CallPutRatioRow = {
  month: string | null;
  call: number;
  put: number;
  call_put_ratio: number;
};

export function buildCallPutRatioOption(rows: CallPutRatioRow[]): Record<string, unknown> | null {
  if (!rows.length) return null;
  const months = monthRange(rows.map((r) => r.month));
  const byMonth = new Map(rows.map((r) => [monthKey(r.month), r]));
  // Without puts there is nothing to divide by: the API then repeats the number
  // of calls, which would plot 17 calls and no puts as a ratio of 17.
  const ratios = months.map((m) => {
    const row = byMonth.get(m);
    return row && row.put > 0 ? row.call_put_ratio : null;
  });
  return {
    grid: { left: 48, right: 32, top: 40, bottom: 56 },
    xAxis: { type: "category", data: months, axisLabel: { formatter: formatMonthTick } },
    yAxis: { type: "value", name: "Call ÷ Put" },
    series: [
      {
        name: "Call/Put ratio",
        type: "line",
        data: ratios,
        itemStyle: { color: "#20344a" },
        markLine: {
          silent: true,
          symbol: "none",
          data: [{ yAxis: 1, lineStyle: { type: "dashed", color: "#64748b" } }],
        },
      },
    ],
    tooltip: {
      trigger: "axis",
      formatter: (params: { dataIndex: number }[]) => {
        const i = params[0]?.dataIndex ?? 0;
        const month = months[i];
        if (!month) return "";
        const row = byMonth.get(month);
        const ratio = ratios[i];
        const label = formatMonthTick(month);
        if (!row) return `${label}<br/>No calls or puts`;
        return `${label}<br/>Call: ${row.call}<br/>Put: ${row.put}<br/>Ratio: ${ratio == null ? "none, no puts" : ratio.toFixed(2)}`;
      },
    },
  };
}
