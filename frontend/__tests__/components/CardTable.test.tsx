import { MantineProvider, Table } from "@mantine/core";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { CardTable } from "@/components/CardTable";

function Rows({ count }: { count: number }) {
  return (
    <MantineProvider>
      <CardTable minWidth={600} phoneSpans={[12, 6, 6]}>
        <Table data-testid="t">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Member</Table.Th>
              <Table.Th aria-sort="descending">Trades ↓</Table.Th>
              <Table.Th data-phone-label="Then">Price (trade)</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {Array.from({ length: count }, (_, i) => (
              <Table.Tr key={i}>
                <Table.Td>Member {i}</Table.Td>
                <Table.Td>{i}</Table.Td>
                <Table.Td>$1.00</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </CardTable>
    </MantineProvider>
  );
}

describe("CardTable", () => {
  it("labels each cell with its column for the phone cards", () => {
    render(<Rows count={2} />);
    const cells = screen.getByText("Member 0").closest("tr")!.querySelectorAll("td");
    // The first full-width cell is the card's title: no label shown.
    expect(cells[0]).toHaveAttribute("data-card-title");
    expect(cells[0]!.style.getPropertyValue("--phone-span")).toBe("12");
    // The sort arrow is not part of the label; a short phone label wins.
    expect(cells[1]).toHaveAttribute("data-label", "Trades");
    expect(cells[2]).toHaveAttribute("data-label", "Then");
    expect(cells[2]!.style.getPropertyValue("--phone-span")).toBe("6");
  });

  it("offers Show all only past ten rows, and labels rows added later", async () => {
    const { rerender } = render(<Rows count={10} />);
    expect(screen.queryByTestId("card-table-toggle")).not.toBeInTheDocument();

    rerender(<Rows count={14} />);
    const toggle = await screen.findByTestId("card-table-toggle");
    expect(toggle).toHaveTextContent("Show all 14");
    await waitFor(() =>
      expect(screen.getByText("Member 13").closest("tr")!.querySelector("td + td")).toHaveAttribute(
        "data-label",
        "Trades",
      ),
    );

    await userEvent.click(toggle);
    expect(toggle).toHaveTextContent("Show first 10");
    expect(toggle.closest(".card-table")).not.toHaveAttribute("data-collapsed");
  });
});
