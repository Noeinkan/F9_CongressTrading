import { Text } from "@mantine/core";
import { useMemo } from "react";

import type { PriceBar, PriceTrade } from "@/charts/priceOverlay";
import { buildPriceOverlayOption, periodStart } from "@/charts/priceOverlay";

import { EChartsChart } from "./EChartsChart";

type PriceOverlayChartProps = {
  bars: PriceBar[];
  trades: PriceTrade[];
  /** Period filter: the chart opens on it, the slider reaches the rest. */
  lookback?: string | null;
  testId?: string;
};

export function PriceOverlayChart({ bars, trades, lookback = null, testId }: PriceOverlayChartProps) {
  const lastDay = bars[bars.length - 1]?.date;
  // Memoised: a new option on every render would put the slider back.
  const option = useMemo(
    () => buildPriceOverlayOption(bars, trades, lastDay ? periodStart(lookback, lastDay) : null),
    [bars, trades, lookback, lastDay],
  );
  const missing = trades.filter((t) => t.y == null).length;
  return (
    <>
      <Text size="xs" c="dimmed" mb="xs">
        ▲ buy, ▼ sell; a bigger marker is a bigger disclosed amount, ×2 means two trades that day.
        ○ is the day a trade was made public. Drag the slider to change the dates.
      </Text>
      <EChartsChart
        option={option}
        height={420}
        notMerge
        testId={testId ?? "price-overlay-chart"}
      />
      {missing > 0 ? (
        <Text size="xs" c="dimmed" data-testid="price-overlay-missing">
          {missing} trade{missing === 1 ? "" : "s"} not drawn: older than the price history we hold.
        </Text>
      ) : null}
    </>
  );
}
