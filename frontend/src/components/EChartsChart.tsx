import ReactECharts from "echarts-for-react";
import { useMemo } from "react";

import { adaptOptionForScreen } from "@/charts/responsive";
import { useIsMobile } from "@/hooks/useMediaQuery";

type EChartsChartProps = {
  option: Record<string, unknown> | null | undefined;
  height: number;
  testId?: string;
  onEvents?: Record<string, (params: unknown) => void>;
  notMerge?: boolean;
  lazyUpdate?: boolean;
};

export function EChartsChart({
  option,
  height,
  testId,
  onEvents,
  notMerge = false,
  lazyUpdate,
}: EChartsChartProps) {
  const phone = useIsMobile();
  const adapted = useMemo(
    () => (option ? adaptOptionForScreen(option, phone) : null),
    [option, phone],
  );
  if (!adapted) return null;
  return (
    <div data-testid={testId}>
      <ReactECharts
        option={adapted}
        style={{ height, width: "100%" }}
        opts={{ renderer: "svg" }}
        onEvents={onEvents}
        notMerge={notMerge}
        lazyUpdate={lazyUpdate}
      />
    </div>
  );
}
