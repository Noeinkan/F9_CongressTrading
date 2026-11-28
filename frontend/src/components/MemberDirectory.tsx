import { CloseButton, Group, SegmentedControl, Stack, Text, TextInput, UnstyledButton } from "@mantine/core";
import { useEffect, useMemo, useRef, useState } from "react";

import type { MembersLeaderboardRow } from "@/api/types";

type MemberDirectoryProps = {
  rows: MembersLeaderboardRow[];
  selectedMember?: string;
  autoFocus?: boolean;
  onSelect: (member: string) => void;
};

function searchWords(value: string): string[] {
  return value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
}

export function memberDetails(row: Pick<MembersLeaderboardRow, "chamber" | "party" | "state">): string {
  return [row.chamber, row.party, row.state].filter((value) => value && value !== "—").join(" · ");
}

export function MemberDirectory({ rows, selectedMember, autoFocus, onSelect }: MemberDirectoryProps) {
  const [query, setQuery] = useState("");
  const [chamber, setChamber] = useState("all");
  const searchInput = useRef<HTMLInputElement>(null);
  const resultsList = useRef<HTMLUListElement>(null);
  const chambers = useMemo(() => {
    const labels = [...new Set(rows.map((row) => row.chamber).filter(Boolean))].sort();
    return [{ label: "All", value: "all" }, ...labels.map((label) => ({ label, value: label }))];
  }, [rows]);

  const matches = useMemo(() => {
    const words = searchWords(query);
    return rows.filter((row) => {
      if (chamber !== "all" && row.chamber !== chamber) return false;
      const searchable = searchWords(`${row.member} ${memberDetails(row)}`);
      return words.every((word) => searchable.some((value) => value.startsWith(word)));
    });
  }, [rows, query, chamber]);

  useEffect(() => {
    if (resultsList.current) resultsList.current.scrollTop = 0;
  }, [query, chamber]);

  return (
    <Stack gap="sm" className="member-directory">
      <div className="member-directory-controls">
        <TextInput
          ref={searchInput}
          data-autofocus={autoFocus || undefined}
          type="search"
          label="Search members"
          placeholder="Name, party or state abbreviation"
          value={query}
          onChange={(event) => setQuery(event.currentTarget.value)}
          onKeyDown={(event) => {
            const [onlyMatch] = matches;
            if (event.key === "Enter" && !event.nativeEvent.isComposing && matches.length === 1 && onlyMatch) {
              event.preventDefault();
              onSelect(onlyMatch.member);
            }
          }}
          rightSection={query ? (
            <CloseButton
              type="button"
              aria-label="Clear member search"
              onClick={() => {
                setQuery("");
                searchInput.current?.focus();
              }}
            />
          ) : null}
        />
        {chambers.length > 2 ? (
          <Stack gap={4} role="group" aria-label="Filter by chamber">
            <Text size="sm" fw={500}>Chamber</Text>
            <SegmentedControl
              value={chamber}
              onChange={setChamber}
              data={chambers}
              fullWidth
            />
          </Stack>
        ) : null}
      </div>

      <Group justify="space-between" gap="xs">
        <Text size="sm" className="member-directory-secondary" role="status">
          {matches.length.toLocaleString()} {matches.length === 1 ? "member" : "members"}
        </Text>
        {matches.length > 0 ? (
          <Text size="sm" className="member-directory-secondary">Most trades first</Text>
        ) : null}
      </Group>

      {matches.length > 0 ? (
        <ul
          ref={resultsList}
          className="member-directory-results"
          role="list"
          aria-label="Member results"
        >
          {matches.map((row) => (
            <li key={row.member}>
              <UnstyledButton
                type="button"
                className="member-directory-result"
                aria-current={row.member === selectedMember ? "true" : undefined}
                onClick={() => onSelect(row.member)}
              >
                <span>
                  <Text component="span" fw={650} className="member-directory-name">{row.member}</Text>
                  <Text component="span" size="sm" className="member-directory-secondary">
                    {memberDetails(row)}
                  </Text>
                </span>
                <Text component="span" size="xs" fw={650} className="member-directory-trades">
                  {row.trades.toLocaleString()} {row.trades === 1 ? "trade" : "trades"}
                </Text>
              </UnstyledButton>
            </li>
          ))}
        </ul>
      ) : (
        <Text size="sm">No matching members. Try another search or chamber.</Text>
      )}
    </Stack>
  );
}
