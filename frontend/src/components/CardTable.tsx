import { Button, Table, type StyleProp, type MantineSpacing } from "@mantine/core";
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";

import "./CardTable.css";

/** Rows shown on a phone before "Show all" (the CSS rule repeats this number). */
const PHONE_ROWS = 10;
/** Width of a full card line; `phoneSpans` are twelfths of it. */
const FULL = 12;
const DEFAULT_SPAN = 4;

type CardTableProps = {
  /** Desktop scroll width. Leave it out when `children` brings its own scroll box. */
  minWidth?: number;
  mt?: StyleProp<MantineSpacing>;
  /**
   * Width of each column on a phone card, in twelfths, in column order. A first
   * column of 12 is the card's title and shows no label. Default: first column
   * 12, the others 4 (three to a line).
   */
  phoneSpans?: readonly number[];
  children: ReactNode;
};

/** The header text without its sort arrow, or the shorter `data-phone-label` when set. */
function headerLabel(th: HTMLTableCellElement): string {
  return th.dataset.phoneLabel ?? (th.textContent ?? "").replace(/[↕↑↓]/g, "").trim();
}

/** Copy each column's label and card width onto its cells, for CardTable.css to read. */
function stampCells(table: HTMLTableElement, phoneSpans: readonly number[] | undefined) {
  const labels = [...(table.tHead?.rows[0]?.cells ?? [])].map(headerLabel);
  for (const row of table.tBodies[0]?.rows ?? []) {
    [...row.cells].forEach((cell, i) => {
      const wholeRow = cell.colSpan > 1;
      const span = wholeRow ? FULL : (phoneSpans?.[i] ?? (i === 0 ? FULL : DEFAULT_SPAN));
      cell.style.setProperty("--phone-span", String(span));
      cell.toggleAttribute("data-card-title", i === 0 && span === FULL);
      if (wholeRow) cell.removeAttribute("data-label");
      else cell.setAttribute("data-label", labels[i] ?? "");
    });
  }
}

/**
 * Wrapper for every wide table. On a desktop it is a plain scrolling table; on a
 * phone each row becomes a card with labelled values, so nothing scrolls sideways.
 */
export function CardTable({ minWidth, mt, phoneSpans, children }: CardTableProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [rowCount, setRowCount] = useState(0);
  const [expanded, setExpanded] = useState(false);

  const spansRef = useRef(phoneSpans);
  spansRef.current = phoneSpans;

  // Rows come and go without this component re-rendering (a page change, a
  // row component of its own), so watch the DOM rather than the props. Only
  // added or removed nodes are watched: stamping changes attributes, so it
  // cannot set the observer off again.
  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;
    const refresh = () => {
      const table = root.querySelector("table");
      if (!table) return;
      stampCells(table, spansRef.current);
      setRowCount(table.tBodies[0]?.rows.length ?? 0);
    };
    refresh();
    const observer = new MutationObserver(refresh);
    observer.observe(root, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, []);

  const toggle = () => {
    if (expanded) rootRef.current?.scrollIntoView?.({ block: "start" });
    setExpanded(!expanded);
  };

  return (
    <div ref={rootRef} className="card-table" data-collapsed={!expanded || undefined}>
      {minWidth == null ? (
        children
      ) : (
        <Table.ScrollContainer minWidth={minWidth} mt={mt}>
          {children}
        </Table.ScrollContainer>
      )}
      {rowCount > PHONE_ROWS ? (
        <Button
          hiddenFrom="xs"
          fullWidth
          variant="light"
          mt="xs"
          onClick={toggle}
          aria-expanded={expanded}
          data-testid="card-table-toggle"
        >
          {expanded ? `Show first ${PHONE_ROWS}` : `Show all ${rowCount}`}
        </Button>
      ) : null}
    </div>
  );
}
