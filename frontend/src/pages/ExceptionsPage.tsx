import { useEffect, useState } from "react";
import { Button, Card, Group, Modal, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { addException, deleteException, listExceptions, type ExceptionEntry } from "../api";

export default function ExceptionsPage() {
  const [items, setItems] = useState<ExceptionEntry[]>([]);
  const [word, setWord] = useState("");
  const [opened, setOpened] = useState(false);

  const refresh = () => listExceptions().then(setItems).catch(() => {});
  useEffect(() => { refresh(); }, []);

  const add = async () => {
    if (!word.trim()) return;
    try {
      await addException(word.trim());
      setWord(""); setOpened(false);
      notifications.show({ message: "Исключение добавлено", color: "green" });
      refresh();
    } catch (e: any) {
      notifications.show({ message: e?.response?.data?.detail || "Ошибка", color: "red" });
    }
  };

  const del = async (id: string) => {
    await deleteException(id);
    refresh();
  };

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Глобальные исключения</Title>
        <Button onClick={() => setOpened(true)}>Добавить слово</Button>
      </Group>
      <Text size="sm" c="dimmed">
        Слова из этого списка не считаются нарушениями (бренды, внутренние термины и т.п.).
        Для составных выражений используйте товарные знаки — добавление через API.
      </Text>
      <Card withBorder padding={0}>
        <Table striped>
          <Table.Thead><Table.Tr>
            <Table.Th>Слово</Table.Th><Table.Th></Table.Th>
          </Table.Tr></Table.Thead>
          <Table.Tbody>
            {items.map((e) => (
              <Table.Tr key={e.id}>
                <Table.Td><Text fw={600}>{e.word}</Text></Table.Td>
                <Table.Td><Button size="compact-xs" color="red" variant="subtle" onClick={() => del(e.id)}>Удалить</Button></Table.Td>
              </Table.Tr>
            ))}
            {!items.length && <Table.Tr><Table.Td colSpan={2}><Text c="dimmed" ta="center" py="md">Исключений нет</Text></Table.Td></Table.Tr>}
          </Table.Tbody>
        </Table>
      </Card>

      <Modal opened={opened} onClose={() => setOpened(false)} title="Новое исключение">
        <Stack>
          <TextInput label="Слово" placeholder="напр. mybrand" value={word}
            onChange={(e) => setWord(e.currentTarget.value)}
            onKeyDown={(e) => e.key === "Enter" && add()} />
          <Button onClick={add}>Сохранить</Button>
        </Stack>
      </Modal>
    </Stack>
  );
}
