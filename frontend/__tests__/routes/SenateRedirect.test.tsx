import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { expect, it } from "vitest";

import { FilterProvider } from "@/components/FilterContext";
import { SenateRedirect } from "@/routes/SenateRedirect";

function Destination() {
  const { pathname, search, hash } = useLocation();
  return <div>{pathname}{search}{hash}</div>;
}

it("opens Home with Senate selected and preserves the shared date range and anchor", async () => {
  render(
    <MemoryRouter initialEntries={["/senate?lookback=2&quarters=1#home-filings-detail"]}>
      <Routes>
        <Route path="/senate" element={<SenateRedirect />} />
        <Route path="/" element={<FilterProvider><Destination /></FilterProvider>} />
      </Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByText("/?lookback=2y&quarters=1&chamber=senate#home-filings-detail")).toBeInTheDocument();
});
