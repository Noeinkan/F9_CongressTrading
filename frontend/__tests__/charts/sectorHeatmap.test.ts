import { describe, expect, it } from "vitest";

import { buildSectorHeatmapOption, unknownSectorShare } from "@/charts/sectorHeatmap";

describe("buildSectorHeatmapOption", () => {
  it("returns null for empty input", () => {
    expect(buildSectorHeatmapOption([])).toBeNull();
  });

  it("builds month × sector heatmap data", () => {
    const option = buildSectorHeatmapOption([
      { month: "2024-06-01", sector: "Energy", transactions: 2 },
      { month: "2024-06-01", sector: "Information Technology", transactions: 5 },
      { month: "2024-07-01", sector: "Energy", transactions: 1 },
    ]);
    expect(option).not.toBeNull();
    expect(option?.xAxis).toMatchObject({
      type: "category",
      data: ["2024-06", "2024-07"],
    });
    const yAxis = option?.yAxis as { data: string[] };
    expect(yAxis.data[0]).toBe("Information Technology");
    expect(yAxis.data).toContain("Energy");
    const series = option?.series as Array<{ data: [number, number, number][] }>;
    expect(series[0]?.data.length).toBe(4);
    const itJune = series[0]?.data.find(([x, y]) => x === 0 && y === 0);
    expect(itJune?.[2]).toBe(5);
  });

  it("keeps trades without a sector out of the rows and of the colour scale", () => {
    const rows = [
      { month: "2024-06-01", sector: "Energy", transactions: 4 },
      { month: "2024-08-01", sector: "Unknown", transactions: 900 },
      { month: "2024-08-01", sector: "Utilities", transactions: 1 },
    ];
    const option = buildSectorHeatmapOption(rows);
    expect((option?.yAxis as { data: string[] }).data).toEqual(["Energy", "Utilities"]);
    expect((option?.visualMap as { max: number }).max).toBe(4);
    expect((option?.xAxis as { data: string[] }).data).toEqual(["2024-06", "2024-07", "2024-08"]);
    expect(unknownSectorShare(rows)).toEqual({ unknown: 900, total: 905 });
  });

  it("returns null when no trade has a sector", () => {
    expect(
      buildSectorHeatmapOption([{ month: "2024-06-01", sector: "Unknown", transactions: 3 }]),
    ).toBeNull();
  });
});
