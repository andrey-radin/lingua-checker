import { useEffect, useMemo, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Accordion, Badge, Button, Card, Group, Loader, Stack, Table, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { deleteScan, exportScanUrl, getScan, openScanStream, pauseScan, resumeScan, scanViolations, stopScan,
  type ScanDetail, type Violation } from "../api";

const TYPE_LABEL: Record<string, string> = {
  foreign_word: "Иностранное слово",
  possible_trademark: "Возможный товарный знак",
  foreign_phrase: "Иностранное выражение",
};

export default function ScanPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const [scan, setScan] = useState<ScanDetail | null>(null);
  const [violations, setViolations] = useState<Violation[]>([]);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    if (!id) return;
    try {
      const s = await getScan(id);
      setScan({
        ...s,
        pages_crawled: s.stats?.pages_processed ?? 0,
        violations_count: s.stats?.total_violations ?? 0,
        current_url: s.stats?.last_url,
      } as ScanDetail & Record<string, any>);
      if (s.status === "completed" || s.status === "stopped" || s.status === "paused") {
        setViolations(await scanViolations(id));
      }
    } catch { /* ignore */ }
  };

  useEffect(() => {
    load();
    if (!id) return;
    const es = openScanStream(id, (e) => {
      setScan((prev) => prev ? { ...prev, ...e } : prev);
      if (["completed", "failed", "stopped", "paused"].includes(e.status)) {
        es.close();
        load();
      }
    });
    return () => es.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const grouped = useMemo(() => {
    const m = new Map<string, Violation[]>();
    for (const v of violations) {
      const k = v.normal_form || v.word.toLowerCase();
      if (!m.has(k)) m.set(k, []);
      m.get(k)!.push(v);
    }
    return [...m.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [violations]);

  const act = async (fn: () => Promise<any>) => {
    setBusy(true);
    try { await fn(); await load(); } catch (e: any) {
      notifications.show({ message: e?.response?.data?.detail || "Ошибка", color: "red" });
    } finally { setBusy(false); }
  };

  if (!scan) return <Loader />;
  const active = scan.status === "running" || scan.status === "queued";

  return (
    <Stack>
      <Group justify="space-between">
        <div>
          <Title order={2} lineClamp={1}>{scan.url}</Title>
          <Text size="sm" c="dimmed">{scan.status} · страниц: {(scan as any).pages_crawled ?? scan.stats?.pages_processed ?? 0} · нарушений: {(scan as any).violations_count ?? scan.stats?.total_violations ?? 0}</Text>
        </div>
        <Group>
          {scan.status === "running" && <Button variant="light" onClick={() => act(() => pauseScan(id!))} loading={busy}>Пауза</Button>}
          {scan.status === "paused" && <Button onClick={() => act(() => resumeScan(id!))} loading={busy}>Продолжить</Button>}
          {active && <Button color="red" variant="light" onClick={() => act(() => stopScan(id!))} loading={busy}>Стоп</Button>}
          {violations.length > 0 && (
            <>
              <Button component="a" href={exportScanUrl(id!, "xlsx")} variant="light" color="green">XLSX</Button>
              <Button component="a" href={exportScanUrl(id!, "pdf")} variant="light" color="red">PDF</Button>
            </>
          )}
          <Button variant="subtle" color="red" onClick={async () => {
            if (!confirm("Удалить сканирование и все данные?")) return;
            await deleteScan(id!); nav("/");
          }}>Удалить</Button>
        </Group>
      </Group>

      {(scan as any).current_url && active && (
        <Card withBorder><Text size="sm" c="dimmed">Текущая страница: {(scan as any).current_url}</Text></Card>
      )}
      {(scan as any).error && <Card withBorder><Text c="red" size="sm">{(scan as any).error}</Text></Card>}

      {violations.length > 0 && (
        <>
          <Title order={3}>Найденные слова и выражения ({violations.length})</Title>
          <Accordion variant="separated">
            {grouped.map(([key, items]) => {
              const first = items[0];
              return (
                <Accordion.Item key={key} value={key}>
                  <Accordion.Control>
                    <Group gap="sm">
                      <Text fw={600}>{first.word}</Text>
                      {first.normal_form && first.normal_form !== first.word && <Text size="sm" c="dimmed">({first.normal_form})</Text>}
                      <Badge size="sm" variant="light">{TYPE_LABEL[first.violation_type] || first.violation_type}</Badge>
                      <Badge size="sm" color={first.confidence >= 0.6 ? "orange" : "gray"}>{Math.round(first.confidence * 100)}%</Badge>
                      <Text size="sm" c="dimmed">×{items.length}</Text>
                    </Group>
                  </Accordion.Control>
                  <Accordion.Panel>
                    <Table striped>
                      <Table.Thead><Table.Tr>
                        <Table.Th>Страница</Table.Th><Table.Th>Контекст</Table.Th><Table.Th>Тип</Table.Th>
                      </Table.Tr></Table.Thead>
                      <Table.Tbody>
                        {items.slice(0, 50).map((v) => (
                          <Table.Tr key={v.id}>
                            <Table.Td><Text size="xs" lineClamp={1} maw={280}>{v.page_url || "—"}</Text></Table.Td>
                            <Table.Td><Text size="sm" lineClamp={2} maw={500}>{v.context}</Text></Table.Td>
                            <Table.Td><Badge size="xs" variant="outline">{TYPE_LABEL[v.violation_type] || v.violation_type}</Badge></Table.Td>
                          </Table.Tr>
                        ))}
                      </Table.Tbody>
                    </Table>
                    {items.length > 50 && <Text size="xs" c="dimmed" mt="xs">Показаны первые 50 из {items.length}</Text>}
                  </Accordion.Panel>
                </Accordion.Item>
              );
            })}
          </Accordion>
        </>
      )}

      {scan.pages && scan.pages.length > 0 && (
        <>
          <Title order={3}>Обработанные страницы ({scan.pages.length})</Title>
          <Card withBorder padding={0}>
            <Table striped>
              <Table.Thead><Table.Tr><Table.Th>URL</Table.Th><Table.Th>Статус</Table.Th><Table.Th>Нарушений</Table.Th></Table.Tr></Table.Thead>
              <Table.Tbody>
                {scan.pages.map((p) => (
                  <Table.Tr key={p.id}>
                    <Table.Td><Text size="xs" lineClamp={1} maw={360}>{p.url}</Text></Table.Td>
                    <Table.Td><Text size="xs">{p.status}</Text></Table.Td>
                    <Table.Td>{p.violations_count || "—"}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Card>
        </>
      )}
    </Stack>
  );
}
