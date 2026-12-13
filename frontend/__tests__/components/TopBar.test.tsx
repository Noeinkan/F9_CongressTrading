import { MantineProvider } from "@mantine/core";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FilterProvider } from "@/components/FilterContext";
import { TopBar } from "@/components/TopBar";

const compactMock = vi.fn(() => false);

vi.mock("@/hooks/useMediaQuery", async () => {
  const actual =
    await vi.importActual<typeof import("@/hooks/useMediaQuery")>(
      "@/hooks/useMediaQuery",
    );
  return {
    ...actual,
    useIsMobile: () => compactMock(),
    useCompactTopBar: () => compactMock(),
  };
});

const useSessionQueryMock = vi.fn();
vi.mock("@/api/auth", () => ({
  useSessionQuery: () => useSessionQueryMock(),
  useLogout: () => ({ mutate: vi.fn(), isPending: false }),
}));

// TopBar filters its nav by the demo status, so it is a query consumer now.
// Mocked rather than wrapped in a QueryClientProvider, matching the auth mock
// above: these tests are about the bar, not about data fetching.
const useDemoStatusMock = vi.fn();
vi.mock("@/api/demo", () => ({
  useDemoStatus: () => useDemoStatusMock(),
}));

// The refresh control polls the API; stub it so the bar renders without a client.
vi.mock("@/components/RefreshControl", () => ({
  RefreshControl: () => <div data-testid="topbar-refresh" />,
}));

vi.mock("@/components/NightlyStatus", () => ({
  NightlyStatus: () => <div data-testid="nightly-status" />,
}));

function renderTopBar(path = "/") {
  return render(
    <MantineProvider>
      <MemoryRouter initialEntries={[path]}>
        <FilterProvider>
          <TopBar />
          <LocationProbe />
        </FilterProvider>
      </MemoryRouter>
    </MantineProvider>,
  );
}

function LocationProbe() {
  const { search } = useLocation();
  return <span data-testid="location-search">{search}</span>;
}

