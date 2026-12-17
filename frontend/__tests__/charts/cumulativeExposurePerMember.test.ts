import { describe, expect, it } from "vitest";

import type { TickerCumulativeExposureRow } from "@/api/types";
import { buildCumulativeExposurePerMemberOption } from "@/charts/cumulativeExposurePerMember";

function row(
  partial: Partial<TickerCumulativeExposureRow> &
    Pick<TickerCumulativeExposureRow, "member" | "transaction_date" | "cumulative_net">,
): TickerCumulativeExposureRow {
  return {
    cumulative_low: partial.cumulative_low ?? partial.cumulative_net,
    cumulative_high: partial.cumulative_high ?? partial.cumulative_net,
    cumulative_label: "$0 net",
    txn_type_label: "Buy",
    amount_range_raw: "",
    ...partial,
  };
}

describe("buildCumulativeExposurePerMemberOption", () => {
  it("returns null for empty input", () => {
    expect(buildCumulativeExposurePerMemberOption([], [])).toBeNull();
  });

  it("draws a stepped band between cumulative_low and cumulative_high", () => {
    const rows = [
      row({
        member: "Alice",
        transaction_date: "2024-01-10",
        cumulative_net: 8_000,
        cumulative_low: 1_000,
        cumulative_high: 15_000,
        cumulative_label: "~$8.0K (range $1.0K – $15.0K)",
        txn_type_label: "Buy",
      }),
      row({
        member: "Alice",
        transaction_date: "2024-02-10",
        cumulative_net: 0,
        cumulative_low: -14_000,
        cumulative_high: 14_000,
        cumulative_label: "~$0 (range -$14.0K – $14.0K)",
        txn_type_label: "Sell",
      }),
    ];
    const option = buildCumulativeExposurePerMemberOption(rows, ["Alice"], { showRanges: true });
    expect(option).not.toBeNull();
    const series = option!.series as Array<Record<string, unknown>>;
    const aliceSeries = series.filter((s) => s.name === "Alice");
    const band = aliceSeries.find(
      (s) => s.areaStyle && (s.areaStyle as { color?: string }).color,
    );
    const bandBase = aliceSeries.find(
      (s) => s.stack && s.areaStyle && !(s.areaStyle as { color?: string }).color,
    );
    const midpoint = aliceSeries.find((s) => s.type === "line" && !s.stack);
    expect(bandBase).toBeTruthy();
    expect(band).toBeTruthy();
    expect(band!.stack).toBe(bandBase!.stack);
    expect(band!.stackStrategy).toBe("all");
    expect(band!.step).toBe("end");
    expect(band!.areaStyle).toBeTruthy();
    expect(midpoint!.step).toBe("end");
    expect(midpoint!.z).toBeGreaterThan(band!.z as number);
    expect(midpoint!.endLabel).toBeUndefined();
  });

  it("uses a single shared canvas (one grid / one y-axis)", () => {
    const rows = [
      row({
        member: "Alice",
        transaction_date: "2024-01-10",
        cumulative_net: 5_000,
        txn_type_label: "Buy",
      }),
      row({
        member: "Bob",
        transaction_date: "2024-01-15",
        cumulative_net: -3_000,
        txn_type_label: "Sell",
      }),
    ];
    const option = buildCumulativeExposurePerMemberOption(rows, ["Alice", "Bob"]);
    expect(option).not.toBeNull();
    expect(Array.isArray(option!.grid)).toBe(false);
    expect(Array.isArray(option!.yAxis)).toBe(false);
    expect(Array.isArray(option!.xAxis)).toBe(false);
  });

  it("extends shared y-domain to floor/ceiling extremes", () => {
    const rows = [
      row({
        member: "Alice",
        transaction_date: "2024-01-10",
        cumulative_net: 0,
        cumulative_low: -50_000,
        cumulative_high: 50_000,
        txn_type_label: "Buy",
      }),
    ];
    const option = buildCumulativeExposurePerMemberOption(rows, ["Alice"], { showRanges: true });
    const yAxis = option!.yAxis as Record<string, unknown>;
    expect(yAxis.min as number).toBeLessThanOrEqual(-50_000);
    expect(yAxis.max as number).toBeGreaterThanOrEqual(50_000);
  });

  it("scales to selected midpoints and keeps the full date window", () => {
    const rows = [
      row({
        member: "Alice",
        transaction_date: "2024-01-10",
        cumulative_net: 5_000,
        cumulative_low: -50_000,
        cumulative_high: 60_000,
      }),
      row({
        member: "Bob",
        transaction_date: "2024-02-10",
        cumulative_net: 1_000_000,
      }),
    ];
    const option = buildCumulativeExposurePerMemberOption(rows, ["Bob", "Alice"], {
      visibleMembers: ["Alice"],
    });
    expect(option?.yAxis).toMatchObject({ min: 0, max: 5_000 });
    expect(option?.xAxis).toMatchObject({ max: Date.parse("2024-02-10") });
    expect(option?.series).toEqual([
      expect.objectContaining({ name: "__zero__" }),
      expect.objectContaining({
        name: "Alice",
        type: "line",
        data: [[Date.parse("2024-01-10"), 5_000], [Date.parse("2024-02-10"), 5_000]],
      }),
      expect.objectContaining({
        name: "Alice",
        type: "scatter",
        data: [expect.objectContaining({ cumulative_low: -50_000, cumulative_high: 60_000 })],
      }),
    ]);
  });
});
