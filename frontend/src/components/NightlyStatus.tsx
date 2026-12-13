import { Box, Text, Tooltip } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";

type NightlyStatusResponse = {
  state: "ok" | "running" | "problem" | "failed" | "missed" | "unknown";
  detail: string;
  last_update_at: string | null;
};

/** "today 03:31", "yesterday 03:31" or "02/12/2026", in the reader's own time. */
export function formatUpdateTime(iso: string | null, now = new Date()): string {
  const when = iso ? new Date(iso) : null;
  if (!when || Number.isNaN(when.getTime())) return "none yet";
  const time = when.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if (when.toDateString() === now.toDateString()) return `today ${time}`;
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  if (when.toDateString() === yesterday.toDateString()) return `yesterday ${time}`;
  return when.toLocaleDateString("en-GB");
}

/**
 * When the nightly job last updated the data, so nobody presses Refresh "just
 * in case". Red when a night was missed, failed or left something out.
 * `inline` is the phone menu, where a tooltip cannot be opened.
 */
export function NightlyStatus({ inline = false }: { inline?: boolean }) {
  const { data } = useQuery({
    queryKey: ["refresh", "nightly"],
    queryFn: () => apiFetch<NightlyStatusResponse>("/api/admin/nightly-status"),
    refetchInterval: 5 * 60 * 1000,
  });
  if (!data) return null;

  const bad = data.state === "problem" || data.state === "failed" || data.state === "missed";
  const color = bad ? "red.7" : "dimmed";
  const value = data.state === "running" ? "running now" : formatUpdateTime(data.last_update_at);

  if (inline) {
    return (
      <Box px="sm" py={6} data-testid="nightly-status">
        <Text size="xs" c={color}>
          Last automatic update: {value}
        </Text>
        {bad ? (
          <Text size="xs" c={color}>
            {data.detail}
          </Text>
        ) : null}
      </Box>
    );
  }
  return (
    <Tooltip label={`Last automatic update: ${value}. ${data.detail}`} multiline w={280} withArrow>
      <Box
        tabIndex={0}
        aria-label={`Last automatic update: ${value}. ${data.detail}`}
        data-testid="nightly-status"
        style={{ whiteSpace: "nowrap" }}
      >
        <Text fz={10} lh={1.2} c={color} fw={bad ? 700 : 400}>
          {bad ? "⚠ " : ""}Auto-update: {value}
        </Text>
      </Box>
    </Tooltip>
  );
}
