import { Anchor, Button, Group, List, Modal, SegmentedControl, Stack, Table, Text } from "@mantine/core";
import { useState } from "react";

import { usePatternsFollowedTrades } from "@/api/patterns";
import type { FollowedHorizon, FollowedResult, FollowedTradeRow, FollowedTradesResponse } from "@/api/types";
import { useDemoLock } from "@/hooks/useDemoLock";
import { downloadFollowedCsv, yahooHistoryUrl } from "@/utils/followedCheck";
import { formatCount, formatDate, formatNumber, formatSignedPercent, returnColor } from "@/utils/format";

import { CardTable } from "./CardTable";
import { TickerLink } from "./TickerLink";

const FIRST_ROWS = 100;
const HORIZONS = [
  { value: "90", label: "90 days" },
  { value: "365", label: "1 year" },
];

const pct = (value: number | null) => formatSignedPercent(value, 2);

function Figure({ label, result }: { label: string; result: FollowedResult }) {
  return (
    <Stack gap={0}>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text fw={600} c={returnColor(result.edge_pct)}>
        {formatSignedPercent(result.edge_pct)}
      </Text>
      <Text size="xs" c="dimmed">
        {formatCount(result.trades)} trades, {formatCount(result.days)} days
      </Text>
    </Stack>
  );
}

/** The four steps from two prices to the headline, with this person's own figures. */
function Steps({ data, example }: { data: FollowedTradesResponse; example: FollowedTradeRow }) {
  const sold = example.direction === "sell";
  return (
    <List type="ordered" size="sm" spacing={4} data-testid="followed-steps">
      <List.Item>
        One trade: {example.ticker}, {sold ? "sold" : "bought"} {formatDate(example.transaction_date)}. Price{" "}
        {formatNumber(example.from_close)} → {formatNumber(example.to_close)} is {pct(example.stock_pct)}.
      </List.Item>
      <List.Item>
        The S&amp;P 500 fund SPY over the same dates: {formatNumber(example.spy_from)} → {formatNumber(example.spy_to)}{" "}
        is {pct(example.spy_pct)}. {sold ? "For a sale, market minus stock" : "Stock minus market"} gives{" "}
        {pct(example.edge_pct)}. A sale counts as good when the stock then does worse than the market.
      </List.Item>
      <List.Item>Trades made on the same day are averaged first (Day average), so one busy day counts once.</List.Item>
      <List.Item>
        Adding the {formatCount(data.result.days)} day averages gives {pct(data.days_sum_pct)}. Divided by{" "}
        {formatCount(data.result.days)} days: <b>{formatSignedPercent(data.result.edge_pct)}</b>.
      </List.Item>
    </List>
  );
}

function TradesTable({ rows }: { rows: FollowedTradeRow[] }) {
  return (
    <CardTable minWidth={1000} phoneSpans={[4, 4, 4, 6, 6, 4, 4, 4, 6, 6]}>
      <Table striped data-testid="followed-trades-table">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Traded</Table.Th>
            <Table.Th>Ticker</Table.Th>
            <Table.Th>Side</Table.Th>
            <Table.Th>Stock price</Table.Th>
            <Table.Th>SPY price</Table.Th>
            <Table.Th>Stock</Table.Th>
            <Table.Th>S&amp;P 500</Table.Th>
            <Table.Th>Result</Table.Th>
            <Table.Th>Day average</Table.Th>
            <Table.Th>Sources</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={row.id}>
              <Table.Td>{formatDate(row.transaction_date)}</Table.Td>
              <Table.Td>
                <TickerLink ticker={row.ticker} />
              </Table.Td>
              <Table.Td>{row.direction === "buy" ? "Buy" : "Sale"}</Table.Td>
              <Table.Td>
                {formatNumber(row.from_close)} → {formatNumber(row.to_close)}
                <Text size="xs" c="dimmed">
                  {formatDate(row.from_date)} → {formatDate(row.to_date)}
                </Text>
              </Table.Td>
              <Table.Td>
                {formatNumber(row.spy_from)} → {formatNumber(row.spy_to)}
              </Table.Td>
              <Table.Td>{pct(row.stock_pct)}</Table.Td>
              <Table.Td>{pct(row.spy_pct)}</Table.Td>
              <Table.Td fw={600} c={returnColor(row.edge_pct)}>
                {pct(row.edge_pct)}
              </Table.Td>
              <Table.Td>{pct(row.day_avg_pct)}</Table.Td>
              <Table.Td>
                <Group gap={8} wrap="nowrap">
                  <Anchor href={yahooHistoryUrl(row.ticker, row.from_date, row.to_date)} target="_blank" rel="noreferrer" size="xs">
                    Prices
                  </Anchor>
                  {row.disclosure_url ? (
                    <Anchor href={row.disclosure_url} target="_blank" rel="noreferrer" size="xs">
                      Filing
                    </Anchor>
                  ) : null}
                </Group>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </CardTable>
  );
}

type Props = { member: string; initialHorizon: FollowedHorizon; onClose: () => void };

/** Every trade and price behind one person's result, so it can be checked by hand. */
export function FollowedWorking({ member, initialHorizon, onClose }: Props) {
  const [horizon, setHorizon] = useState<FollowedHorizon>(initialHorizon);
  const [showAll, setShowAll] = useState(false);
  const { data, isError } = usePatternsFollowedTrades(member, horizon);
  const lock = useDemoLock("csv_export");
  const example = data?.rows[0];

  return (
    <Modal opened onClose={onClose} title={`How ${member}'s result is worked out`} size="min(1200px, 95vw)"
      closeButtonProps={{ "aria-label": "Close" }}>
      <Stack gap="md" data-testid="followed-working">
        <Group justify="space-between">
          <SegmentedControl
            value={horizon}
            onChange={(value) => {
              setHorizon(value as FollowedHorizon);
              setShowAll(false);
            }}
            data={HORIZONS}
          />
          <Button
            variant="default"
            disabled={!data?.rows.length}
            onClick={() => {
              if (lock.locked) lock.open();
              else if (data) downloadFollowedCsv(member, data.horizon_days, data.rows);
            }}
          >
            Download as CSV
          </Button>
        </Group>
        {isError ? (
          <Text c="red">Could not load these trades.</Text>
        ) : !data ? (
          <Text c="dimmed">Loading the trades…</Text>
        ) : !example ? (
          <Text c="dimmed">No trade is old enough to have a price this long after it.</Text>
        ) : (
          <>
            <Group gap="xl">
              <Figure label="Result vs S&P 500" result={data.result} />
              <Figure label="Purchases only" result={data.purchases} />
              <Figure label="Sales only" result={data.sales} />
            </Group>
            <Steps data={data} example={example} />
            <Text size="xs" c="dimmed">
              Prices are closing prices adjusted for splits and dividends: on Yahoo compare them with the &quot;Adj
              Close&quot; column. Small differences are normal, because Yahoo changes past adjusted prices after each
              dividend. The clock starts on the day of the trade, before the public could know about it.
              {data.not_counted
                ? ` ${formatCount(data.not_counted)} more trades are not counted: too recent, or without usable prices.`
                : ""}
            </Text>
            <TradesTable rows={showAll ? data.rows : data.rows.slice(0, FIRST_ROWS)} />
            {data.rows.length > FIRST_ROWS && !showAll ? (
              <Button variant="light" onClick={() => setShowAll(true)}>
                Show all {formatCount(data.rows.length)} trades
              </Button>
            ) : null}
          </>
        )}
      </Stack>
    </Modal>
  );
}
