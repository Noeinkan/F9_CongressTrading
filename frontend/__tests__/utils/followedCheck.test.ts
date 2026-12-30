import { describe, expect, it } from "vitest";

import type { FollowedTradeRow } from "@/api/types";
import { followedCsv, yahooHistoryUrl } from "@/utils/followedCheck";

const row: FollowedTradeRow = {
  id: 1, ticker: "BRK.B", direction: "buy", transaction_date: "2026-01-02", filing_date: null,
  amount_range_raw: "$1,001 - $15,000", disclosure_url: "", from_date: "2026-01-02", from_close: 100,
  to_date: "2026-04-02", to_close: 110, stock_pct: 10, spy_from: 200, spy_to: 210, spy_pct: 5,
  edge_pct: 5, day_avg_pct: 5,
};

describe("followed check helpers", () => {
  it("links Yahoo prices from the first day to the last, both included", () => {
    expect(yahooHistoryUrl("BRK.B", "2026-01-02", "2026-04-02")).toBe(
      "https://finance.yahoo.com/quote/BRK-B/history/?period1=1767312000&period2=1775174400",
    );
  });

  it("keeps the amount's comma inside one CSV cell", () => {
    const [header, line] = followedCsv([row]).split("\r\n");
    expect(header).toContain("start_price,end_date,end_price");
    expect(line).toContain('"$1,001 - $15,000"');
    expect(line).toContain("100,\"2026-04-02\",110,10,200,210,5,5,5");
  });
});
