import {
  ActionIcon,
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
  Tooltip,
} from "@mantine/core";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { usePatternsTiming } from "@/api/patterns";
import {
  useTickerCumulativeExposure,
  useTickerMemberTimeline,
  useTickerPriceOverlay,
  useTickerProfile,
  useTickersList,
} from "@/api/tickers";
import { AmountRangeFilter, type AmountRangeFilterValue } from "@/components/AmountRangeFilter";
import { CardTable } from "@/components/CardTable";
import { ChartCard } from "@/components/ChartCard";
import { CumulativeExposurePerMember } from "@/components/CumulativeExposurePerMember";
import { DirectionBadge } from "@/components/DirectionBadge";
import { useFilters } from "@/components/FilterContext";
import { KpiTile } from "@/components/KpiTile";
import { MemberLink } from "@/components/MemberLink";
import { PageState } from "@/components/PageState";
import { PriceMembersPanel } from "@/components/PriceMembersPanel";
import { SectionIntro } from "@/components/SectionIntro";
import { TickerTimeline } from "@/components/TickerTimeline";
import { TimingScore } from "@/components/TimingScore";
import { COPY } from "@/copy";
import { useIsPhone } from "@/hooks/useMediaQuery";
import {
  formatDate,
  formatSignedPercent,
  msnMoneyQuoteUrl,
  returnColor,
  yahooFinanceQuoteUrl,
} from "@/utils/format";
import { siblingLabel, siblingUrl } from "@/config/siblingApps";
import { useSiblingApps } from "@/components/SiblingApps";
import { ownerLabel } from "@/utils/owner";
import { classifyAmountRange, rangeOpacity } from "@/utils/transactions";

function quartersParam(quarters: string[]): string | undefined {
  if (quarters.length === 4) return undefined;
  return quarters.join(",");
}

function ChevronLeftIcon() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <polyline points="15 18 9 12 15 6" />
    </svg>
  );
}

function ChevronRightIcon() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <polyline points="9 18 15 12 9 6" />
    </svg>
  );
}

