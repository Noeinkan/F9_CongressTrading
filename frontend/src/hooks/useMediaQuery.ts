import { useMediaQuery as useMantineMediaQuery } from "@mantine/hooks";

/** Breakpoint name → Mantine media query (matches Mantine v8 default breakpoints). */
export type Breakpoint = "xs" | "sm" | "md" | "lg" | "xl";

const QUERIES: Record<Breakpoint, string> = {
  xs: "(max-width: 575.98px)",
  sm: "(min-width: 576px)",
  md: "(min-width: 768px)",
  lg: "(min-width: 992px)",
  xl: "(min-width: 1200px)",
};

/**
 * Mantine's `useMediaQuery` returns `false` on the server (and during the first
 * client render under jsdom tests where `matchMedia` matches the stub in
 * `__tests__/setup.ts`). Tests that need a deterministic value should
 * `vi.spyOn(useMediaQuery, "useMediaQuery").mockReturnValue(true)` via
 * Mantine's actual import path.
 */
export function useMediaQuery(breakpoint: Breakpoint): boolean {
  return useMantineMediaQuery(QUERIES[breakpoint]);
}

/** True on small viewports (phones). Used by the shell to switch to burger nav. */
export function useIsMobile(): boolean {
  return !useMediaQuery("sm");
}

/**
 * True on phones only (below 576px). Unlike `useIsMobile`, right from the first
 * render, so neither layout flashes before the other.
 */
export function useIsPhone(): boolean {
  return useMantineMediaQuery(QUERIES.xs, undefined, { getInitialValueInEffect: false });
}

/**
 * True below Mantine's `lg` (992px): too narrow for the inline nav plus the
 * top-bar controls, so the bar collapses to one row with a ☰ menu.
 */
export function useCompactTopBar(): boolean {
  return !useMediaQuery("lg");
}
