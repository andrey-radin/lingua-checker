import { useEffect, useState } from "react";
import { Button, Card, Group, Stack, Table, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { listDictionaries, reloadDictionaries, type DictionariesResponse } from "../api";

export default function DictionariesPage() {
  const [data, setData] = useState<DictionariesResponse | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = () => listDictionaries().then(setData).catch(() => {});
  useEffect(() => { refresh(); }, []);

  const reload = async () => {
    setBusy(true);
    try {
      const r = await reloadDictionaries();
      notifications.show({ message: `Лексикон перезагружен: ${r.lexicon_total} форм`, color: "green" });
      refresh();
    } catch {
      notifications.show({ message: "Ошибка перезагрузки", color: "red" });
    } finally { setBusy(false); }
  };

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Нормативные словари</Title>
        <Button variant="light" onClick={reload} loading={busy}>Перезагрузить лексикон</Button>
      </Group>
      <Text size="sm" c="dimmed">
        9 официальных словарей по распоряжениям Правительства РФ №1102-р, №757-р, №1406-р.
        Источники: ruslang.ru / Национальный словарный фонд.
      </Text>
      {data && (
        <Text size="sm">Всего словоформ в лексиконе: <b>{data.lexicon_total.toLocaleString("ru")}</b></Text>
      )}
      <Card withBorder padding={0}>
        <Table striped>
          <Table.Thead><Table.Tr>
            <Table.Th>Словарь</Table.Th><Table.Th>Версия</Table.Th><Table.Th>Записей</Table.Th><Table.Th>Источник</Table.Th>
          </Table.Tr></Table.Thead>
          <Table.Tbody>
            {(data?.dictionaries ?? []).map((d) => (
              <Table.Tr key={d.name}>
                <Table.Td>{d.name}</Table.Td>
                <Table.Td><Text size="xs" ff="monospace">{d.version || "—"}</Text></Table.Td>
                <Table.Td>{d.word_count.toLocaleString("ru")}</Table.Td>
                <Table.Td><Text size="xs" c="dimmed" lineClamp={1} maw={280}>{d.source || "—"}</Text></Table.Td>
              </Table.Tr>
            ))}
            {!data?.dictionaries.length && <Table.Tr><Table.Td colSpan={4}><Text c="dimmed" ta="center" py="md">Словари не загружены</Text></Table.Td></Table.Tr>}
          </Table.Tbody>
        </Table>
      </Card>
    </Stack>
  );
}
