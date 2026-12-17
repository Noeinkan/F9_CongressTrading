import { Flex, Group, MultiSelect, Stack, Switch, Text } from "@mantine/core";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import type { TickerCumulativeExposureRow } from "@/api/types";
import {
  buildCumulativeExposurePerMemberOption,
  CUMULATIVE_EXPOSURE_CHART_HEIGHT,
  cumulativeMemberColor,
} from "@/charts/cumulativeExposurePerMember";
import { TRADE_TYPE_COLOR } from "@/charts/palette";
import { COPY } from "@/copy";
import { useIsMobile } from "@/hooks/useMediaQuery";
import { hrefFromChartClick } from "@/utils/entityLinks";

import { EChartsChart } from "./EChartsChart";

type CumulativeExposurePerMemberProps = {
  members: string[];
  rows: TickerCumulativeExposureRow[];
  truncated?: boolean;
};

export function CumulativeExposurePerMember({
  members,
  rows,
  truncated,
}: CumulativeExposurePerMemberProps) {
  const navigate = useNavigate();
  const phone = useIsMobile();
  const [selection, setSelection] = useState<string[] | null>(null);
  const [showRanges, setShowRanges] = useState(false);
  const orderedMembers = useMemo(() => {
    const lastNetByMember = new Map<string, number>();
    rows.forEach((r) => {
      lastNetByMember.set(r.member, r.cumulative_net);
    });
    return [...members].sort((a, b) => {
      const ra = Math.abs(lastNetByMember.get(a) ?? 0);
      const rb = Math.abs(lastNetByMember.get(b) ?? 0);
      if (rb !== ra) return rb - ra;
      return a.localeCompare(b);
    });
  }, [members, rows]);

  const visibleMembers = selection === null
    ? orderedMembers.slice(0, 3)
    : orderedMembers.filter((member) => selection.includes(member));
  const option = buildCumulativeExposurePerMemberOption(rows, orderedMembers, {
    visibleMembers,
    showRanges,
    compact: phone,
  });
  const visibleSet = new Set(visibleMembers);
  const tradeTypes = [...new Set(
    rows.filter((row) => visibleSet.has(row.member)).map((row) => row.txn_type_label ?? "Unknown"),
  )];

  if (!rows.length || !members.length) {
    return <Text size="sm" c="dimmed">No disclosed trades in this period.</Text>;
  }

  return (
    <Stack gap="sm" data-testid="cumulative-exposure-per-member">
      <Text size="sm" c="dimmed" data-testid="cumulative-guide">
        {COPY.tickers.cumulativeGuideNote}
      </Text>

      <Flex direction={{ base: "column", sm: "row" }} gap="sm" align={{ sm: "end" }}>
        <MultiSelect
          label="Compare members"
          placeholder={visibleMembers.length ? "Add member" : "Select members"}
          data={orderedMembers}
          value={visibleMembers}
          onChange={setSelection}
          searchable
          hidePickedOptions
          nothingFoundMessage="No matching members"
          flex={1}
        />
        <Switch
          label="Show disclosure ranges"
          checked={showRanges}
          onChange={(event) => setShowRanges(event.currentTarget.checked)}
          mb={{ sm: 8 }}
        />
      </Flex>
      {truncated ? (
        <Text size="xs" c="dimmed">
          Choose from the {members.length} members with the most trades in this period.
        </Text>
      ) : null}

      {option ? (
        <Group gap="xs" aria-label="Member line colors">
          {visibleMembers.map((member) => (
            <Group gap={5} key={member} wrap="nowrap">
              <span
                aria-hidden
                style={{
                  width: 14,
                  height: 3,
                  borderRadius: 2,
                  background: cumulativeMemberColor(orderedMembers.indexOf(member)),
                }}
              />
              <Text size="xs" fw={600}>{member}</Text>
            </Group>
          ))}
        </Group>
      ) : null}

      <EChartsChart
        option={option}
        height={phone ? 300 : CUMULATIVE_EXPOSURE_CHART_HEIGHT}
        notMerge
        lazyUpdate
        testId="cumulative-exposure-chart"
        onEvents={{
          click: (params: unknown) => {
            const href = hrefFromChartClick(
              params as {
                componentType?: string;
                name?: string;
                value?: unknown;
                seriesName?: string;
              },
              "member",
            );
            if (href) navigate(href);
          },
        }}
      />
      {option ? (
        <Group gap="sm" data-testid="cumulative-legend">
          <Text size="xs" fw={600}>Trade markers</Text>
          {tradeTypes.map((type) => (
            <Group gap={5} key={type} wrap="nowrap">
              <span
                aria-hidden
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: "50%",
                  background: TRADE_TYPE_COLOR[type] ?? "#64748b",
                }}
              />
              <Text size="xs" c="dimmed">{type}</Text>
            </Group>
          ))}
        </Group>
      ) : (
        <Text size="sm" c="dimmed" py="lg" ta="center">
          Select a member to see their net disclosed trades.
        </Text>
      )}
    </Stack>
  );
}
