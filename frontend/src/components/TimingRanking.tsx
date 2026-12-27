import { Badge, Stack, Table, Text } from "@mantine/core";

import { usePatternsTiming } from "@/api/patterns";
import type { PeriodParams } from "@/api/types";
import { COPY } from "@/copy";
import { formatCount, formatSignedPercent } from "@/utils/format";

import { CardTable } from "./CardTable";
import { ChartCard } from "./ChartCard";
import { MemberLink } from "./MemberLink";
import { VERDICT } from "./TimingScore";

const score = (value: number | null) => (value == null ? "—" : Math.round(value));

export function TimingRanking({ periodParams }: { periodParams: PeriodParams }) {
  const { data, isError } = usePatternsTiming(periodParams);
  return (
    <ChartCard collapsible title={COPY.patterns.timing} caption={COPY.patterns.timingCaption} testId="patterns-timing">
      {isError ? (
        <Text c="red">Could not load the timing scores.</Text>
      ) : !data ? (
        <Text c="dimmed">Comparing each trade with the prices around it…</Text>
      ) : (
        <Stack gap="sm">
          {data.rows.length === 0 ? (
            <Text c="dimmed" data-testid="patterns-timing-empty">
              {COPY.patterns.timingEmpty}
            </Text>
          ) : (
            <CardTable minWidth={900} phoneSpans={[9, 3, 12, 4, 4, 4, 6, 6]}>
              <Table striped data-testid="patterns-timing-table">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Politician</Table.Th>
                    <Table.Th>Score</Table.Th>
                    <Table.Th>Against chance</Table.Th>
                    <Table.Th>Buys</Table.Th>
                    <Table.Th>Sales</Table.Th>
                    <Table.Th data-phone-label="Vs S&P 500">
                      Vs S&amp;P 500 after {data.horizon_days} days
                    </Table.Th>
                    <Table.Th>Trades scored</Table.Th>
                    <Table.Th>Trading days</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {data.rows.map((row) => (
                    <Table.Tr key={row.member}>
                      <Table.Td>
                        <MemberLink name={row.member} />
                      </Table.Td>
                      <Table.Td fw={600}>{score(row.score)}</Table.Td>
                      <Table.Td>
                        <Badge color={VERDICT[row.verdict].color} variant="light">
                          {VERDICT[row.verdict].label}
                        </Badge>
                      </Table.Td>
                      <Table.Td>{score(row.buy_score)}</Table.Td>
                      <Table.Td>{score(row.sell_score)}</Table.Td>
                      <Table.Td>{formatSignedPercent(row.edge_pct)}</Table.Td>
                      <Table.Td>{formatCount(row.trades)}</Table.Td>
                      <Table.Td>{formatCount(row.days)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </CardTable>
          )}
          <Text size="xs" c="dimmed">
            {data.rows.length} of {data.members_checked} politicians have at least {data.min_trades} scored trades on{" "}
            {data.min_days} different days. {data.note} The S&amp;P 500 column is for information and does not rank
            anyone: a sale counts as a gain when the stock then does worse than the market.
          </Text>
        </Stack>
      )}
    </ChartCard>
  );
}
