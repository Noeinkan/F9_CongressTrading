import {
  Anchor,
  Button,
  Group,
  Pagination,
  Slider,
  Stack,
  Table,
  Text,
  TextInput,
} from "@mantine/core";
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { rawExportCsvUrl, useRawTransactions } from "@/api/raw";
import type { ColumnMeta, RawParams } from "@/api/types";
import { CardTable } from "@/components/CardTable";
import { ChartCard } from "@/components/ChartCard";
import { DirectionBadge } from "@/components/DirectionBadge";
import { useFilters } from "@/components/FilterContext";
import { MemberLink } from "@/components/MemberLink";
import { PageState } from "@/components/PageState";
import { SectionIntro } from "@/components/SectionIntro";
import { TickerLink } from "@/components/TickerLink";
import { useDemoLock } from "@/hooks/useDemoLock";
import { formatCurrency, formatDate, formatNumber } from "@/utils/format";
import { ownerLabel } from "@/utils/owner";
import {
  classifyTransaction,
  directionTint,
} from "@/utils/transactions";

/** Free-text columns that may wrap on a phone; every other cell stays on one line. */
/** Width of each column on a phone card, in twelfths (see CardTable); 4 when absent. */
const PHONE_SPANS: Record<string, number> = {
  member: 8,
  owner_type: 4,
  issuer_name: 8,
  asset_name_normalized: 12,
  amount_low: 3,
  amount_high: 3,
  amount_range_raw: 6,
};

const LONG_TEXT_COLUMNS = new Set(["issuer_name", "asset_name_normalized"]);

function quartersParam(quarters: string[]): string | undefined {
  if (quarters.length === 4) return undefined;
  return quarters.join(",");
}

function cellContent(
  col: ColumnMeta,
  value: unknown,
  row: Record<string, unknown>,
): React.ReactNode {
  // Before the blank check: an empty owner has its own wording.
  if (col.key === "owner_type") return ownerLabel(value);
  if (value == null || value === "") return "—";
  switch (col.type) {
    case "date":
      return formatDate(value);
    case "currency":
      return formatCurrency(value);
    case "number":
      return formatNumber(value);
    default:
      if (col.key === "ticker" && typeof value === "string" && value) {
        return <TickerLink ticker={value} />;
      }
      if (col.key === "member" && typeof value === "string" && value) {
        return <MemberLink name={value} />;
      }
      if (col.key === "transaction_type_label" && typeof value === "string" && value) {
        return (
          <DirectionBadge
            label={value}
            amountRangeRaw={(row.amount_range_raw as string | null | undefined) ?? null}
            readFrom={row.read_from as string | null | undefined}
          />
        );
      }
      if (col.key === "disclosure_url" && typeof value === "string" && value) {
        return (
          <Anchor href={value} target="_blank" rel="noreferrer" size="sm">
            PDF
          </Anchor>
        );
      }
      if (LONG_TEXT_COLUMNS.has(col.key)) {
        // Clamped to two lines on a phone (globals.css); the full text stays in
        // the tooltip and the CSV export.
        return (
          <span className="f9-clamp" title={String(value)}>
            {String(value)}
          </span>
        );
      }
      return String(value);
  }
}

