import { Select, Tooltip } from "@mantine/core";
import { useState } from "react";

import { useIsMobile } from "@/hooks/useMediaQuery";

import { LOOKBACK_OPTIONS, useFilters } from "./FilterContext";

const ALL = "all";

const DATA = LOOKBACK_OPTIONS.map((opt) => ({ value: opt.value ?? ALL, label: opt.label }));

/**
 * Top-bar time frame, shared by every page through `FilterContext` and kept in
 * the URL as `?lookback=` so a link carries it.
 */
export function PeriodFilter() {
  const { lookback, setLookback } = useFilters();
  const isMobile = useIsMobile();
  // The tooltip would sit on top of the open option list, so it rests meanwhile.
  const [listOpen, setListOpen] = useState(false);

  return (
    <Tooltip
      label="Time frame for every page, counted back from today: 1 year is the last 12 months. YTD runs from January 1st."
      multiline
      w={260}
      openDelay={400}
      disabled={listOpen}
    >
      <Select
        aria-label="Time frame"
        size="xs"
        w={isMobile ? 100 : 116}
        data={DATA}
        value={lookback ?? ALL}
        onChange={(value) => {
          if (!value) return;
          setLookback(value === ALL ? null : value);
        }}
        allowDeselect={false}
        onDropdownOpen={() => setListOpen(true)}
        onDropdownClose={() => setListOpen(false)}
        comboboxProps={{ withinPortal: true }}
        data-testid="topbar-period"
      />
    </Tooltip>
  );
}
