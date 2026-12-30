import { describe, expect, it } from "vitest";

import { buildCallPutAreaOption } from "@/charts/callPutArea";
import { buildCallPutRatioOption } from "@/charts/callPutRatio";
import { monthRange } from "@/charts/months";

describe("monthRange", () => {
  it("fills the months without trades, across a year end", () => {
    expect(monthRange(["2025-02-01", null, "2024-11-01"])).toEqual([
      "2024-11",
      "2024-12",
      "2025-01",
      "2025-02",
    ]);
  });

  it("is empty without a readable date", () => {
    expect(monthRange([null, undefined, "soon"])).toEqual([]);
  });
});

describe("call and put charts", () => {
  it("counts a month without options as zero", () => {
    const option = buildCallPutAreaOption([
      { month: "2024-01-01", option_side: "Call", transactions: 3 },
      { month: "2024-03-01", option_side: "Put", transactions: 2 },
    ]);
    const series = option?.series as { name: string; data: number[] }[];
    expect(option?.xAxis).toMatchObject({ data: ["2024-01", "2024-02", "2024-03"] });
    expect(series.map((s) => s.data)).toEqual([
      [3, 0, 0],
      [0, 0, 2],
    ]);
  });

  it("leaves a gap where there are no puts to divide by", () => {
    const option = buildCallPutRatioOption([
      { month: "2024-01-01", call: 4, put: 2, call_put_ratio: 2 },
      { month: "2024-02-01", call: 17, put: 0, call_put_ratio: 17 },
      { month: "2024-04-01", call: 0, put: 5, call_put_ratio: 0 },
    ]);
    const series = option?.series as { data: (number | null)[] }[];
    expect(series[0]?.data).toEqual([2, null, null, 0]);
  });
});
