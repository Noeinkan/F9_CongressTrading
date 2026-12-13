import { Group, Menu, Stack, Text } from "@mantine/core";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { useMemo, useState } from "react";

import { DonateButton } from "./DonateButton";
import { FeedbackButton } from "./FeedbackButton";
import { NightlyStatus } from "./NightlyStatus";
import { PeriodFilter } from "./PeriodFilter";
import { RefreshControl } from "./RefreshControl";
import { BackToSibling, SiblingAppsMenu, useCurrentTicker, useSiblingApps } from "./SiblingApps";
import { UserMenu } from "./UserMenu";
import { useDemoStatus } from "@/api/demo";
import { siblingLabel, siblingUrl } from "@/config/siblingApps";
import { useCompactTopBar } from "@/hooks/useMediaQuery";
import { kofiUrl } from "@/utils/format";

export const NAV_ITEMS = [
  { to: "/", label: "Home" },
  { to: "/executive", label: "Executive" },
  { to: "/members", label: "Members" },
  { to: "/tickers", label: "Tickers" },
  { to: "/patterns", label: "Patterns" },
  { to: "/review", label: "Review Queue" },
  { to: "/raw", label: "Raw Data" },
] as const;

export type NavItem = (typeof NAV_ITEMS)[number];

const burgerStyle = {
  background: "transparent",
  border: "1px solid var(--mantine-color-gray-3)",
  borderRadius: 4,
  padding: "4px 8px",
  cursor: "pointer",
  fontSize: 18,
  lineHeight: 1,
} as const;

/**
 * Phones have room for one row: the pages, the sibling apps, Feedback and
 * Support live in this menu; the bar keeps the time frame, Refresh and account.
 */
function MobilePagesMenu({
  items,
  onFeedback,
  showNightly,
}: {
  items: readonly NavItem[];
  showNightly: boolean;
  onFeedback: () => void;
}) {
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const siblings = useSiblingApps();
  const ticker = useCurrentTicker();
  const supportUrl = kofiUrl();
  return (
    <Menu position="bottom-start" shadow="md" width={220}>
      <Menu.Target>
        <button
          type="button"
          aria-label="Dashboard pages"
          data-testid="topbar-pages-menu"
          style={burgerStyle}
        >
          ☰
        </button>
      </Menu.Target>
      <Menu.Dropdown>
        {items.map((item) => {
          const active = isActive(location.pathname, item.to);
          return (
            <Menu.Item
              key={item.to}
              component={Link}
              to={`${item.to}${periodSearch(searchParams)}`}
              fw={active ? 600 : 400}
              c={active ? "navy.7" : undefined}
            >
              {item.label}
            </Menu.Item>
          );
        })}
        {siblings.length > 0 ? (
          <>
            <Menu.Divider />
            <Menu.Label>{ticker ? `Open ${ticker} in` : "Other apps"}</Menu.Label>
            {siblings.map((key) => (
              <Menu.Item
                key={key}
                component="a"
                href={siblingUrl(key, ticker) ?? undefined}
                data-testid={`mobile-sibling-${key}`}
              >
                {siblingLabel(key)}
              </Menu.Item>
            ))}
          </>
        ) : null}
        <Menu.Divider />
        {showNightly ? <NightlyStatus inline /> : null}
        <Menu.Item onClick={onFeedback} data-testid="mobile-feedback">
          Feedback
        </Menu.Item>
        {supportUrl ? (
          <Menu.Item
            component="a"
            href={supportUrl}
            target="_blank"
            rel="noopener noreferrer"
            c="orange.8"
            data-testid="mobile-support"
          >
            Support on Ko-fi
          </Menu.Item>
        ) : null}
      </Menu.Dropdown>
    </Menu>
  );
}

