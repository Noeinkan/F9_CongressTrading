import { Badge, Text, Tooltip, type MantineColor } from "@mantine/core";

import type { TimingRow, TimingVerdict } from "@/api/types";

export const VERDICT: Record<TimingVerdict, { label: string; color: MantineColor }> = {
  better: { label: "Better than chance", color: "teal" },
  worse: { label: "Worse than chance", color: "red" },
  unclear: { label: "Could be chance", color: "gray" },
  too_few: { label: "Too few trades", color: "gray" },
};

/** A person's overall 0-100 timing score; a dash when it would rest on too few trades. */
export function TimingScore({ row }: { row: TimingRow | undefined }) {
  if (!row || row.score == null || row.verdict === "too_few") {
    return (
      <Tooltip label="Too few trades with prices on both sides to score" withArrow>
        <Text component="span" size="sm" c="dimmed">
          —
        </Text>
      </Tooltip>
    );
  }
  const { label, color } = VERDICT[row.verdict];
  return (
    <Tooltip
      label={`${label}: ${row.trades} trades on ${row.days} days, all stocks. 50 is what random days give.`}
      withArrow
      multiline
      maw={280}
    >
      <Badge color={color} variant="light">
        {Math.round(row.score)}
      </Badge>
    </Tooltip>
  );
}
