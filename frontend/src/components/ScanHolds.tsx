import { Anchor, Button, Group, Pagination, Select, Stack, Table, Text, TextInput } from "@mantine/core";
import { useState } from "react";

import { ApiError } from "@/api/client";
import { useApproveScanHold, useDismissScanHold, useScanHolds } from "@/api/scans";
import type { ScanHoldRow } from "@/api/types";
import { CardTable } from "@/components/CardTable";
import { ChartCard } from "@/components/ChartCard";
import { MemberLink } from "@/components/MemberLink";
import { useDemoLock } from "@/hooks/useDemoLock";
import { formatDate } from "@/utils/format";

const PAGE_SIZE = 25;

const TYPE_LABELS: Record<string, string> = {
  P: "Purchase",
  S: "Sale",
  "S (partial)": "Partial sale",
  E: "Exchange",
};

function errorMessage(error: unknown): string {
  const detail = error instanceof ApiError ? (error.body as { detail?: unknown } | null)?.detail : null;
  if (typeof detail === "string") return detail;
  return error instanceof Error ? error.message : "Action failed";
}

function HoldRow({ row, types, amounts }: { row: ScanHoldRow; types: string[]; amounts: string[] }) {
  const [asset, setAsset] = useState(row.asset_name_raw === "(unreadable)" ? "" : row.asset_name_raw);
  const [traded, setTraded] = useState(row.transaction_date);
  const [type, setType] = useState<string | null>(row.transaction_type || null);
  const [amount, setAmount] = useState<string | null>(row.amount_range_raw || null);
  const [error, setError] = useState<string | null>(null);
  const approve = useApproveScanHold();
  const dismiss = useDismissScanHold();
  const lock = useDemoLock("review_actions");
  const busy = approve.isPending || dismiss.isPending;
  const complete = Boolean(asset.trim() && traded && type && amount);

  const run = async (action: () => Promise<unknown>) => {
    if (lock.locked) {
      lock.open();
      return;
    }
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(errorMessage(caught));
    }
  };

  return (
    <Table.Tr data-testid={`scan-hold-${row.id}`}>
      <Table.Td>
        <MemberLink name={row.member} />
        <Text size="xs" c="dimmed">
          Filed {formatDate(row.filing_date)} ·{" "}
          <Anchor href={row.pdf_url} target="_blank" rel="noreferrer" size="xs">
            PDF page {row.source_page}
          </Anchor>
        </Text>
      </Table.Td>
      <Table.Td>
        <Text size="sm">{row.reason}</Text>
        {error ? <Text size="xs" c="red">{error}</Text> : null}
      </Table.Td>
      <Table.Td>
        <TextInput
          size="xs"
          miw={220}
          value={asset}
          placeholder="Asset name"
          aria-label="Asset name"
          onChange={(e) => setAsset(e.currentTarget.value)}
        />
      </Table.Td>
      <Table.Td>
        <TextInput
          size="xs"
          type="date"
          value={traded}
          aria-label="Transaction date"
          onChange={(e) => setTraded(e.currentTarget.value)}
        />
      </Table.Td>
      <Table.Td>
        <Select
          size="xs"
          w={130}
          data={types.map((value) => ({ value, label: TYPE_LABELS[value] ?? value }))}
          value={type}
          placeholder="Buy or sell"
          aria-label="Trade type"
          onChange={setType}
        />
      </Table.Td>
      <Table.Td>
        <Select
          size="xs"
          w={200}
          data={amounts}
          value={amount}
          placeholder="Amount"
          aria-label="Amount range"
          onChange={setAmount}
        />
      </Table.Td>
      <Table.Td>
        <Group gap={6} wrap="nowrap">
          <Button
            size="xs"
            disabled={busy || !complete}
            loading={approve.isPending}
            data-testid={`scan-approve-${row.id}`}
            onClick={() =>
              void run(() =>
                approve.mutateAsync({
                  id: row.id,
                  values: {
                    asset_name: asset.trim(),
                    transaction_date: traded,
                    transaction_type: type ?? "",
                    amount_range: amount ?? "",
                    owner_type: row.owner_type || null,
                  },
                }),
              )
            }
          >
            Confirm
          </Button>
          <Button
            size="xs"
            variant="subtle"
            color="gray"
            disabled={busy}
            loading={dismiss.isPending}
            data-testid={`scan-dismiss-${row.id}`}
            onClick={() => void run(() => dismiss.mutateAsync(row.id))}
          >
            Discard
          </Button>
        </Group>
      </Table.Td>
    </Table.Tr>
  );
}

/** Review card for rows read from scanned paper filings that failed a check. */
export function ScanHolds() {
  const [page, setPage] = useState(1);
  const { data } = useScanHolds(PAGE_SIZE, (page - 1) * PAGE_SIZE);
  if (!data || data.total === 0) return null;
  const pages = Math.ceil(data.total / PAGE_SIZE);

  return (
    <ChartCard collapsible title="Scanned trades to confirm" testId="scan-holds-card">
      <Stack gap="sm">
        <Text size="sm" c="dimmed">
          Read from paper filings, but something was unclear. These rows count nowhere until you
          confirm them: open the PDF page, correct the fields if needed, then press Confirm. Discard
          removes a row that is not a trade.
        </Text>
        <CardTable minWidth={1100} phoneSpans={[12, 12, 12, 6, 6, 12, 12]}>
          <Table striped data-testid="scan-holds-table">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Member</Table.Th>
                <Table.Th>What to check</Table.Th>
                <Table.Th>Asset</Table.Th>
                <Table.Th>Traded</Table.Th>
                <Table.Th>Type</Table.Th>
                <Table.Th>Amount</Table.Th>
                <Table.Th>Actions</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.rows.map((row) => (
                <HoldRow key={row.id} row={row} types={data.trade_types} amounts={data.amounts} />
              ))}
            </Table.Tbody>
          </Table>
        </CardTable>
        <Group justify="space-between">
          <Text size="sm" c="dimmed">
            {data.total.toLocaleString()} rows waiting
          </Text>
          {pages > 1 ? <Pagination total={pages} value={Math.min(page, pages)} onChange={setPage} /> : null}
        </Group>
      </Stack>
    </ChartCard>
  );
}
