import { Badge, Tooltip } from "@mantine/core";

/** Small mark on a trade that was read from the image of a paper filing. */
export function ScannedMark({ readFrom }: { readFrom?: string | null }) {
  if (readFrom !== "scan") return null;
  return (
    <Tooltip
      label="Read automatically from a scanned paper filing. A name, date or amount may be misread: check the PDF before relying on it."
      multiline
      w={260}
      withArrow
    >
      <Badge size="xs" variant="outline" color="gray" ml={6} data-testid="scanned-mark">
        Scanned
      </Badge>
    </Tooltip>
  );
}
