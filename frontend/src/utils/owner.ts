/** Words shown for `owner_type`: who the filing says the trade belongs to. */
const OWNER_LABELS: Record<string, string> = {
  self: "Self",
  filer: "Self",
  spouse: "Spouse",
  dependent: "Dependent",
  joint: "Joint",
};

export const OWNER_NOT_STATED = "Not stated";

/**
 * Label for a trade's owner. A blank is never read as "Self": the filing left
 * the owner box empty, and that is all we know.
 */
export function ownerLabel(ownerType: unknown): string {
  const key = String(ownerType ?? "").trim().toLowerCase();
  return OWNER_LABELS[key] ?? OWNER_NOT_STATED;
}
