import {
  Alert,
  Badge,
  Button,
  Group,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  type MantineColor,
} from "@mantine/core";
import { useMemo, useState } from "react";

import { usePatternsBehaviour, usePatternsBehaviourBacktest } from "@/api/patterns";
import type { BehaviourClusterRow, PeriodParams } from "@/api/types";
import { COPY } from "@/copy";
import { formatCount, formatDate, formatSignedPercent } from "@/utils/format";

import { CardTable } from "./CardTable";
import { ChartCard } from "./ChartCard";
import { DirectionBadge } from "./DirectionBadge";
import { KpiTile } from "./KpiTile";
import { MemberLink } from "./MemberLink";
import { MemberNamesLinks } from "./MemberNamesLinks";
import { TickerLink } from "./TickerLink";

/** Sensitivity presets map to the API's threshold overrides. */
export const SENSITIVITY = {
  strict: { label: "Strict — only the clearest cases", size_multiple: 6, cluster_surprise: 8 },
  standard: { label: "Standard", size_multiple: undefined, cluster_surprise: undefined },
  broad: { label: "Broad — more to review", size_multiple: 3, cluster_surprise: 3 },
} as const;
type SensitivityKey = keyof typeof SENSITIVITY;

const LEVEL_COLOR: Record<string, MantineColor> = {
  "Very unusual": "red",
  Unusual: "orange",
  "Worth a look": "yellow",
};

const EVIDENCE_COLOR: Record<BehaviourClusterRow["evidence"], MantineColor> = {
  "Unusual timing": "orange",
  "Common overlap": "gray",
  "Not enough history": "gray",
};

const HORIZONS = ["30", "90", "180"];

type Props = {
  periodParams: PeriodParams;
  windowDays: number;
};

