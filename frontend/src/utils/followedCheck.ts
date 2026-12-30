import type { FollowedTradeRow } from "@/api/types";

const DAY_SECONDS = 86_400;

/** Yahoo's daily price table for one trade, from its first price to its last. */
export function yahooHistoryUrl(ticker: string, from: string, to: string): string {
  const seconds = (day: string) => Date.parse(`${day}T00:00:00Z`) / 1000;
  const symbol = encodeURIComponent(ticker.trim().toUpperCase().replace(/[./]/g, "-"));
  return `https://finance.yahoo.com/quote/${symbol}/history/?period1=${seconds(from)}&period2=${seconds(to) + DAY_SECONDS}`;
}

const CSV_COLUMNS: [string, (row: FollowedTradeRow) => string | number][] = [
  ["traded", (r) => r.transaction_date],
  ["filed", (r) => r.filing_date ?? ""],
  ["ticker", (r) => r.ticker],
  ["direction", (r) => r.direction],
  ["amount", (r) => r.amount_range_raw],
  ["start_date", (r) => r.from_date],
  ["start_price", (r) => r.from_close],
  ["end_date", (r) => r.to_date],
  ["end_price", (r) => r.to_close],
  ["stock_pct", (r) => r.stock_pct],
  ["spy_start", (r) => r.spy_from],
  ["spy_end", (r) => r.spy_to],
  ["spy_pct", (r) => r.spy_pct],
  ["result_pct", (r) => r.edge_pct],
  ["day_average_pct", (r) => r.day_avg_pct],
  ["filing", (r) => r.disclosure_url],
];

export function followedCsv(rows: FollowedTradeRow[]): string {
  const quote = (value: string | number) =>
    typeof value === "number" ? String(value) : `"${value.replace(/"/g, '""')}"`;
  return [
    CSV_COLUMNS.map(([name]) => name).join(","),
    ...rows.map((row) => CSV_COLUMNS.map(([, read]) => quote(read(row))).join(",")),
  ].join("\r\n");
}

export function downloadFollowedCsv(member: string, horizonDays: number, rows: FollowedTradeRow[]): void {
  const url = URL.createObjectURL(new Blob([followedCsv(rows)], { type: "text/csv;charset=utf-8" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${member.replace(/[^\p{L}\d]+/gu, "-")}-${horizonDays}-days.csv`;
  anchor.click();
  URL.revokeObjectURL(url);
}
