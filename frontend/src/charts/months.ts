/** "2024-06-01" -> "2024-06"; empty for a missing or unreadable date. */
export function monthKey(raw: string | null | undefined): string {
  const key = String(raw ?? "").slice(0, 7);
  return /^\d{4}-\d{2}$/.test(key) ? key : "";
}

/**
 * Every month from the first to the last one given, gaps included.
 *
 * The API only returns months that have trades. On a category axis a missing
 * month disappears, so 2015 sat right beside 2017 as if nothing was skipped.
 */
export function monthRange(raw: (string | null | undefined)[]): string[] {
  const keys = raw.map(monthKey).filter(Boolean).sort();
  const first = keys[0];
  const last = keys[keys.length - 1];
  if (!first || !last) return [];
  const months: string[] = [];
  let year = Number(first.slice(0, 4));
  let month = Number(first.slice(5));
  for (let key = first; key <= last; ) {
    months.push(key);
    month += 1;
    if (month > 12) {
      month = 1;
      year += 1;
    }
    key = `${year}-${String(month).padStart(2, "0")}`;
  }
  return months;
}
