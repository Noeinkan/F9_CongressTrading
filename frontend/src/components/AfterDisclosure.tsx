import { Badge, Group, Stack, Table, Text } from "@mantine/core";

import { useMemberAfterDisclosure } from "@/api/members";
import type { AfterDisclosureResult } from "@/api/types";
import { COPY } from "@/copy";
import { formatCount, formatDate, formatSignedPercent, returnColor } from "@/utils/format";

import { CardTable } from "./CardTable";
import { ChartCard } from "./ChartCard";

const VERDICTS = {
  clear: { label: "stands out", color: "teal" },
  could_be_luck: { label: "could be luck", color: "gray" },
  too_few: { label: "too few filings", color: "gray" },
} as const;

function ResultCell({ result }: { result: AfterDisclosureResult }) {
  const verdict = VERDICTS[result.verdict];
  return (
    <Stack gap={0}>
      <Group gap={6}>
        {result.edge_pct == null ? null : (
          // Green or red only when it means something: a coloured figure reads as a verdict.
          <Text component="span" size="sm" fw={600} c={result.verdict === "clear" ? returnColor(result.edge_pct) : undefined}>
            {formatSignedPercent(result.edge_pct, 2)}
          </Text>
        )}
        <Badge variant="light" color={verdict.color} tt="none">
          {verdict.label}
        </Badge>
      </Group>
      <Text size="xs" c="dimmed">
        {result.ahead_pct == null ? "" : `right on ${result.ahead_pct}% of `}
        {formatCount(result.shares)} shares, {formatCount(result.filing_days)} filing days
      </Text>
    </Stack>
  );
}

/** One politician's purchases and sales, 7 to 90 days after the public could see them. */
export function AfterDisclosure({ member }: { member: string }) {
  const { data, isError } = useMemberAfterDisclosure(member);
  const empty = data != null && data.first_filed == null;

  return (
    <ChartCard
      collapsible
      title={COPY.members.afterDisclosure}
      caption={COPY.members.afterDisclosureCaption}
      testId="members-after-disclosure"
    >
      {isError ? (
        <Text c="red">Could not work out the results after disclosure.</Text>
      ) : !data ? (
        <Text c="dimmed">Comparing each filing with the S&amp;P 500…</Text>
      ) : empty ? (
        <Text c="dimmed">No filing of theirs lists a share that can be followed.</Text>
      ) : (
        <Stack gap="sm" maw={960}>
          <CardTable minWidth={620} phoneSpans={[12, 12, 12]}>
            <Table striped data-testid="members-after-disclosure-table">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>After</Table.Th>
                  <Table.Th>Buying what they bought</Table.Th>
                  <Table.Th>Avoiding what they sold</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.rows.map((row) => (
                  <Table.Tr key={row.days}>
                    <Table.Td>{row.days} days</Table.Td>
                    <Table.Td>
                      <ResultCell result={row.purchases} />
                    </Table.Td>
                    <Table.Td>
                      <ResultCell result={row.sales} />
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </CardTable>
          <Text size="xs" c="dimmed">
            Filings from {formatDate(data.first_filed)} to {formatDate(data.last_filed)}. Purchases are after{" "}
            {data.cost_pct.toFixed(2)}% of trading costs. For sales, plus means the share then did worse than the S&amp;P
            500. Shares filed on the same day are averaged first, so a long filing counts once. &quot;Could be
            luck&quot; means the average is too small for its ups and downs, or is not positive in both halves of their
            filings. &quot;Stands out&quot; is not a signal to follow:{" "}
            {data.everyone
              ? `on ${formatDate(data.everyone.as_of)}, ${formatCount(data.everyone.stand_out)} of the ${formatCount(data.everyone.results)} results of all politicians stood out, and luck alone usually gives between ${data.everyone.luck_low} and ${data.everyone.luck_high}.`
              : "with hundreds of politicians, some stand out by luck alone."}{" "}
            Options, bonds and funds are left out.
            {data.tickers_without_prices
              ? ` No prices for ${formatCount(data.tickers_without_prices)} of their tickers, often companies that no longer trade.`
              : ""}
          </Text>
        </Stack>
      )}
    </ChartCard>
  );
}