export function Raw() {
  const { lookback, quarters } = useFilters();
  const [searchParams, setSearchParams] = useSearchParams();
  const [searchDraft, setSearchDraft] = useState(searchParams.get("search") ?? "");
  const search = searchParams.get("search") ?? "";

  const page = Number(searchParams.get("page") ?? "1") || 1;
  const pageSize = Number(searchParams.get("page_size") ?? "50") || 50;
  const sortColumn = searchParams.get("sort") ?? "transaction_date";
  const sortOrder = (searchParams.get("order") ?? "desc") as "asc" | "desc";

  const periodParams = useMemo(
    () => ({
      lookback,
      quarters: quartersParam(quarters),
    }),
    [lookback, quarters],
  );

  const rawParams: RawParams = useMemo(
    () => ({
      ...periodParams,
      search: search || undefined,
      sort: sortColumn,
      order: sortOrder,
      page,
      page_size: pageSize,
    }),
    [periodParams, search, sortColumn, sortOrder, page, pageSize],
  );

  const { data, isLoading, isError } = useRawTransactions(rawParams);
  const csvLock = useDemoLock("csv_export");

  // Debounce search draft → URL so typing filters without requiring Enter.
  useEffect(() => {
    const handle = window.setTimeout(() => {
      const current = searchParams.get("search") ?? "";
      if (searchDraft === current) return;
      const next = new URLSearchParams(searchParams);
      if (searchDraft === "") next.delete("search");
      else next.set("search", searchDraft);
      next.set("page", "1");
      setSearchParams(next, { replace: true });
    }, 300);
    return () => window.clearTimeout(handle);
  }, [searchDraft, searchParams, setSearchParams]);

  const sorting: SortingState = [{ id: sortColumn, desc: sortOrder === "desc" }];

  const columns = useMemo(
    () =>
      (data?.columns ?? []).map((col) => ({
        id: col.key,
        accessorKey: col.key,
        header: col.label,
        enableSorting: col.sortable,
        meta: col,
      })),
    [data?.columns],
  );

  const phoneSpans = useMemo(
    () => (data?.columns ?? []).map((col) => PHONE_SPANS[col.key] ?? 4),
    [data?.columns],
  );

  const table = useReactTable({
    data: data?.rows ?? [],
    columns,
    state: { sorting },
    manualSorting: true,
    manualPagination: true,
    getCoreRowModel: getCoreRowModel(),
    pageCount: data?.total_pages ?? 0,
  });

  const updateParams = (patch: Record<string, string | number>) => {
    const next = new URLSearchParams(searchParams);
    for (const [key, value] of Object.entries(patch)) {
      if (value === "" && key === "search") next.delete("search");
      else next.set(key, String(value));
    }
    setSearchParams(next);
  };

  return (
    <PageState isLoading={isLoading} isError={isError} ready={data?.ready ?? false}>
      <Stack gap="md" data-testid="raw-page">
        <SectionIntro
          kicker="Raw Data"
          title="Filtered normalized dataset"
          copy="Server-side sort, filter, and pagination over the active period slice. Export the full filtered set as CSV."
        />

        <Group justify="space-between" align="flex-end" wrap="wrap" gap="md">
          <Group gap="md" align="flex-end" wrap="wrap">
            <TextInput
              label="Search"
              placeholder="Member, ticker, issuer…"
              value={searchDraft}
              onChange={(e) => setSearchDraft(e.currentTarget.value)}
              data-testid="raw-search"
            />
            <div style={{ minWidth: 200 }}>
              <Text size="sm" fw={500} mb={4}>
                Rows per page: {pageSize}
              </Text>
              <Slider
                min={10}
                max={200}
                step={10}
                value={pageSize}
                onChange={(v) => updateParams({ page_size: v, page: 1 })}
                data-testid="raw-page-size"
              />
            </div>
          </Group>
          <Group gap="xs" align="center">
            <Button
              component="a"
              href={rawExportCsvUrl(rawParams)}
              download
              variant="light"
              onClick={(event) => {
                if (csvLock.locked) {
                  event.preventDefault();
                  csvLock.open();
                }
              }}
              data-testid="raw-download"
            >
              Download CSV
            </Button>
            {csvLock.locked ? (
              <Text size="xs" c="dimmed" data-testid="raw-download-lock-hint">
                Available with full access
              </Text>
            ) : null}
          </Group>
        </Group>

        <ChartCard collapsible title="Transactions" testId="raw-table-card">
          <CardTable minWidth={1480} phoneSpans={phoneSpans}>
            <Table striped highlightOnHover data-testid="raw-table">
              <Table.Thead>
                {table.getHeaderGroups().map((hg) => (
                  <Table.Tr key={hg.id}>
                    {hg.headers.map((header) => {
                      const col = header.column.columnDef.meta as ColumnMeta | undefined;
                      return (
                        <Table.Th
                          key={header.id}
                          aria-sort={
                            !col?.sortable
                              ? undefined
                              : sortColumn !== col.key
                                ? "none"
                                : sortOrder === "desc"
                                  ? "descending"
                                  : "ascending"
                          }
                          style={{ cursor: col?.sortable ? "pointer" : "default" }}
                          onClick={() => {
                            if (!col?.sortable) return;
                            const nextOrder =
                              sortColumn === col.key && sortOrder === "desc" ? "asc" : "desc";
                            updateParams({ sort: col.key, order: nextOrder, page: 1 });
                          }}
                          data-testid={`raw-sort-${header.id}`}
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          {sortColumn === header.id ? (sortOrder === "desc" ? " ↓" : " ↑") : ""}
                        </Table.Th>
                      );
                    })}
                  </Table.Tr>
                ))}
              </Table.Thead>
              <Table.Tbody>
                {table.getRowModel().rows.length ? (
                  table.getRowModel().rows.map((row) => {
                    const typed =
                      typeof row.original.transaction_type_label === "string"
                        ? row.original.transaction_type_label
                        : "";
                    const tint = directionTint(
                      classifyTransaction(typed),
                      (row.original.amount_range_raw as string | null | undefined) ?? null,
                    );
                    return (
                      <Table.Tr
                        key={row.id}
                        data-testid="raw-row"
                        data-direction={classifyTransaction(typed)}
                        style={tint ? { background: tint } : undefined}
                      >
                        {row.getVisibleCells().map((cell) => {
                          const col = cell.column.columnDef.meta as ColumnMeta;
                          return (
                            <Table.Td key={cell.id}>
                              {cellContent(
                                col,
                                cell.getValue(),
                                row.original as Record<string, unknown>,
                              )}
                            </Table.Td>
                          );
                        })}
                      </Table.Tr>
                    );
                  })
                ) : (
                  <Table.Tr>
                    <Table.Td colSpan={columns.length || 1}>
                      <Text c="dimmed" ta="center" py="md">
                        No rows match the current filters.
                      </Text>
                    </Table.Td>
                  </Table.Tr>
                )}
              </Table.Tbody>
            </Table>
          </CardTable>
          {data && data.total_pages > 0 ? (
            <Group justify="space-between" mt="md">
              <Text size="sm" c="dimmed">
                {data.total.toLocaleString()} rows · page {data.page} of {data.total_pages}
              </Text>
              <Pagination
                total={data.total_pages}
                value={data.page}
                onChange={(p) => updateParams({ page: p })}
                data-testid="raw-pagination"
              />
            </Group>
          ) : null}
        </ChartCard>
      </Stack>
    </PageState>
  );
}