export function Tickers() {
  const { lookback, quarters } = useFilters();
  const siblingApps = useSiblingApps();
  const [searchParams, setSearchParams] = useSearchParams();
  const [manualTicker, setManualTicker] = useState(searchParams.get("ticker_override") ?? "");
  const phone = useIsPhone();
  const [tickerSearch, setTickerSearch] = useState("");
  const [amountRange, setAmountRange] = useState<AmountRangeFilterValue>(null);

  const periodParams = useMemo(
    () => ({ lookback, quarters: quartersParam(quarters) }),
    [lookback, quarters],
  );

  const urlTicker = (searchParams.get("ticker") ?? "").trim().toUpperCase();
  // Dropdown only needs identity + counts — skip the Polygon return pass.
  const listQuery = useTickersList({
    ...periodParams,
    page: 1,
    page_size: 200,
    include_returns: false,
  });
  const selectedTicker = urlTicker || listQuery.data?.rows[0]?.ticker || "";
  const tickerForView = manualTicker.trim().toUpperCase() || selectedTicker;
  // Reset the amount-range filter whenever the active ticker changes; a
  // bucket that has rows for one ticker may be empty for another, and
  // there's no signal more obvious than a switcher going silent.
  useEffect(() => {
    setAmountRange(null);
  }, [tickerForView]);

  const profile = useTickerProfile(tickerForView || null, periodParams);
  const priceOverlay = useTickerPriceOverlay(tickerForView || null, periodParams);
  const hasPrices = Boolean(priceOverlay.data?.ready && priceOverlay.data.bars.length > 0);
  // Without prices the member lines are still worth showing on their own.
  const memberTimeline = useTickerMemberTimeline(
    priceOverlay.isLoading || hasPrices ? null : tickerForView || null,
    periodParams,
  );
  const timing = usePatternsTiming(
    { ...periodParams, ticker: tickerForView },
    tickerForView.length > 0,
  );
  const cumulative = useTickerCumulativeExposure(tickerForView || null, periodParams);

  // Deep-link (`?ticker=`) should paint immediately; only block on the list
  // when we still need it to pick a default symbol.
  const deepLinked = urlTicker.length > 0 || manualTicker.trim().length > 0;
  const pageLoading = deepLinked ? false : listQuery.isLoading;
  const pageError = deepLinked ? false : listQuery.isError;
  const pageReady = deepLinked ? true : (listQuery.data?.ready ?? false);

  const tickerOptions = useMemo(() => {
    const rows = listQuery.data?.rows ?? [];
    const options = rows.map((r) => {
      const name = r.issuer_name?.trim();
      return {
        value: r.ticker,
        label: name ? `${r.ticker} — ${name}` : r.ticker,
      };
    });
    if (urlTicker && !options.some((o) => o.value === urlTicker)) {
      return [{ value: urlTicker, label: urlTicker }, ...options];
    }
    return options;
  }, [listQuery.data?.rows, urlTicker]);

  // On a phone one field does both jobs: pick from the list, or type any symbol.
  const phoneOptions = useMemo(() => {
    const typed = tickerSearch.trim().toUpperCase();
    const extra = [tickerForView, /^[A-Z][A-Z0-9.-]{0,9}$/.test(typed) ? typed : ""].filter(
      (symbol, i, all) =>
        symbol && all.indexOf(symbol) === i && !tickerOptions.some((o) => o.value === symbol),
    );
    return [
      ...tickerOptions,
      ...extra.map((symbol) => ({
        value: symbol,
        label: symbol === tickerForView ? symbol : `Open ${symbol}`,
      })),
    ];
  }, [tickerOptions, tickerSearch, tickerForView]);

  const setSelectedTicker = (value: string | null) => {
    if (!value) return;
    const next = new URLSearchParams(searchParams);
    next.set("ticker", value);
    if (phone) {
      // No separate symbol box there to clear by hand.
      next.delete("ticker_override");
      setManualTicker("");
    }
    setSearchParams(next);
  };

  const tickerValues = useMemo(() => tickerOptions.map((o) => o.value), [tickerOptions]);
  const shownTicker = phone ? tickerForView : selectedTicker;
  const selectedIndex = shownTicker ? tickerValues.indexOf(shownTicker) : -1;

  const goPrevTicker = () => {
    if (tickerValues.length === 0) return;
    const next =
      selectedIndex <= 0
        ? tickerValues[tickerValues.length - 1]
        : tickerValues[selectedIndex - 1];
    if (next) setSelectedTicker(next);
  };

  const goNextTicker = () => {
    if (tickerValues.length === 0) return;
    const next =
      selectedIndex < 0 || selectedIndex >= tickerValues.length - 1
        ? tickerValues[0]
        : tickerValues[selectedIndex + 1];
    if (next) setSelectedTicker(next);
  };

  const timingByMember = useMemo(
    () => new Map((timing.data?.rows ?? []).map((r) => [r.member, r])),
    [timing.data?.rows],
  );

  const kpis = profile.data?.kpis;
  const issuer = profile.data?.issuer;

  const allTransactions = useMemo(
    () => profile.data?.transactions ?? [],
    [profile.data?.transactions],
  );
  const filteredTransactions = useMemo(() => {
    if (!amountRange) return allTransactions;
    return allTransactions.filter(
      (row) => classifyAmountRange(row) === amountRange,
    );
  }, [allTransactions, amountRange]);

  return (
    <PageState isLoading={pageLoading} isError={pageError} ready={pageReady}>
      <Stack gap="md" data-testid="tickers-page">
        {/* wrap: on a phone the sibling-app buttons drop under the intro instead of
            pushing the page wider than the screen. */}
        <Group justify="space-between" align="flex-start" wrap="wrap" gap="md">
          <SectionIntro
            kicker={COPY.tickers.kicker}
            title={COPY.tickers.title}
            copy={COPY.tickers.copy}
          />
          {/* On a phone the same links are in the bottom bar, under More. */}
          <Group gap="xs" wrap="wrap" visibleFrom="xs">
            {(
              [
                ["sfa", "Open in SearchForAlpha", "tickers-open-searchforalpha", "orange"],
                ["13f", "13F holders", "tickers-open-13f", "gray"],
              ] as const
            )
              .filter(([key]) => siblingApps.includes(key))
              .map(([key, label, testId, color]) => (
              <Tooltip
                key={key}
                label={
                  tickerForView
                    ? `Open ${tickerForView} in ${siblingLabel(key)}`
                    : "Pick a ticker first"
                }
                withArrow
              >
                <Button
                  component="a"
                  href={siblingUrl(key, tickerForView) ?? undefined}
                  variant="light"
                  color={color}
                  data-disabled={!tickerForView}
                  aria-disabled={!tickerForView}
                  onClick={(event) => {
                    if (!tickerForView) event.preventDefault();
                  }}
                  data-testid={testId}
                >
                  {label}
                </Button>
              </Tooltip>
            ))}
          </Group>
        </Group>

        <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="md" style={{ alignItems: "end" }}>
          <Stack gap={6}>
            <Group justify="space-between" align="baseline" gap="xs" visibleFrom="xs">
              <Text size="sm" fw={500}>
                Ticker
              </Text>
              {tickerValues.length > 0 ? (
                <Text size="xs" c="dimmed" data-testid="tickers-nav-position">
                  {selectedIndex >= 0 ? selectedIndex + 1 : "—"} / {tickerValues.length}
                </Text>
              ) : null}
            </Group>
            <Group gap="xs" wrap="nowrap" align="center">
              <ActionIcon
                variant="default"
                size="lg"
                aria-label="Previous ticker"
                onClick={goPrevTicker}
                disabled={tickerValues.length === 0 || (listQuery.isLoading && !urlTicker)}
                data-testid="tickers-prev"
              >
                <ChevronLeftIcon />
              </ActionIcon>
              <Select
                aria-label="Ticker"
                data={phone ? phoneOptions : tickerOptions}
                value={(phone ? tickerForView : selectedTicker) || null}
                onChange={setSelectedTicker}
                searchable
                {...(phone
                  ? {
                      searchValue: tickerSearch,
                      onSearchChange: setTickerSearch,
                      allowDeselect: false,
                      // Start from an empty field; leaving it puts the ticker back.
                      onFocus: () => setTickerSearch(""),
                      placeholder: tickerForView || "Ticker",
                      // Also puts the phone's keyboard away.
                      onOptionSubmit: () => (document.activeElement as HTMLElement | null)?.blur(),
                      nothingFoundMessage: "No match",
                    }
                  : {})}
                disabled={listQuery.isLoading && !urlTicker}
                data-testid="tickers-select"
                style={{ flex: 1 }}
              />
              <ActionIcon
                variant="default"
                size="lg"
                aria-label="Next ticker"
                onClick={goNextTicker}
                disabled={tickerValues.length === 0 || (listQuery.isLoading && !urlTicker)}
                data-testid="tickers-next"
              >
                <ChevronRightIcon />
              </ActionIcon>
            </Group>
          </Stack>
          <TextInput
            visibleFrom="xs"
            label="Or type a symbol"
            placeholder="e.g. NVDA"
            value={manualTicker}
            onChange={(e) => setManualTicker(e.currentTarget.value.toUpperCase())}
            data-testid="tickers-override"
          />
        </SimpleGrid>

        {!tickerForView ? (
          <Text c="dimmed">Select a ticker to view its profile.</Text>
        ) : profile.isLoading ? (
          <Stack align="center" py="xl" data-testid="tickers-profile-loading">
            <Loader size="md" />
            <Text size="sm" c="dimmed">
              Loading {tickerForView}…
            </Text>
          </Stack>
        ) : (
          <Stack gap="md">
            {issuer?.issuer_name ? (
              <Card withBorder radius="md" p={{ base: "sm", xs: "lg" }} data-testid="tickers-company-header">
                <Stack gap="xs">
                  <Group gap="xs">
                    <Title order={4}>{issuer.issuer_name}</Title>
                    <Badge variant="light">{tickerForView}</Badge>
                    {issuer.sector ? (
                      <Badge variant="light" color="teal">
                        {issuer.sector}
                      </Badge>
                    ) : null}
                    {issuer.industry ? (
                      <Badge variant="light" color="gray">
                        {issuer.industry}
                      </Badge>
                    ) : null}
                  </Group>
                </Stack>
              </Card>
            ) : (
              <Group gap="md">
                <Anchor href={yahooFinanceQuoteUrl(tickerForView)} target="_blank" rel="noreferrer">
                  Yahoo Finance
                </Anchor>
                <Anchor href={msnMoneyQuoteUrl(tickerForView)} target="_blank" rel="noreferrer">
                  MSN Money
                </Anchor>
              </Group>
            )}

            {kpis ? (
              <SimpleGrid cols={{ base: 2, lg: 4 }} spacing="md" className="phone-kpis">
                <KpiTile kpi={{ key: "trades", label: "Trades", value: kpis.trades }} />
                <KpiTile kpi={{ key: "members", label: "Members", value: kpis.members }} />
                <KpiTile
                  kpi={{
                    key: "buy_sell",
                    label: "Buy / sell",
                    value: `${kpis.buy} / ${kpis.sell}`,
                  }}
                />
                <KpiTile
                  kpi={{
                    key: "range",
                    label: "Disclosed range",
                    value: profile.data?.disclosed_range ?? kpis.disclosed_range,
                  }}
                />
                <KpiTile
                  kpi={{
                    key: "weighted_return",
                    label: "Return (since trade)",
                    value: formatSignedPercent(kpis.return_pct),
                    detail:
                      kpis.return_pct == null
                        ? "Polygon cache empty"
                        : `Weighted over ${kpis.return_trade_count ?? 0} trade${
                            (kpis.return_trade_count ?? 0) === 1 ? "" : "s"
                          }`,
                  }}
                />
              </SimpleGrid>
            ) : null}

            <ChartCard collapsible title={COPY.tickers.whoTraded} testId="tickers-members-table">
              <CardTable minWidth={900} phoneSpans={[8, 4, 2, 2, 2, 2, 4, 4, 4, 4]}>
                <Table striped data-testid="tickers-who-traded">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Member</Table.Th>
                      <Table.Th>Timing</Table.Th>
                      <Table.Th>Buys</Table.Th>
                      <Table.Th>Sells</Table.Th>
                      <Table.Th>Calls</Table.Th>
                      <Table.Th>Puts</Table.Th>
                      <Table.Th>Trades</Table.Th>
                      <Table.Th>Range</Table.Th>
                      <Table.Th>First</Table.Th>
                      <Table.Th>Last</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {(profile.data?.members ?? []).map((row) => {
                      // Per-row trade-size bucket: same opacity ramp as the
                      // "By ticker" table, so the cell's color saturation
                      // captures the importance of the trade.
                      const rowOpacity = rangeOpacity(row.disclosed_range);
                      return (
                        <Table.Tr key={row.member}>
                          <Table.Td>
                            <MemberLink name={row.member} />
                          </Table.Td>
                          <Table.Td data-testid="tickers-who-traded-timing">
                            <TimingScore row={timingByMember.get(row.member)} />
                          </Table.Td>
                          <Table.Td
                            c="teal"
                            style={{
                              opacity: row.buy ? rowOpacity : 0.35,
                              fontWeight: 600,
                            }}
                            data-testid="tickers-who-traded-buys"
                          >
                            {row.buy}
                          </Table.Td>
                          <Table.Td
                            c="red"
                            style={{
                              opacity: row.sell ? rowOpacity : 0.35,
                              fontWeight: 600,
                            }}
                            data-testid="tickers-who-traded-sells"
                          >
                            {row.sell}
                          </Table.Td>
                          <Table.Td>{row.call}</Table.Td>
                          <Table.Td>{row.put}</Table.Td>
                          <Table.Td>{row.trades}</Table.Td>
                          <Table.Td>{row.disclosed_range}</Table.Td>
                          <Table.Td>{formatDate(row.first_trade)}</Table.Td>
                          <Table.Td>{formatDate(row.last_trade)}</Table.Td>
                        </Table.Tr>
                      );
                    })}
                  </Table.Tbody>
                </Table>
              </CardTable>
            </ChartCard>

            <ChartCard
              collapsible
              title="Trade history"
              caption="Most recent disclosures on this ticker. The Return column shows what each trade earned from its date to today, using the local Polygon daily-bar cache: on a sale, a fall since then counts as a loss avoided (positive)."
              testId="tickers-trade-history"
            >
              <AmountRangeFilter
                rows={allTransactions}
                value={amountRange}
                onChange={setAmountRange}
                testId="tickers-amount-range-filter"
              />
              {filteredTransactions.length > 0 ? (
                <CardTable minWidth={1180} phoneSpans={[4, 8, 6, 6, 12, 6, 6, 6, 6]}>
                  <Table striped data-testid="tickers-trade-history-table">
                    <Table.Thead>
                      <Table.Tr>
                        <Table.Th>Date</Table.Th>
                        <Table.Th>Member</Table.Th>
                        <Table.Th>Owner</Table.Th>
                        <Table.Th>Type</Table.Th>
                        <Table.Th>Amount</Table.Th>
                        <Table.Th data-phone-label="Then">Price (trade)</Table.Th>
                        <Table.Th data-phone-label="Now">Price (now)</Table.Th>
                        <Table.Th>Return</Table.Th>
                        <Table.Th>Est. P&amp;L</Table.Th>
                      </Table.Tr>
                    </Table.Thead>
                    <Table.Tbody>
                      {filteredTransactions.map((row, i) => (
                        <Table.Tr
                          key={`${row.member}-${row.transaction_date}-${i}`}
                          data-testid="tickers-trade-history-row"
                        >
                          <Table.Td>{formatDate(row.transaction_date)}</Table.Td>
                          <Table.Td>
                            <MemberLink name={row.member} />
                          </Table.Td>
                          <Table.Td data-testid="tickers-trade-history-owner">
                            {ownerLabel(row.owner_type)}
                          </Table.Td>
                          <Table.Td>
                            <DirectionBadge
                              label={row.transaction_type_label}
                              amountRangeRaw={row.amount_range_raw}
                              size="xs"
                              readFrom={row.read_from}
                            />
                          </Table.Td>
                          <Table.Td>
                            <Text
                              size="sm"
                              style={{ opacity: rangeOpacity(row.amount_range_raw) }}
                            >
                              {row.amount_range_raw}
                            </Text>
                          </Table.Td>
                          <Table.Td>
                            {row.price_trade ? `$${Number(row.price_trade).toFixed(2)}` : "—"}
                          </Table.Td>
                          <Table.Td>
                            {row.price_asof ? `$${Number(row.price_asof).toFixed(2)}` : "—"}
                          </Table.Td>
                          <Table.Td
                            c={returnColor(row.return_pct)}
                            fw={600}
                            data-testid="tickers-trade-history-return"
                          >
                            {row.is_non_equity ? (
                              <Tooltip
                                label="Non-equity asset (bond, treasury, etc.) — no daily market price."
                                withArrow
                              >
                                <Text component="span" c="dimmed" fw={400}>
                                  n/a
                                </Text>
                              </Tooltip>
                            ) : (
                              formatSignedPercent(row.return_pct)
                            )}
                          </Table.Td>
                          <Table.Td c={returnColor(row.est_pnl_usd)}>
                            {row.is_non_equity ? (
                              <Tooltip
                                label="Non-equity asset (bond, treasury, etc.) — no daily market price."
                                withArrow
                              >
                                <Text component="span" c="dimmed" fw={400}>
                                  n/a
                                </Text>
                              </Tooltip>
                            ) : row.est_pnl_usd == null ? (
                              "—"
                            ) : (
                              `${row.est_pnl_usd >= 0 ? "+" : ""}$${Math.abs(
                                row.est_pnl_usd,
                              ).toLocaleString(undefined, { maximumFractionDigits: 0 })}`
                            )}
                          </Table.Td>
                        </Table.Tr>
                      ))}
                    </Table.Tbody>
                  </Table>
                </CardTable>
              ) : (
                <Text c="dimmed">
                  {amountRange
                    ? `No disclosures in the selected range (${amountRange}).`
                    : "No disclosures in the active slice for this ticker."}
                </Text>
              )}
            </ChartCard>

            <ChartCard collapsible title={COPY.tickers.priceMembers} testId="tickers-price-overlay">
              {hasPrices && priceOverlay.data ? (
                <PriceMembersPanel
                  // A new ticker or period starts from no selection and its own dates.
                  key={`${tickerForView}:${lookback ?? "all"}`}
                  ticker={tickerForView}
                  bars={priceOverlay.data.bars}
                  trades={priceOverlay.data.trades}
                  lookback={lookback}
                  timing={timingByMember}
                />
              ) : priceOverlay.isLoading ? (
                <Text c="dimmed">Loading prices…</Text>
              ) : (
                <>
                  <Text c="dimmed" data-testid="tickers-no-polygon">
                    {COPY.tickers.noPolygon}
                  </Text>
                  <TickerTimeline
                    rows={memberTimeline.data?.rows ?? []}
                    yOrder={memberTimeline.data?.members}
                    testId="tickers-timeline-chart"
                  />
                </>
              )}
            </ChartCard>

            <ChartCard collapsible title={COPY.tickers.cumulativeExposure} testId="tickers-cumulative">
              <CumulativeExposurePerMember
                key={tickerForView}
                members={cumulative.data?.members ?? []}
                rows={cumulative.data?.rows ?? []}
                truncated={cumulative.data?.truncated}
              />
            </ChartCard>
          </Stack>
        )}
      </Stack>
    </PageState>
  );
}
