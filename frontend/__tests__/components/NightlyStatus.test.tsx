import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { formatUpdateTime, NightlyStatus } from "@/components/NightlyStatus";

const apiFetch = vi.fn();
vi.mock("@/api/client", () => ({ apiFetch: (...args: unknown[]) => apiFetch(...args) }));

function renderStatus(inline = false) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MantineProvider>
        <NightlyStatus inline={inline} />
      </MantineProvider>
    </QueryClientProvider>,
  );
}

describe("NightlyStatus", () => {
  it("shows when the night last updated the data", async () => {
    apiFetch.mockResolvedValue({ state: "ok", detail: "", last_update_at: new Date().toISOString() });
    renderStatus();
    expect(await screen.findByTestId("nightly-status")).toHaveTextContent(
      /^Auto-update: today \d\d:\d\d$/,
    );
  });

  it("flags a missed night and says why in the phone menu", async () => {
    apiFetch.mockResolvedValue({
      state: "missed",
      detail: "The nightly update did not run.",
      last_update_at: "2026-01-02T03:31:00",
    });
    renderStatus(true);
    const line = await screen.findByTestId("nightly-status");
    expect(line).toHaveTextContent("02/01/2026");
    expect(line).toHaveTextContent("The nightly update did not run.");
  });

  it("names yesterday and an empty history", () => {
    const now = new Date(2026, 11, 12, 9, 0);
    expect(formatUpdateTime("2026-12-11T03:31:00", now)).toBe("yesterday 03:31");
    expect(formatUpdateTime(null, now)).toBe("none yet");
  });
});