describe("TopBar", () => {
  beforeEach(() => {
    useSessionQueryMock.mockReturnValue({
      data: { authenticated: true, auth_required: true, user: "admin" },
    });
    useDemoStatusMock.mockReturnValue({ data: { enabled: false } });
    compactMock.mockReturnValue(false);
  });

  it("shows the brand", () => {
    renderTopBar();
    expect(screen.getByText(/congress trading/i)).toBeInTheDocument();
  });

  it("has no sidebar toggle or pages menu on desktop", () => {
    renderTopBar();
    expect(screen.queryByTestId("topbar-burger")).not.toBeInTheDocument();
    expect(screen.queryByTestId("topbar-pages-menu")).not.toBeInTheDocument();
  });

  it("shows the refresh control off-demo", () => {
    renderTopBar();
    expect(screen.getByTestId("topbar-refresh")).toBeInTheDocument();
    expect(screen.getByTestId("nightly-status")).toBeInTheDocument();
  });

  it("hides the refresh control on the demo", () => {
    useDemoStatusMock.mockReturnValue({ data: { enabled: true, hiddenRoutes: [] } });
    renderTopBar();
    expect(screen.queryByTestId("topbar-refresh")).not.toBeInTheDocument();
    expect(screen.queryByTestId("nightly-status")).not.toBeInTheDocument();
  });

  it("shows all 6 nav links on desktop", () => {
    renderTopBar();
    expect(screen.getByTestId("nav-link-home")).toHaveTextContent("Home");
    expect(screen.getByTestId("nav-link-members")).toHaveTextContent("Members");
    expect(screen.getByTestId("nav-link-tickers")).toHaveTextContent("Tickers");
    expect(screen.getByTestId("nav-link-patterns")).toHaveTextContent("Patterns");
    expect(screen.getByTestId("nav-link-review")).toHaveTextContent("Review Queue");
    expect(screen.getByTestId("nav-link-raw")).toHaveTextContent("Raw Data");
  });

  it("uses Home for both chambers and keeps Executive in the full dashboard", () => {
    renderTopBar();
    expect(screen.getByTestId("nav-link-executive")).toBeInTheDocument();
    expect(screen.queryByTestId("nav-link-senate")).not.toBeInTheDocument();
  });

  it("drops the routes the demo snapshot has no data for", () => {
    useDemoStatusMock.mockReturnValue({
      data: { enabled: true, hiddenRoutes: ["/executive"] },
    });
    renderTopBar();
    expect(screen.queryByTestId("nav-link-executive")).not.toBeInTheDocument();
    // Everything else survives — this hides empty pages, not the dashboard.
    expect(screen.getByTestId("nav-link-members")).toBeInTheDocument();
    expect(screen.getByTestId("nav-link-raw")).toBeInTheDocument();
  });

  it("marks the active link with aria-current", () => {
    renderTopBar("/members");
    expect(screen.getByTestId("nav-link-members")).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByTestId("nav-link-home")).not.toHaveAttribute("aria-current");
  });

  it("treats nested paths as belonging to their parent page", () => {
    renderTopBar("/members/someone");
    expect(screen.getByTestId("nav-link-members")).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("renders the Support CTA as an external link to Ko-fi", () => {
    renderTopBar();
    const link = screen.getByTestId("topbar-donate");
    // "Support", never "Donate": Ko-fi reserves donation wording for
    // registered non-profits. See DonateButton.test.tsx.
    expect(link).toHaveTextContent("Support");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link.getAttribute("href")).toMatch(/^https:\/\/ko-fi\.com\//);
  });

  it("renders the Feedback trigger next to the Support CTA", () => {
    renderTopBar();
    expect(screen.getByTestId("topbar-feedback")).toHaveTextContent("Feedback");
  });

  it("shows the time frame filter, defaulting to 1 year", () => {
    renderTopBar();
    expect(screen.getByTestId("topbar-period")).toHaveValue("1 year");
  });

  it("reads the time frame from the URL", () => {
    renderTopBar("/members?lookback=6m");
    expect(screen.getByTestId("topbar-period")).toHaveValue("6 months");
  });

  it("picking 3 months writes lookback=3m into the URL and the nav links", async () => {
    // Mantine's combobox scrolls the active option into view; jsdom has no layout.
    Element.prototype.scrollIntoView = vi.fn();
    const user = userEvent.setup();
    renderTopBar();
    await user.click(screen.getByTestId("topbar-period"));
    await user.click(await screen.findByText("3 months"));
    expect(screen.getByTestId("location-search")).toHaveTextContent("?lookback=3m");
    expect(screen.getByTestId("nav-link-members")).toHaveAttribute(
      "href",
      "/members?lookback=3m",
    );
  });

  it("keeps the time frame filter on the demo", () => {
    useDemoStatusMock.mockReturnValue({ data: { enabled: true, hiddenRoutes: [] } });
    renderTopBar();
    expect(within(document.body).getByTestId("topbar-period")).toBeInTheDocument();
  });

  describe("narrow screens", () => {
    beforeEach(() => {
      compactMock.mockReturnValue(true);
      Element.prototype.scrollIntoView = vi.fn();
    });

    it("keeps one row: menu, title, time frame, refresh — no inline nav or pills", () => {
      renderTopBar();
      expect(screen.getByTestId("topbar-mobile")).toBeInTheDocument();
      expect(screen.getByTestId("topbar-pages-menu")).toBeInTheDocument();
      expect(screen.getByTestId("topbar-period")).toBeInTheDocument();
      expect(screen.getByTestId("topbar-refresh")).toBeInTheDocument();
      expect(screen.queryByTestId("nav-link-members")).not.toBeInTheDocument();
      expect(screen.queryByTestId("topbar-donate")).not.toBeInTheDocument();
      expect(screen.getByTestId("topbar-feedback")).not.toBeVisible();
    });

    it("lists the pages, Feedback and Support in the menu", async () => {
      const user = userEvent.setup();
      renderTopBar("/?lookback=6m");
      await user.click(screen.getByTestId("topbar-pages-menu"));
      const members = await screen.findByRole("menuitem", { name: "Members" });
      expect(members).toHaveAttribute("href", "/members?lookback=6m");
      expect(screen.getByTestId("mobile-feedback")).toBeInTheDocument();
      expect(screen.getByTestId("mobile-support").getAttribute("href")).toMatch(/^https:\/\/ko-fi\.com\//);
    });

    it("opens the feedback dialog from the menu", async () => {
      const user = userEvent.setup();
      renderTopBar();
      await user.click(screen.getByTestId("topbar-pages-menu"));
      await user.click(await screen.findByTestId("mobile-feedback"));
      expect(await screen.findByText("Tell me what you think")).toBeInTheDocument();
    });
  });
});
