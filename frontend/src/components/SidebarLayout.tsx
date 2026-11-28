import { AppShell as MantineAppShell } from "@mantine/core";
import { Outlet, useMatch } from "react-router-dom";

import { useCompactTopBar } from "@/hooks/useMediaQuery";

import { DemoBanner } from "./DemoBanner";
import { DemoWall } from "./DemoWall";
import { FilterProvider } from "./FilterContext";
import { TopBar } from "./TopBar";

/**
 * Persistent shell: top bar with brand, nav, time frame, refresh and user menu.
 *
 * There is no left sidebar. `FilterProvider` wraps every page with the period
 * the top bar's `PeriodFilter` sets, kept in `?lookback=` so links carry it.
 */
export function SidebarLayout() {
  const home = useMatch("/");
  const members = useMatch("/members");
  // Below 992px the TopBar collapses to one row with a ☰ menu; only wider
  // screens wrap the nav onto a second row (Home and Members).
  const compact = useCompactTopBar();
  const wrapTopBar = Boolean(home || members) && !compact;

  return (
    <FilterProvider>
      <DemoWall />
      <MantineAppShell
        className={wrapTopBar ? "responsive-dashboard-shell" : undefined}
        header={{ height: wrapTopBar ? { base: 104, lg: 64 } : 64 }}
        padding="md"
      >
        <MantineAppShell.Header>
          <TopBar />
        </MantineAppShell.Header>
        <MantineAppShell.Main>
          <DemoBanner />
          <Outlet />
        </MantineAppShell.Main>
      </MantineAppShell>
    </FilterProvider>
  );
}
