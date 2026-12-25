import { Paper, Stack, Text, Title } from "@mantine/core";

type SectionIntroProps = {
  kicker: string;
  title: string;
  copy?: string;
};

/** Page heading. A phone shows only the kicker, as a one-line title (globals.css). */
export function SectionIntro({ kicker, title, copy }: SectionIntroProps) {
  return (
    <Paper p="md" radius="md" withBorder className="section-intro" data-testid="section-intro">
      <Stack gap={4}>
        <Text size="xs" c="dimmed" tt="uppercase" fw={700} className="section-intro-kicker">
          {kicker}
        </Text>
        <Title order={2} className="section-intro-title">{title}</Title>
        {copy ? (
          <Text c="dimmed" size="sm" className="section-intro-copy">
            {copy}
          </Text>
        ) : null}
      </Stack>
    </Paper>
  );
}
