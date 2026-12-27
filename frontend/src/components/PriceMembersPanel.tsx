import { Button, Group, Select, Text } from "@mantine/core";
import { useCallback, useMemo, useRef, useState } from "react";

import type { TimingRow } from "@/api/types";
import {
  buildPriceMembersOption,
  laneMembers,
  memberFromClick,
  priceMembersHeight,
  type Zoom,
} from "@/charts/priceMembers";
import { periodStart, type PriceBar, type PriceTrade } from "@/charts/priceOverlay";
import { useIsMobile } from "@/hooks/useMediaQuery";

import { EChartsChart } from "./EChartsChart";
import { MemberLink } from "./MemberLink";
import { VERDICT } from "./TimingScore";

/** Lines shown before "Show all", so price and members fit one screen. */
const FIRST_LANES = 12;

type Props = {
  ticker: string;
  bars: PriceBar[];
  trades: PriceTrade[];
  lookback: string | null;
  timing: Map<string, TimingRow>;
};

function timingText(row: TimingRow | undefined, ticker: string): string {
  if (!row) return "";
  const overall =
    row.score == null || row.verdict === "too_few"
      ? `Timing: too few trades to score (${row.trades})`
      : `Timing ${Math.round(row.score)}/100 over all stocks (${VERDICT[row.verdict].label.toLowerCase()}, ${row.trades} trades)`;
  const n = row.ticker_trades ?? 0;
  const here =
    row.ticker_score == null || !n
      ? ""
      : ` · ${Math.round(row.ticker_score)}/100 on ${ticker} (${n} trade${n === 1 ? "" : "s"})`;
  return overall + here;
}

export function PriceMembersPanel({ ticker, bars, trades, lookback, timing }: Props) {
  const phone = useIsMobile();
  const [selected, setSelected] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [search, setSearch] = useState("");
  // Choosing someone redraws the chart; the slider must stay where it was.
  const zoom = useRef<Zoom | null>(null);

  const members = useMemo(() => laneMembers(trades), [trades]);
  const lanes = useMemo(() => {
    const names = members.map((m) => m.name);
    if (showAll) return names;
    const first = names.slice(0, FIRST_LANES);
    return selected && !first.includes(selected) ? [...first, selected] : first;
  }, [members, showAll, selected]);

  const lastDay = bars[bars.length - 1]?.date;
  const option = useMemo(
    () =>
      buildPriceMembersOption(bars, trades, lanes, {
        selected,
        from: lastDay ? periodStart(lookback, lastDay) : null,
        zoom: zoom.current,
        phone,
      }),
    [bars, trades, lanes, selected, lookback, lastDay, phone],
  );

  const toggle = useCallback((name: string) => setSelected((now) => (now === name ? null : name)), []);
  // Stable: new handlers would make the chart start over.
  const onEvents = useMemo(
    () => ({
      click: (params: unknown) => {
        const name = memberFromClick(params);
        if (name) toggle(name);
      },
      datazoom: (params: unknown) => {
        const p = params as Partial<Zoom>;
        if (p.start != null && p.end != null) zoom.current = { start: p.start, end: p.end };
      },
    }),
    [toggle],
  );

  const missing = trades.filter((t) => t.y == null && (!selected || t.member === selected)).length;
  const hidden = members.length - FIRST_LANES;

  return (
    <>
      <Group gap="md" align="center">
        <Select
          aria-label="Show one member"
          placeholder="All members: pick one to isolate"
          data={members.map((m) => ({ value: m.name, label: `${m.name} (${m.trades})` }))}
          value={selected}
          onChange={setSelected}
          searchable
          searchValue={search}
          onSearchChange={setSearch}
          // Start from an empty field; leaving it puts the name back.
          onFocus={() => setSearch("")}
          nothingFoundMessage="No match"
          clearable
          w={{ base: "100%", xs: 340 }}
          data-testid="price-members-select"
        />
        {selected ? (
          <Text size="sm" data-testid="price-members-summary">
            <MemberLink name={selected}>Open profile</MemberLink>
            {timing.has(selected) ? ` · ${timingText(timing.get(selected), ticker)}` : ""}
          </Text>
        ) : null}
      </Group>
      <Text size="xs" c="dimmed">
        ▲ buy, ▼ sell; a bigger marker is a bigger disclosed amount, ×2 means two trades that day. ○ is the day a trade
        was made public. Click a name or a marker in the lower half to see that person alone, again to go back. The
        slider moves both halves.
      </Text>
      <EChartsChart
        option={option}
        height={priceMembersHeight(lanes.length)}
        notMerge
        onEvents={onEvents}
        testId="price-members-chart"
      />
      {hidden > 0 ? (
        <Button
          variant="subtle"
          size="xs"
          onClick={() => setShowAll((v) => !v)}
          aria-expanded={showAll}
          data-testid="price-members-show-all"
        >
          {showAll ? `Show the ${FIRST_LANES} most recent` : `Show all ${members.length} members`}
        </Button>
      ) : null}
      {missing > 0 ? (
        <Text size="xs" c="dimmed">
          {missing} trade{missing === 1 ? "" : "s"} not on the price line: older than the price history we hold.
        </Text>
      ) : null}
    </>
  );
}
