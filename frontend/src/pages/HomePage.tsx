import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Card, Group, NumberInput, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { listScans, startScan, type Scan } from "../api";

const STATUS_LABEL: Record<string, string> = {
  queued: "В очереди", running: "Сканируется", paused: "Пауза",
  completed: "Завершён", stopped: "Остановлен", failed: "Ошибка",
};

export default function HomePage() {
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState(50);
  const [scans, setScans] = useState<Scan[]>([]);
  const [busy, setBusy] = useState(false);
  const nav = useNavigate();

  const refresh = () => listScans().then(setScans).catch(() => {});
  useEffect(() => { refresh(); const t = setInterval(refresh, 5000); return () => clearInterval(t); }, []);

  const submit = async () => {
    if (!url.trim()) return;
    setBusy(true);
    try {
      const s = await startScan(url.trim(), maxPages);
      notifications.show({ message: "Сканирование запущено", color: "green" });
      nav(`/scan/${s.id}`);
    } catch (e: any) {
      notifications.show({ message: e?.response?.data?.detail || "Ошибка запуска", color: "red" });
    } finally { setBusy(false); }
  };

  return (
    <Stack>
      <Title order={2}>Сканирование сайта</Title>
      <Card withBorder>
        <Group align="flex-end">
          <TextInput label="URL сайта" placeholder="https://example.ru" value={url}
            onChange={(e) => setUrl(e.currentTarget.value)} style={{ flex: 1 }}
            onKeyDown={(e) => e.key === "Enter" && submit()} />
          <NumberInput label="Лимит страниц" value={maxPages} onChange={(v) => setMaxPages(Number(v) || 50)} min={1} max={500} w={140} />
          <Button onClick={submit} loading={busy}>Запустить</Button>
        </Group>
      </Card>

      <Title order={3} mt="md">История сканирований</Title>
      <Card withBorder padding={0}>
        <Table striped highlightOnHover>
          <Table.Thead><Table.Tr>
            <Table.Th>Сайт</Table.Th><Table.Th>Статус</Table.Th>
            <Table.Th>Страниц</Table.Th><Table.Th>Нарушений</Table.Th>
            <Table.Th>Дата</Table.Th><Table.Th></Table.Th>
          </Table.Tr></Table.Thead>
          <Table.Tbody>
            {scans.map((s) => (
              <Table.Tr key={s.id} style={{ cursor: "pointer" }} onClick={() => nav(`/scan/${s.id}`)}>
                <Table.Td><Text size="sm" lineClamp={1}>{s.url}</Text></Table.Td>
                <Table.Td>{STATUS_LABEL[s.status] || s.status}</Table.Td>
                <Table.Td>{s.stats?.pages_processed ?? 0}</Table.Td>
                <Table.Td>{s.stats?.total_violations ?? 0}</Table.Td>
                <Table.Td><Text size="xs" c="dimmed">{new Date(s.created_at).toLocaleString("ru")}</Text></Table.Td>
                <Table.Td><Button size="compact-xs" variant="light" onClick={(e) => { e.stopPropagation(); nav(`/scan/${s.id}`); }}>Открыть</Button></Table.Td>
              </Table.Tr>
            ))}
            {!scans.length && <Table.Tr><Table.Td colSpan={6}><Text c="dimmed" ta="center" py="md">Сканирований пока нет</Text></Table.Td></Table.Tr>}
          </Table.Tbody>
        </Table>
      </Card>
    </Stack>
  );
}
