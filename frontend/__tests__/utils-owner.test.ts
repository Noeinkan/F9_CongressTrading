import { describe, expect, it } from "vitest";

import { ownerLabel } from "@/utils/owner";

describe("ownerLabel", () => {
  it.each([
    ["self", "Self"],
    ["filer", "Self"],
    ["spouse", "Spouse"],
    ["Dependent", "Dependent"],
    ["joint", "Joint"],
  ])("names %s", (raw, label) => {
    expect(ownerLabel(raw)).toBe(label);
  });

  it.each(["", null, undefined, "unspecified"])("does not guess for %s", (raw) => {
    expect(ownerLabel(raw)).toBe("Not stated");
  });
});
