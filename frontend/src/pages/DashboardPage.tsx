import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { toast } from "sonner";
import {
  getStats, listScans, startScan,
  type Scan, type Stats,
  errDetail,
} from "@/api";
import { ACTIVE_STATUSES, SeverityBadge, StatusBadge } from "@/components/ui-bits";
import { fmtDateShort, fmtNum, hostOf } from "@/lib/format";

function StatCard({ label, value, hint, accent }: { label: string; value: string; hint?: string; accent?: string }) {
  return (
    <Card className="p-4">
      <div className="mb-1.5 text-[11.5px] font-medium uppercase tracking-wider text-muted-foreground">
        {label}
      </div>
      <div className={`text-[26px] font-semibold leading-none tracking-tight tabular-nums ${accent ?? ""}`}>
        {value}
      </div>
      {hint && <div className="mt-1.5 text-[11.5px] text-muted-foreground">{hint}</div>}
    </Card>
  );
}

export default function DashboardPage() {
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState("50");
  const [rescanHours, setRescanHours] = useState("none");
  const [scans, setScans] = useState<Scan[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [busy, setBusy] = useState(false);
  const nav = useNavigate();

  const refresh = useCallback(() => {
    listScans().then(setScans).catch(() => {});
    getStats().then(setStats).catch(() => {});
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  const hasActive = scans.some((s) => ACTIVE_STATUSES.includes(s.status));
  useEffect(() => {
    if (!hasActive) return;
    const t = setInterval(refresh, 3000);
    return () => clearInterval(t);
  }, [hasActive, refresh]);

  const submit = async () => {
    if (!url.trim()) return;
    setBusy(true);
    try {
      const s = await startScan(
        url.trim(),
        parseInt(maxPages, 10) || 50,
        2,
        rescanHours === "none" ? undefined : parseInt(rescanHours, 10),
      );
      toast.success("Сканирование запущено");
      nav(`/scan/${s.id}`);
    } catch (e: any) {
      toast.error(errDetail(e, "Ошибка запуска"));
    } finally {
      setBusy(false);
    }
  };

  const foreignCount = stats?.top_findings.filter((f) => f.violation_type !== "possible_trademark").length ?? 0;
  void foreignCount;

  return (
    <div>
      <div className="mb-5">
        <h1 className="text-xl font-semibold tracking-tight">Дашборд</h1>
        <p className="mt-1 text-[13px] text-muted-foreground">
          Сводка по проверкам языкового compliance
        </p>
      </div>

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          label="Сайтов проверено"
          value={fmtNum(stats?.scans_total ?? 0)}
          hint={stats?.scans_active ? `· ${stats.scans_active} в работе` : "· все завершены"}
        />
        <StatCard
          label="Страниц обработано"
          value={fmtNum(stats?.pages_total ?? 0)}
          hint={`≈ ${fmtNum(Math.round((stats?.chars_analyzed ?? 0) / 6))} слов проанализировано`}
        />
        <StatCard
          label="Находок"
          value={fmtNum(stats?.violations_total ?? 0)}
          hint="по всем сканированиям"
          accent="text-bad"
        />
        <StatCard
          label="База знаний"
          value={String(stats?.dictionaries_total ?? 0)}
          hint={`официальных словарей · ${fmtNum(stats?.lexicon_total ?? 0)} форм`}
        />
      </div>

      <Card className="mb-6 flex flex-wrap items-center gap-2.5 p-3.5">
        <Input
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          placeholder="https://example.ru — адрес сайта для проверки"
          className="h-9 min-w-[200px] flex-1"
        />
        <Input
          value={maxPages}
          onChange={(e) => setMaxPages(e.target.value.replace(/\D/g, ""))}
          placeholder="стр."
          title="Лимит страниц"
          className="h-9 w-[76px]"
        />
        <Select value={rescanHours} onValueChange={setRescanHours}>
          <SelectTrigger className="h-9 w-[150px]">
            <SelectValue placeholder="повтор" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="none">без повтора</SelectItem>
            <SelectItem value="24">ежедневно</SelectItem>
            <SelectItem value="168">еженедельно</SelectItem>
            <SelectItem value="720">ежемесячно</SelectItem>
          </SelectContent>
        </Select>
        <Button onClick={submit} disabled={busy || !url.trim()} className="max-sm:w-full">
          {busy ? "Запуск…" : "Запустить скан"}
        </Button>
        <Button
          variant="outline"
          className="max-sm:w-full"
          onClick={() => nav(`/text?mode=url${url.trim() ? `&u=${encodeURIComponent(url.trim())}` : ""}`)}
        >
          Проверить страницу
        </Button>
        <Button variant="outline" asChild className="max-sm:w-full">
          <Link to="/text">Проверить текст</Link>
        </Button>
      </Card>

      <div className="mb-3 mt-7 flex items-baseline justify-between">
        <h2 className="text-[14.5px] font-semibold">Последние сканирования</h2>
      </div>
      <Card className="overflow-hidden p-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Сайт</TableHead>
              <TableHead>Статус</TableHead>
              <TableHead className="hidden w-[110px] sm:table-cell">Прогресс</TableHead>
              <TableHead className="hidden text-right sm:table-cell">Страниц</TableHead>
              <TableHead className="text-right">Находок</TableHead>
              <TableHead className="hidden text-muted-foreground lg:table-cell">Запущен</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {scans.slice(0, 12).map((s) => {
              const pages = s.stats?.pages_processed ?? 0;
              const total = s.max_pages || 1;
              const pct = Math.min(100, Math.round((pages / total) * 100));
              return (
                <TableRow
                  key={s.id}
                  className="cursor-pointer"
                  onClick={() => nav(`/scan/${s.id}`)}
                >
                  <TableCell>
                    <div className="font-medium">{hostOf(s.url)}</div>
                    <div className="font-mono text-[11px] text-muted-foreground">
                      depth {s.max_depth}
                    </div>
                  </TableCell>
                  <TableCell><StatusBadge status={s.status} /></TableCell>
                  <TableCell className="hidden sm:table-cell">
                    <Progress
                      value={s.status === "completed" ? 100 : pct}
                      className="h-1"
                    />
                  </TableCell>
                  <TableCell className="hidden text-right tabular-nums text-muted-foreground sm:table-cell">
                    {pages} / {s.max_pages}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {s.stats?.total_violations ?? 0}
                  </TableCell>
                  <TableCell className="hidden text-muted-foreground lg:table-cell">{fmtDateShort(s.created_at)}</TableCell>
                </TableRow>
              );
            })}
            {!scans.length && (
              <TableRow>
                <TableCell colSpan={6} className="py-10 text-center text-muted-foreground">
                  Сканирований пока нет — запустите первый выше
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Card>

      {!!stats?.top_findings.length && (
        <>
          <h2 className="mb-3 mt-7 text-[14.5px] font-semibold">Топ повторяющихся находок</h2>
          <Card className="overflow-hidden p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Слово / выражение</TableHead>
                  <TableHead>Тип</TableHead>
                  <TableHead className="text-right">Сайтов</TableHead>
                  <TableHead className="text-right">Всего</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {stats.top_findings.map((f) => (
                  <TableRow key={`${f.normal_form}-${f.violation_type}`}>
                    <TableCell className="font-mono font-semibold">{f.word}</TableCell>
                    <TableCell><SeverityBadge type={f.violation_type} /></TableCell>
                    <TableCell className="text-right tabular-nums text-muted-foreground">{f.scans}</TableCell>
                    <TableCell className="text-right tabular-nums">{fmtNum(f.count)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </>
      )}
    </div>
  );
}
