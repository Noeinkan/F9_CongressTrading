import { Anchor, Group, Table, Text } from "@mantine/core";

import type { CongressChamber, CongressFilingActivity } from "@/api/types";
import { formatCount, formatDate } from "@/utils/format";
import { CardTable } from "./CardTable";
import { ChartCard } from "./ChartCard";
import { MemberLink } from "./MemberLink";

function dateSpan(from: string | null, to: string | null) {
  return from && to && from !== to
    ? `${formatDate(from)} – ${formatDate(to)}`
    : formatDate(from ?? to);
}

export function CongressFilings({
  activity,
  chamber,
}: {
  activity: CongressFilingActivity;
  chamber: CongressChamber;
}) {
  const { coverage, reports, timeliness } = activity;

  return (
    <>
      <ChartCard
        collapsible
        id="home-filings-detail"
        title="Filings"
        caption="Up to 50 recent reports with trades in the selected period, newest filing first."
        testId="home-filings"
      >
        <dl className="home-coverage">
          <div>
            <dt>{chamber === "senate" ? "Senators with trades" : "Members with trades"}</dt>
            <dd>{formatCount(coverage.members)}</dd>
          </div>
          <div>
            <dt>Filings</dt>
            <dd>{formatCount(coverage.filings)}</dd>
          </div>
          <div>
            <dt>Filed between</dt>
            <dd>{dateSpan(coverage.first_filing, coverage.latest_filing)}</dd>
          </div>
        </dl>
        {chamber !== "house" ? (
          <Text size="sm" c="dimmed" my="sm">
            Senate figures cover reports available in the tracker. The Senate disclosure site requires visitors to accept its terms before opening a report.
          </Text>
        ) : null}
        {reports.length === 0 ? <Text size="sm" mt="sm">No reports in this period.</Text> : (
          <CardTable phoneSpans={[4, 8, 3, 3, 6, 8, 4]}>
          <div className="home-trade-scroll home-filings-scroll" tabIndex={0} role="region" aria-label="Recent filings">
            <Table stickyHeader striped highlightOnHover miw={740}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Filed</Table.Th>
                  <Table.Th>Member</Table.Th>
                  <Table.Th>Trades</Table.Th>
                  <Table.Th>Tickers</Table.Th>
                  <Table.Th>Disclosed range</Table.Th>
                  <Table.Th>Traded</Table.Th>
                  {chamber !== "senate" ? <Table.Th>Original filing</Table.Th> : null}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {reports.map((report) => (
                  <Table.Tr key={`${report.chamber}-${report.member}-${report.doc_id}`} data-testid="home-filing-row">
                    <Table.Td>{formatDate(report.filing_date)}</Table.Td>
                    <Table.Td>
                      <Group gap={6}>
                        <MemberLink name={report.member} />
                        <Text span size="xs" c="dimmed">
                          {[
                            chamber === "both" ? report.chamber : "",
                            [report.party !== "Unknown" ? report.party.charAt(0) : "", report.state]
                              .filter(Boolean).join("-"),
                          ].filter(Boolean).join(" · ")}
                        </Text>
                      </Group>
                    </Table.Td>
                    <Table.Td>{formatCount(report.trades)}</Table.Td>
                    <Table.Td>{formatCount(report.tickers)}</Table.Td>
                    <Table.Td>{report.disclosed_range}</Table.Td>
                    <Table.Td>{dateSpan(report.traded_from, report.traded_to)}</Table.Td>
                    {chamber !== "senate" ? (
                      <Table.Td>
                        {report.disclosure_url ? (
                          <Anchor href={report.disclosure_url} target="_blank" rel="noopener noreferrer">
                            Open report
                          </Anchor>
                        ) : "—"}
                      </Table.Td>
                    ) : null}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </div>
          </CardTable>
        )}
      </ChartCard>

      <ChartCard
        collapsible
        title="Late filers"
        caption={`Members ranked by trades reported more than ${timeliness.deadline_days} days after the trade date.`}
        testId="home-late-filers"
      >
        {timeliness.late_filers.length === 0 ? (
          <Text size="sm" c="dimmed">
            {timeliness.dated_trades
              ? "Every dated trade in the period was filed within the deadline."
              : "No trades with dates available to measure filing delays."}
          </Text>
        ) : (
          <CardTable minWidth={440} phoneSpans={[5, 3, 4]}>
            <Table striped>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Member</Table.Th>
                  <Table.Th>Late trades</Table.Th>
                  <Table.Th data-phone-label="Longest delay">Longest delay past deadline</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {timeliness.late_filers.map((filer) => (
                  <Table.Tr key={filer.member} data-testid="home-late-row">
                    <Table.Td><MemberLink name={filer.member} /></Table.Td>
                    <Table.Td>{formatCount(filer.late_trades)} of {formatCount(filer.trades)}</Table.Td>
                    <Table.Td>{formatCount(filer.worst_days_late)} days late</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </CardTable>
        )}
      </ChartCard>
    </>
  );
}
