import { AppShell as MantineAppShell } from "@mantine/core";
import { Outlet, useMatch } from "react-router-dom";

import { useCompactTopBar, useIsPhone } from "@/hooks/useMediaQuery";

import { DemoBanner } from "./DemoBanner";
import { DemoWall } from "./DemoWall";
import { FilterProvider } from "./FilterContext";
import { PhoneNav } from "./PhoneNav";
import { TopBar } from "./TopBar";

/**
 * Persistent shell: top bar with brand, nav, time frame, refresh and user menu.
 *
 * On a phone the pages are in a bar at the bottom (`PhoneNav`).
 * There is no left sidebar. `FilterProvider` wraps every page with the period
 * the top bar's `PeriodFilter` sets, kept in `?lookback=` so links carry it.
 */
export function SidebarLayout() {
  const home = useMatch("/");
  const members = useMatch("/members");
  // Below 992px the TopBar collapses to one row with a ☰ menu; only wider
  // screens wrap the nav onto a second row (Home and Members).
  const compact = useCompactTopBar();
  const phone = useIsPhone();
  const wrapTopBar = Boolean(home || members) && !compact;

  return (
    <FilterProvider>
      <DemoWall />
      <MantineAppShell
        className={wrapTopBar ? "responsive-dashboard-shell" : undefined}
        header={{ height: wrapTopBar ? { base: 104, lg: 64 } : 64 }}
        footer={phone ? { height: 60 } : undefined}
        padding="md"
      >
        <MantineAppShell.Header>
          <TopBar />
        </MantineAppShell.Header>
        <MantineAppShell.Main>
          <DemoBanner />
          <Outlet />
        </MantineAppShell.Main>
        {phone ? (
          <MantineAppShell.Footer>
            <PhoneNav />
          </MantineAppShell.Footer>
        ) : null}
      </MantineAppShell>
    </FilterProvider>
  );
}
