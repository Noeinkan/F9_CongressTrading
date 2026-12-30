import { formatMonthTick } from "@/utils/format";

import { monthKey, monthRange } from "./months";
import { DIRECTION_COLOR } from "./palette";

export type CallPutMonthlyRow = {
  month: string | null;
  option_side: string;
  transactions: number;
};

export function buildCallPutAreaOption(rows: CallPutMonthlyRow[]): Record<string, unknown> | null {
  if (!rows.length) return null;
  const months = monthRange(rows.map((r) => r.month));
  const countOf = (side: string) =>
    months.map(
      (m) => rows.find((r) => monthKey(r.month) === m && r.option_side === side)?.transactions ?? 0,
    );
  const callData = countOf("Call");
  const putData = countOf("Put");
  return {
    grid: { left: 48, right: 24, top: 40, bottom: 56 },
    xAxis: { type: "category", data: months, axisLabel: { formatter: formatMonthTick } },
    yAxis: { type: "value", name: "Transactions" },
    legend: { bottom: 0 },
    series: [
      { name: "Call", type: "line", stack: "options", areaStyle: {}, data: callData, itemStyle: { color: DIRECTION_COLOR.buy } },
      { name: "Put", type: "line", stack: "options", areaStyle: {}, data: putData, itemStyle: { color: DIRECTION_COLOR.sell } },
    ],
    tooltip: {
      trigger: "axis",
      axisPointer: { label: { formatter: (p: { value: string }) => formatMonthTick(p.value) } },
    },
  };
}
