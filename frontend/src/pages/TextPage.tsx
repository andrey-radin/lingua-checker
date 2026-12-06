import { useState } from "react";
import { Button, Card, FileButton, Group, Stack, Table, Text, Textarea, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { checkText, uploadFile, type TextFinding } from "../api";

const TYPE_LABEL: Record<string, string> = {
  foreign_word: "Иностранное слово",
  possible_trademark: "Возможный ТЗ",
  foreign_phrase: "Иностранное выражение",
};

export default function TextPage() {
  const [text, setText] = useState("");
  const [findings, setFindings] = useState<TextFinding[] | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    if (!text.trim()) return;
    setBusy(true);
    try {
      const r = await checkText(text);
      setFindings(r.findings);
    } catch (e: any) {
      notifications.show({ message: e?.response?.data?.detail || "Ошибка", color: "red" });
    } finally { setBusy(false); }
  };

  const onFile = async (f: File | null) => {
    if (!f) return;
    setBusy(true);
    try {
      const r = await uploadFile(f);
      setFindings(r.findings);
      notifications.show({ message: `Файл проверен: ${r.findings_count} находок`, color: "green" });
    } catch (e: any) {
      notifications.show({ message: e?.response?.data?.detail || "Ошибка файла", color: "red" });
    } finally { setBusy(false); }
  };

  return (
    <Stack>
      <Title order={2}>Проверка текста и файлов</Title>
      <Card withBorder>
        <Stack>
          <Textarea label="Текст для проверки" placeholder="Вставьте текст…" minRows={8}
            value={text} onChange={(e) => setText(e.currentTarget.value)} />
          <Group>
            <Button onClick={run} loading={busy}>Проверить текст</Button>
            <FileButton onChange={onFile} accept=".txt,.docx,.pdf">
              {(props) => <Button {...props} variant="light">Загрузить файл</Button>}
            </FileButton>
          </Group>
        </Stack>
      </Card>

      {findings && (
        <Card withBorder>
          <Title order={3} mb="sm">Результат: {findings.length} находок</Title>
          {findings.length === 0
            ? <Text c="green">Нарушений не найдено.</Text>
            : (
              <Table striped>
                <Table.Thead><Table.Tr>
                  <Table.Th>Слово / выражение</Table.Th><Table.Th>Тип</Table.Th>
                  <Table.Th>Контекст</Table.Th><Table.Th>Уверенность</Table.Th>
                </Table.Tr></Table.Thead>
                <Table.Tbody>
                  {findings.map((f, i) => (
                    <Table.Tr key={i}>
                      <Table.Td><Text fw={600}>{f.word}{f.normal_form && f.normal_form !== f.word ? <Text span size="xs" c="dimmed"> ({f.normal_form})</Text> : null}</Text></Table.Td>
                      <Table.Td>{TYPE_LABEL[f.violation_type] || f.violation_type}</Table.Td>
                      <Table.Td><Text size="sm" lineClamp={2} maw={500}>{f.context}</Text></Table.Td>
                      <Table.Td>{Math.round(f.confidence * 100)}%</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
        </Card>
      )}
    </Stack>
  );
}
