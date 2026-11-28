import { AppShell as MantineAppShell } from "@mantine/core";
import { Outlet, useMatch } from "react-router-dom";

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
  const wrapTopBar = Boolean(home || members);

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
