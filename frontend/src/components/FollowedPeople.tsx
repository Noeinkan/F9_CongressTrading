import { Alert, Anchor, Badge, Group, Stack, Table, Text } from "@mantine/core";
import { useState } from "react";

import { usePatternsFollowed } from "@/api/patterns";
import type { FollowedHorizon, FollowedResult } from "@/api/types";
import { COPY } from "@/copy";
import { formatDate, formatSignedPercent, returnColor } from "@/utils/format";

import { CardTable } from "./CardTable";
import { ChartCard } from "./ChartCard";
import { FollowedWorking } from "./FollowedWorking";
import { MemberLink } from "./MemberLink";
import { TimingScore } from "./TimingScore";

type Selection = { member: string; horizon: FollowedHorizon };

function ResultCell({ result, label, onOpen }: { result: FollowedResult; label: string; onOpen: () => void }) {
  if (result.edge_pct == null) {
    return (
      <Text component="span" size="sm" c="dimmed">
        —
      </Text>
    );
  }
  return (
    <Group gap={6} wrap="nowrap">
      <Anchor component="button" type="button" size="sm" fw={600} onClick={onOpen} aria-label={label}
        c={returnColor(result.edge_pct)} td="underline">
        {formatSignedPercent(result.edge_pct)}
      </Anchor>
      <Text component="span" size="xs" c="dimmed">
        {result.trades} {result.trades === 1 ? "trade" : "trades"}
      </Text>
    </Group>
  );
}

/** Who the Telegram alerts cover, why, and the result behind it. */
export function FollowedPeople() {
  const { data, isError } = usePatternsFollowed();
  const [selection, setSelection] = useState<Selection | null>(null);

  return (
    <ChartCard collapsible title={COPY.patterns.followed} caption={COPY.patterns.followedCaption} testId="patterns-followed">
      {isError ? (
        <Text c="red">Could not load the people you follow.</Text>
      ) : !data ? (
        <Text c="dimmed">Comparing each trade with the S&amp;P 500…</Text>
      ) : (
        <Stack gap="sm">
          {data.follow_only ? null : (
            <Alert color="yellow" variant="light">
              Telegram alerts are not limited to this list at the moment.
            </Alert>
          )}
          {data.rows.length === 0 ? (
            <Text c="dimmed" data-testid="patterns-followed-empty">
              {COPY.patterns.followedEmpty}
            </Text>
          ) : (
            <CardTable minWidth={820} phoneSpans={[12, 12, 6, 6, 6, 6]}>
              <Table striped data-testid="patterns-followed-table">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Politician</Table.Th>
                    <Table.Th>Why</Table.Th>
                    <Table.Th data-phone-label="After 90 days">Vs S&amp;P 500 after {data.short_days} days</Table.Th>
                    <Table.Th data-phone-label="After a year">Vs S&amp;P 500 after a year</Table.Th>
                    <Table.Th>Timing score</Table.Th>
                    <Table.Th>Last filing</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {data.rows.map((row) => (
                    <Table.Tr key={row.member}>
                      <Table.Td>
                        <MemberLink name={row.member} />
                      </Table.Td>
                      <Table.Td>
                        <Group gap={4}>
                          {row.reasons.map((reason) => (
                            <Badge key={reason} variant="light" tt="none">
                              {reason}
                            </Badge>
                          ))}
                          {!row.timing || row.timing.verdict === "too_few" ? (
                            <Badge variant="outline" color="gray" tt="none">
                              too few trades to judge
                            </Badge>
                          ) : null}
                        </Group>
                      </Table.Td>
                      <Table.Td>
                        <ResultCell
                          result={row.short}
                          label={`Check ${row.member} after ${data.short_days} days`}
                          onOpen={() => setSelection({ member: row.member, horizon: "90" })}
                        />
                      </Table.Td>
                      <Table.Td>
                        <ResultCell
                          result={row.long}
                          label={`Check ${row.member} after a year`}
                          onOpen={() => setSelection({ member: row.member, horizon: "365" })}
                        />
                      </Table.Td>
                      <Table.Td>
                        <TimingScore row={row.timing ?? undefined} />
                      </Table.Td>
                      <Table.Td>{formatDate(row.last_filed)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </CardTable>
          )}
          <Text size="xs" c="dimmed">
            Places are worked out once a month among people who filed in the last year; the results here are today&apos;s,
            so the order can differ a little. Options, bonds and trades too recent to have a later price are left out.
            {data.missing.length ? ` On your list but with no trades in the database: ${data.missing.join(", ")}.` : ""}{" "}
            In our tests past results did not predict later ones.
          </Text>
        </Stack>
      )}
      {selection ? (
        <FollowedWorking
          key={selection.member}
          member={selection.member}
          initialHorizon={selection.horizon}
          onClose={() => setSelection(null)}
        />
      ) : null}
    </ChartCard>
  );
}
