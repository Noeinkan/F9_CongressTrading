import { Menu } from "@mantine/core";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigationType, useSearchParams } from "react-router-dom";

import { useDemoStatus } from "@/api/demo";

import { FeedbackButton } from "./FeedbackButton";
import { LogoutMenuItem, MenuExtras } from "./MenuExtras";
import "./PhoneNav.css";
import { isActive, periodSearch, useVisibleNavItems } from "./TopBar";

const ICONS: Record<string, ReactNode> = {
  "/": <path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z" />,
  "/tickers": <path d="M4 17l5-6 4 3 7-9M15 5h5v5" />,
  "/members": (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 20c1-4 4-6 8-6s7 2 8 6" />
    </>
  ),
  "/patterns": <path d="M5 20v-7M12 20V4M19 20v-11" />,
  more: <path d="M5 12h.01M12 12h.01M19 12h.01" strokeWidth="3.5" />,
};

/** Pages with a button of their own; the others sit under More. */
const PRIMARY = ["/", "/tickers", "/members", "/patterns"];

function Icon({ name }: { name: string }) {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      {ICONS[name]}
    </svg>
  );
}

/**
 * A page already in the cache paints at once, so the browser would keep the old
 * scroll position and open it halfway down. Back and forward are left alone.
 */
function useStartAtTop() {
  const location = useLocation();
  const type = useNavigationType();
  const tapped = useRef(false);
  const lastPath = useRef(location.pathname);
  useEffect(() => {
    const changed = lastPath.current !== location.pathname;
    lastPath.current = location.pathname;
    if (tapped.current || (changed && type !== "POP" && !location.hash)) window.scrollTo(0, 0);
    tapped.current = false;
  }, [location, type]);
  return () => {
    tapped.current = true;
  };
}

/** The phone's page switcher: a bar fixed at the bottom, in reach of the thumb. */
export function PhoneNav() {
  const { pathname } = useLocation();
  const [searchParams] = useSearchParams();
  const items = useVisibleNavItems();
  const isDemo = useDemoStatus().data?.enabled ?? false;
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const onTap = useStartAtTop();
  const search = periodSearch(searchParams);

  const primary = PRIMARY.flatMap((to) => items.filter((item) => item.to === to));
  const rest = items.filter((item) => !PRIMARY.includes(item.to));
  const inRest = rest.some((item) => isActive(pathname, item.to));

  return (
    <nav className="phone-nav" aria-label="Dashboard pages" data-testid="phone-nav">
      {primary.map((item) => (
        <Link
          key={item.to}
          to={`${item.to}${search}`}
          onClick={onTap}
          className="phone-nav-item"
          aria-current={isActive(pathname, item.to) ? "page" : undefined}
        >
          <Icon name={item.to} />
          {item.label}
        </Link>
      ))}
      <Menu position="top-end" shadow="md" width={240}>
        <Menu.Target>
          <button
            type="button"
            className="phone-nav-item"
            data-active={inRest || undefined}
            data-testid="phone-nav-more"
          >
            <Icon name="more" />
            More
          </button>
        </Menu.Target>
        <Menu.Dropdown>
          {rest.map((item) => (
            <Menu.Item
              key={item.to}
              component={Link}
              to={`${item.to}${search}`}
              onClick={onTap}
              fw={isActive(pathname, item.to) ? 600 : 400}
              c={isActive(pathname, item.to) ? "navy.7" : undefined}
            >
              {item.label}
            </Menu.Item>
          ))}
          <MenuExtras onFeedback={() => setFeedbackOpen(true)} showNightly={!isDemo} />
          <LogoutMenuItem />
        </Menu.Dropdown>
      </Menu>
      <FeedbackButton
        hideTrigger
        externalOpen={feedbackOpen}
        onClose={() => setFeedbackOpen(false)}
      />
    </nav>
  );
}