export function BehaviourPatterns({ periodParams, windowDays }: Props) {
  const [sensitivity, setSensitivity] = useState<SensitivityKey>("standard");
  const [asOf, setAsOf] = useState("");
  const preset = SENSITIVITY[sensitivity];

  const params = useMemo(
    () => ({
      ...periodParams,
      window_days: windowDays,
      as_of: asOf || undefined,
      size_multiple: preset.size_multiple,
      cluster_surprise: preset.cluster_surprise,
    }),
    [periodParams, windowDays, asOf, preset],
  );
  const { data, isLoading, isError } = usePatternsBehaviour(params);

  return (
    <>
      <ChartCard collapsible title={COPY.patterns.behaviour} testId="patterns-behaviour">
        <Text size="sm" c="dimmed" mb="sm">
          {COPY.patterns.behaviourCaption}
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md" mb="md">
          <Select
            label={COPY.patterns.sensitivity}
            data={Object.entries(SENSITIVITY).map(([value, p]) => ({ value, label: p.label }))}
            value={sensitivity}
            onChange={(v) => setSensitivity((v as SensitivityKey) ?? "standard")}
            allowDeselect={false}
            data-testid="patterns-behaviour-sensitivity"
          />
          <TextInput
            type="date"
            label={COPY.patterns.asOf}
            description="Leave empty for the latest disclosures."
            value={asOf}
            onChange={(e) => setAsOf(e.currentTarget.value)}
            data-testid="patterns-behaviour-asof"
          />
        </SimpleGrid>

        {isError ? (
          <Text c="red">Could not load the comparison with past behaviour.</Text>
        ) : isLoading || !data ? (
          <Text c="dimmed">Comparing trades with each politician's history…</Text>
        ) : (
          <Stack gap="md">
            <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
              <KpiTile
                compact
                kpi={{
                  key: "checked",
                  label: "Trades made public",
                  value: formatCount(data.summary.trades_checked),
                  detail: `${formatCount(data.summary.trades_with_history)} with a year of history · to ${formatDate(data.as_of)}`,
                }}
              />
              <KpiTile
                compact
                kpi={{ key: "unusual", label: "Unusual for the person", value: formatCount(data.summary.unusual_trades) }}
              />
              <KpiTile
                compact
                kpi={{ key: "spells", label: "Busy spells", value: formatCount(data.summary.busy_spells) }}
              />
              <KpiTile
                compact
                kpi={{
                  key: "clusters",
                  label: "Unusual shared timing",
                  value: formatCount(data.summary.clusters_unusual),
                  detail: `${formatCount(data.summary.clusters_common)} normal for the stock`,
                }}
              />
            </SimpleGrid>

            {data.unusual_trades.length === 0 ? (
              <Text c="dimmed" data-testid="patterns-behaviour-empty">
                {COPY.patterns.behaviourEmpty}
              </Text>
            ) : (
              <CardTable minWidth={980} phoneSpans={[8, 4, 8, 4, 12, 12]}>
                <Table striped verticalSpacing="xs" data-testid="patterns-behaviour-table">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Politician</Table.Th>
                      <Table.Th>Ticker</Table.Th>
                      <Table.Th>Trade</Table.Th>
                      <Table.Th>Made public</Table.Th>
                      <Table.Th style={{ minWidth: 150 }}>How unusual</Table.Th>
                      <Table.Th style={{ minWidth: 360 }}>Why it stands out</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {data.unusual_trades.map((row, i) => (
                      <Table.Tr key={`${row.member}-${row.ticker}-${row.known_date}-${i}`}>
                        <Table.Td>
                          <MemberLink name={row.member} />
                        </Table.Td>
                        <Table.Td>{row.ticker ? <TickerLink ticker={row.ticker} /> : (row.issuer_name ?? "—")}</Table.Td>
                        <Table.Td>
                          <Stack gap={2}>
                            <DirectionBadge
                              label={row.transaction_type_label || (row.direction === "buy" ? "Purchase" : "Sale")}
                              amountRangeRaw={row.amount_range_raw}
                              size="xs"
                            />
                            <Text size="xs" c="dimmed">
                              {row.amount_range_raw} · traded {formatDate(row.transaction_date)}
                            </Text>
                          </Stack>
                        </Table.Td>
                        <Table.Td>{formatDate(row.known_date)}</Table.Td>
                        <Table.Td>
                          <Badge color={LEVEL_COLOR[row.level] ?? "gray"} variant="light" style={{ overflow: "visible" }} styles={{ label: { overflow: "visible", textOverflow: "clip" } }}>
                            {row.level} · {row.score}
                          </Badge>
                        </Table.Td>
                        <Table.Td>
                          <Text size="sm">{row.explanation}</Text>
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </CardTable>
            )}

            <Text size="sm" fw={500}>
              {COPY.patterns.behaviourSpellsTitle}
            </Text>
            {data.busy_spells.length === 0 ? (
              <Text size="sm" c="dimmed">
                {COPY.patterns.behaviourSpellsEmpty}
              </Text>
            ) : (
              <CardTable minWidth={760} phoneSpans={[12, 4, 4, 4, 12]}>
                <Table striped data-testid="patterns-behaviour-spells">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Politician</Table.Th>
                      <Table.Th>Made public</Table.Th>
                      <Table.Th>Pace</Table.Th>
                      <Table.Th>Tickers</Table.Th>
                      <Table.Th style={{ minWidth: 320 }}>What happened</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {data.busy_spells.map((row) => (
                      <Table.Tr key={`${row.member}-${row.known_date}`}>
                        <Table.Td>
                          <MemberLink name={row.member} />
                        </Table.Td>
                        <Table.Td>{formatDate(row.known_date)}</Table.Td>
                        <Table.Td>{row.pace_multiple}× usual</Table.Td>
                        <Table.Td>{row.tickers}</Table.Td>
                        <Table.Td>
                          <Text size="sm">{row.explanation}</Text>
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </CardTable>
            )}

            <Text size="xs" c="dimmed">
              {data.notes.method} {data.notes.holdings}
            </Text>
          </Stack>
        )}
      </ChartCard>

      <ChartCard collapsible title={COPY.patterns.sharedTiming} testId="patterns-shared-timing">
        <Text size="sm" c="dimmed" mb="sm">
          {COPY.patterns.sharedTimingCaption}
        </Text>
        {data ? (
          <Stack gap="md">
            <Alert color="gray" variant="light" title="Timing is not proof of coordination" data-testid="patterns-shared-timing-note">
              {data.notes.coordination}
            </Alert>
            {data.shared_timing.length === 0 ? (
              <Text c="dimmed">{COPY.patterns.sharedTimingEmpty}</Text>
            ) : (
              <CardTable minWidth={980} phoneSpans={[4, 8, 12, 8, 4, 12]}>
                <Table striped verticalSpacing="xs" data-testid="patterns-shared-timing-table">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Ticker</Table.Th>
                      <Table.Th style={{ minWidth: 160 }}>What the numbers say</Table.Th>
                      <Table.Th>Politicians</Table.Th>
                      <Table.Th>Traded</Table.Th>
                      <Table.Th>Public by</Table.Th>
                      <Table.Th style={{ minWidth: 360 }}>Explanation</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {data.shared_timing.map((row) => (
                      <Table.Tr key={`${row.ticker}-${row.direction}-${row.date_from}`}>
                        <Table.Td>
                          <TickerLink ticker={row.ticker} />
                        </Table.Td>
                        <Table.Td>
                          <Stack gap={2}>
                            <Badge color={EVIDENCE_COLOR[row.evidence] ?? "gray"} variant="light" style={{ overflow: "visible" }} styles={{ label: { overflow: "visible", textOverflow: "clip" } }}>
                              {row.evidence}
                            </Badge>
                            <Text size="xs" c="dimmed">
                              {row.members} {row.direction === "buy" ? "bought" : "sold"} · usual ≈{" "}
                              {row.expected_members.toFixed(1)}
                            </Text>
                          </Stack>
                        </Table.Td>
                        <Table.Td>
                          <MemberNamesLinks names={row.member_names} />
                        </Table.Td>
                        <Table.Td>
                          {formatDate(row.date_from)} – {formatDate(row.date_to)}
                        </Table.Td>
                        <Table.Td>{formatDate(row.detected_on)}</Table.Td>
                        <Table.Td>
                          <Text size="sm">{row.explanation}</Text>
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </CardTable>
            )}
          </Stack>
        ) : (
          <Text c="dimmed">{isLoading ? "Loading…" : "—"}</Text>
        )}
      </ChartCard>

      <BehaviourBacktest periodParams={periodParams} sensitivity={sensitivity} />
    </>
  );
}

function BehaviourBacktest({
  periodParams,
  sensitivity,
}: {
  periodParams: PeriodParams;
  sensitivity: SensitivityKey;
}) {
  const [horizon, setHorizon] = useState("30");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [requested, setRequested] = useState(false);
  const preset = SENSITIVITY[sensitivity];
  const params = useMemo(
    () => ({
      ...periodParams,
      horizon_days: Number(horizon),
      start: start || undefined,
      end: end || undefined,
      size_multiple: preset.size_multiple,
      cluster_surprise: preset.cluster_surprise,
    }),
    [periodParams, horizon, start, end, preset],
  );
  const { data, isFetching, isError } = usePatternsBehaviourBacktest(params, requested);

  return (
    <ChartCard collapsible defaultCollapsed title={COPY.patterns.backtest} testId="patterns-behaviour-backtest">
      <Text size="sm" c="dimmed" mb="sm">
        {COPY.patterns.backtestCaption}
      </Text>
      <Group align="flex-end" gap="sm" mb="md">
        <Select
          label="Days after disclosure"
          data={HORIZONS}
          value={horizon}
          onChange={(v) => setHorizon(v ?? "30")}
          allowDeselect={false}
          w={170}
        />
        <TextInput type="date" label="From (disclosed)" value={start} onChange={(e) => setStart(e.currentTarget.value)} />
        <TextInput type="date" label="To (disclosed)" value={end} onChange={(e) => setEnd(e.currentTarget.value)} />
        <Button onClick={() => setRequested(true)} loading={isFetching} data-testid="patterns-backtest-run">
          Run backtest
        </Button>
      </Group>
      {isError ? <Text c="red">The backtest failed.</Text> : null}
      {data ? (
        <Stack gap="xs">
          <CardTable minWidth={760} phoneSpans={[12, 4, 8, 4, 4, 4]}>
            <Table striped data-testid="patterns-backtest-table">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Group</Table.Th>
                  <Table.Th>Trades</Table.Th>
                  <Table.Th>With prices</Table.Th>
                  <Table.Th>Average move</Table.Th>
                  <Table.Th>Typical move</Table.Th>
                  <Table.Th>Went their way</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.groups.map((g) => (
                  <Table.Tr key={g.group}>
                    <Table.Td>
                      <Text size="sm" fw={500}>
                        {g.group}
                      </Text>
                      <Text size="xs" c="dimmed">
                        {g.description}
                      </Text>
                    </Table.Td>
                    <Table.Td>{formatCount(g.trades)}</Table.Td>
                    <Table.Td>
                      {formatCount(g.with_prices)}
                      {g.excluded_price_glitches ? (
                        <Text span size="xs" c="dimmed">
                          {" "}
                          ({g.excluded_price_glitches} bad prices left out)
                        </Text>
                      ) : null}
                    </Table.Td>
                    <Table.Td>{formatSignedPercent(g.avg_move_pct)}</Table.Td>
                    <Table.Td>{formatSignedPercent(g.median_move_pct)}</Table.Td>
                    <Table.Td>{g.went_their_way_pct == null ? "—" : `${g.went_their_way_pct.toFixed(1)}%`}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </CardTable>
          <Text size="xs" c="dimmed">
            {formatDate(data.start)} – {formatDate(data.end)}, {data.horizon_days} days after each disclosure. A move
            &ldquo;went their way&rdquo; when the price rose after a purchase or fell after a sale. {data.note}
          </Text>
        </Stack>
      ) : null}
    </ChartCard>
  );
}
