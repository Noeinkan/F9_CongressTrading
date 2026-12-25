import { MantineProvider } from "@mantine/core";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FilterProvider } from "@/components/FilterContext";
import { PhoneNav } from "@/components/PhoneNav";

const useDemoStatusMock = vi.fn();
vi.mock("@/api/demo", () => ({ useDemoStatus: () => useDemoStatusMock() }));

const logout = vi.fn();
vi.mock("@/api/auth", () => ({
  useSessionQuery: () => ({ data: { authenticated: true, auth_required: true, user: "owner" } }),
  useLogout: () => ({ mutate: logout, isPending: false }),
}));

vi.mock("@/components/NightlyStatus", () => ({ NightlyStatus: () => null }));

function Path() {
  return <span data-testid="path">{useLocation().pathname}</span>;
}

function renderNav(path: string) {
  return render(
    <MantineProvider>
      <MemoryRouter initialEntries={[path]}>
        <FilterProvider>
          <PhoneNav />
          <Path />
        </FilterProvider>
      </MemoryRouter>
    </MantineProvider>,
  );
}

// hidden: true — jsdom has no layout, so Mantine takes the open menu for off-screen
// and sets display: none on it.
describe("PhoneNav", () => {
  const scrollTo = vi.fn();
  beforeEach(() => {
    scrollTo.mockClear();
    logout.mockClear();
    window.scrollTo = scrollTo as unknown as typeof window.scrollTo;
    useDemoStatusMock.mockReturnValue({ data: { enabled: false } });
  });

  it("marks the current page and keeps the time frame in the links", () => {
    renderNav("/tickers?ticker=MSFT&lookback=6m");
    expect(screen.getByRole("link", { name: "Tickers" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Members" })).toHaveAttribute(
      "href",
      "/members?lookback=6m",
    );
  });

  it("opens the tapped page at the top", async () => {
    renderNav("/tickers");
    expect(scrollTo).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("link", { name: "Members" }));
    expect(screen.getByTestId("path")).toHaveTextContent("/members");
    expect(scrollTo).toHaveBeenCalledWith(0, 0);
  });

  it("keeps the other pages, Feedback and Log out under More", async () => {
    renderNav("/raw");
    const more = screen.getByTestId("phone-nav-more");
    expect(more).toHaveAttribute("data-active");
    await userEvent.click(more);
    for (const name of ["Executive", "Review Queue", "Raw Data", "Feedback"]) {
      expect(await screen.findByRole("menuitem", { name, hidden: true })).toBeInTheDocument();
    }
    await userEvent.click(screen.getByTestId("mobile-logout"));
    expect(logout).toHaveBeenCalled();
  });

  it("leaves out the pages the demo has no data for", async () => {
    useDemoStatusMock.mockReturnValue({ data: { enabled: true, hiddenRoutes: ["/executive"] } });
    renderNav("/");
    await userEvent.click(screen.getByTestId("phone-nav-more"));
    expect(await screen.findByRole("menuitem", { name: "Raw Data", hidden: true })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Executive", hidden: true })).not.toBeInTheDocument();
  });
});