export function TopBar() {
  const location = useLocation();
  const compact = useCompactTopBar();
  const navItems = useVisibleNavItems();
  // The refresh runs the disclosure ingest against the Clerk. The demo serves a
  // frozen snapshot and the API refuses the call anyway, so the control is
  // hidden rather than left to fail under a stranger's click.
  const isDemo = useDemoStatus().data?.enabled ?? false;
  const [feedbackOpen, setFeedbackOpen] = useState(false);

  if (compact) {
    return (
      <Group
        h="100%"
        px="sm"
        justify="space-between"
        wrap="nowrap"
        gap={6}
        data-testid="topbar-mobile"
      >
        <Group gap={6} wrap="nowrap" style={{ minWidth: 0, flex: 1 }}>
          <MobilePagesMenu
            items={navItems}
            onFeedback={() => setFeedbackOpen(true)}
            showNightly={!isDemo}
          />
          <Text
            component={Link}
            to="/"
            fw={700}
            fz="md"
            c="navy.7"
            truncate
            style={{ textDecoration: "none", minWidth: 0 }}
          >
            Congress Trading
          </Text>
        </Group>
        <Group gap={6} wrap="nowrap">
          <PeriodFilter />
          {isDemo ? null : <RefreshControl />}
          <UserMenu />
        </Group>
        <FeedbackButton
          hideTrigger
          externalOpen={feedbackOpen}
          onClose={() => setFeedbackOpen(false)}
        />
      </Group>
    );
  }

  return (
    <Group h="100%" px="md" justify="space-between" wrap="nowrap" gap="sm" className="dashboard-topbar">
      <Group gap="sm" wrap="nowrap">
        <Text
          component={Link}
          to="/"
          fw={700}
          fz="lg"
          c="navy.7"
          style={{ textDecoration: "none" }}
        >
          Congress Trading
        </Text>
      </Group>
      <Group gap="md" component="nav" aria-label="Dashboard pages">
        {navItems.map((item) => (
          <NavLink key={item.to} item={item} active={isActive(location.pathname, item.to)} />
        ))}
      </Group>
      <Group gap="sm" wrap="nowrap">
        <PeriodFilter />
        {isDemo ? null : (
          // Stacked: the bar has no width to spare next to the page links.
          <Stack gap={2}>
            <RefreshControl />
            <NightlyStatus />
          </Stack>
        )}
        <BackToSibling />
        <SiblingAppsMenu />
        <FeedbackButton />
        <DonateButton />
        <UserMenu />
      </Group>
    </Group>
  );
}

/**
 * Nav minus whatever the demo snapshot has no data for.
 *
 * The Executive page needs OGE filings the frozen capture does not contain, and
 * a nav item leading to a blank page makes a demo read as broken rather than as
 * deliberately limited. Off-demo this returns every item, unchanged.
 */
export function useVisibleNavItems(): readonly NavItem[] {
  const { data } = useDemoStatus();
  return useMemo(() => {
    const hidden = data?.enabled ? data.hiddenRoutes ?? [] : [];
    return hidden.length ? NAV_ITEMS.filter((item) => !hidden.includes(item.to)) : NAV_ITEMS;
  }, [data]);
}

/** Preserve period filters when switching pages so the slice stays shareable. */
function periodSearch(searchParams: URLSearchParams): string {
  const q = new URLSearchParams();
  const lookback = searchParams.get("lookback");
  const quarters = searchParams.get("quarters");
  if (lookback) q.set("lookback", lookback);
  if (quarters) q.set("quarters", quarters);
  const qs = q.toString();
  return qs ? `?${qs}` : "";
}

function NavLink({ item, active }: { item: NavItem; active: boolean }) {
  const [searchParams] = useSearchParams();
  const to = useMemo(
    () => `${item.to}${periodSearch(searchParams)}`,
    [item.to, searchParams],
  );
  return (
    <Text
      component={Link}
      to={to}
      size="sm"
      fw={active ? 600 : 400}
      c={active ? "navy.7" : "dimmed"}
      data-testid={`nav-link-${item.to === "/" ? "home" : item.to.slice(1)}`}
      aria-current={active ? "page" : undefined}
    >
      {item.label}
    </Text>
  );
}

export function isActive(pathname: string, to: string): boolean {
  if (to === "/") {
    return pathname === "/";
  }
  return pathname === to || pathname.startsWith(`${to}/`);
}
