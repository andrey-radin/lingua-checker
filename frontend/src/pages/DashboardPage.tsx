import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ChevronDown } from "lucide-react";
import CheckModes from "@/components/CheckModes";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { getStats, listScans, startScan, errDetail, type RenderMode, type Scan, type Stats } from "@/api";
import { RenderModeSelect, SeverityBadge, StatusBadge } from "@/components/ui-bits";
import { ACTIVE_STATUSES, renderModes, reportStatus } from "@/lib/checks";
import { fmtDateShort, fmtNum, hostOf } from "@/lib/format";

const intervals = [
  ["none", "Без повтора"], ["24", "Каждый день"], ["168", "Каждую неделю"], ["720", "Каждые 30 дней"],
];

function SiteForm() {
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState("50");
  const [repeat, setRepeat] = useState("none");
  const [mode, setMode] = useState<RenderMode>("standard");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const address = /^https?:\/\//i.test(url.trim()) ? url.trim() : `https://${url.trim()}`;
    try {
      const parsed = new URL(address);
      if (!parsed.hostname.includes(".") || address.length > 2048 || /\s/.test(address)) throw new Error();
    } catch {
      setError("Проверьте адрес сайта. Например, example.ru или https://example.ru/catalog.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      const scan = await startScan(address, Number(maxPages), 2, repeat === "none" ? undefined : Number(repeat), mode);
      navigate(`/scan/${scan.id}`);
    } catch (e) {
      setError(errDetail(e, "Не удалось запустить проверку. Убедитесь, что сервер работает, и попробуйте ещё раз."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="new-check">
      <CheckModes mode="site" url={url} />
      <form onSubmit={submit}>
        <label htmlFor="site" className="font-medium">Адрес сайта</label>
        <div className="mt-2 flex flex-col gap-3 sm:flex-row">
          <Input id="site" required inputMode="url" autoComplete="url" placeholder="example.ru" value={url}
            onChange={e => { setUrl(e.target.value); setError(""); }} className="h-12 md:text-base"
            aria-describedby={error ? "site-error" : undefined} />
          <Button size="lg" disabled={busy}>{busy ? "Запускаем…" : "Проверить сайт"}</Button>
        </div>
        {error && <p id="site-error" role="alert" className="mt-2 text-sm text-destructive">{error}</p>}
        <details className="group mt-1">
          <summary className="flex w-fit list-none flex-wrap items-center gap-2 py-3 text-sm text-muted-foreground hover:text-primary">
            <ChevronDown className="size-4 group-open:rotate-180" aria-hidden="true" />
            Параметры проверки
            <span className="group-open:hidden">· {renderModes[mode]} · до {maxPages} стр. · {intervals.find(([id]) => id === repeat)?.[1].toLowerCase()}</span>
          </summary>
          <fieldset className="flex min-w-0 flex-wrap gap-4 rounded-lg bg-muted p-4">
            <RenderModeSelect value={mode} onChange={setMode} />
            <label className="flex flex-col gap-1 text-sm">Лимит страниц от 1 до 500
              <Input type="number" min={1} max={500} required value={maxPages} className="bg-background"
                onInvalid={e => { const panel = e.currentTarget.closest("details"); if (panel) panel.open = true; }}
                onChange={e => setMaxPages(e.target.value)} />
            </label>
            <div className="flex flex-col gap-1 text-sm">
              <label htmlFor="repeat">Повторять проверку</label>
              <Select value={repeat} onValueChange={setRepeat}>
                <SelectTrigger id="repeat" className="w-48 bg-background"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  {intervals.map(([id, label]) => <SelectItem key={id} value={id}>{label}</SelectItem>)}
                </SelectGroup></SelectContent>
              </Select>
            </div>
          </fieldset>
        </details>
      </form>
    </section>
  );
}

function History({ scans }: { scans: Scan[] }) {
  const [limit, setLimit] = useState(12);
  if (!scans.length) return <p className="text-muted-foreground">Здесь появится отчёт после запуска первой проверки сайта.</p>;
  return (
    <>
      <Table aria-label="Последние проверки сайтов" className="table-fixed">
        <TableHeader className="bg-muted text-muted-foreground">
          <TableRow>
            <TableHead>Сайт</TableHead>
            <TableHead className="hidden w-40 md:table-cell">Начало</TableHead>
            <TableHead className="w-32 sm:w-44">Статус</TableHead>
            <TableHead className="hidden w-28 text-right sm:table-cell">Страниц</TableHead>
            <TableHead className="w-28 text-right max-sm:hidden">Замечаний</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {scans.slice(0, limit).map(s => {
            const pages = s.stats?.pages_processed;
            const status = reportStatus(s);
            const count = s.stats?.total_violations == null || (status === "failed" && !s.stats.total_violations) ? "—" : fmtNum(s.stats.total_violations);
            return (
              <TableRow key={s.id} className="relative focus-within:bg-accent">
                <TableCell className="py-3 whitespace-normal">
                  <Link to={`/scan/${s.id}`} title={s.url} className="block truncate text-base font-medium text-primary after:absolute after:inset-0 hover:underline">
                    {hostOf(s.url)}<span className="sr-only">, {fmtDateShort(s.created_at)}</span>
                  </Link>
                  <span className="text-muted-foreground md:hidden">{fmtDateShort(s.created_at)}</span>
                </TableCell>
                <TableCell className="hidden text-muted-foreground md:table-cell">{fmtDateShort(s.created_at)}</TableCell>
                <TableCell className="whitespace-normal">
                  <StatusBadge status={status} />
                  {status === "running" && pages != null && <Progress aria-label="Доля обработанных страниц от лимита" value={Math.min(100, pages * 100 / s.max_pages)} className="mt-1 h-1" />}
                  <span className="block text-muted-foreground sm:hidden">Замечаний {count}</span>
                </TableCell>
                <TableCell className="hidden text-right sm:table-cell">{pages == null ? "—" : fmtNum(pages)}</TableCell>
                <TableCell className="text-right max-sm:hidden">{count}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      {limit < scans.length && <Button variant="link" onClick={() => setLimit(limit + 12)}>Показать ещё</Button>}
    </>
  );
}

function Statistics() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    getStats().then(setStats).catch(() => setFailed(true));
  }, []);
  if (failed) return <p role="alert">Не удалось загрузить сводку. Откройте её ещё раз.</p>;
  if (!stats) return <p role="status">Загружаем сводку…</p>;
  return (
    <>
      <p className="my-3 text-muted-foreground">
        Проверок {fmtNum(stats.scans_total)} · В работе {fmtNum(stats.scans_active)} · Страниц {fmtNum(stats.pages_total)} · Замечаний {fmtNum(stats.violations_total)}
      </p>
      {stats.top_findings.length > 0 && (
        <Table aria-label="Частые замечания">
          <TableHeader><TableRow>
            <TableHead>Слово или выражение</TableHead><TableHead>Тип</TableHead>
            <TableHead className="text-right">Проверок</TableHead><TableHead className="text-right">Упоминаний</TableHead>
          </TableRow></TableHeader>
          <TableBody>{stats.top_findings.map(f => (
            <TableRow key={`${f.word}-${f.violation_type}-${f.normal_form}`}>
              <TableCell className="whitespace-normal wrap-anywhere">{f.word}</TableCell>
              <TableCell><SeverityBadge type={f.violation_type} /></TableCell>
              <TableCell className="text-right">{fmtNum(f.scans)}</TableCell>
              <TableCell className="text-right">{fmtNum(f.count)}</TableCell>
            </TableRow>
          ))}</TableBody>
        </Table>
      )}
    </>
  );
}

export default function DashboardPage() {
  const [scans, setScans] = useState<Scan[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [summary, setSummary] = useState(false);
  useEffect(() => {
    let active = true;
    let timer: number;
    async function refresh() {
      let delay = 10000;
      try {
        const data = await listScans();
        if (!active) return;
        setScans(data);
        setFailed(false);
        if (data.some(s => ACTIVE_STATUSES.includes(s.status))) delay = 3000;
      } catch {
        if (active) setFailed(true);
      }
      if (active) timer = window.setTimeout(refresh, delay);
    }
    refresh();
    return () => { active = false; clearTimeout(timer); };
  }, []);
  return (
    <div className="mx-auto max-w-4xl">
      <SiteForm />
      <h2 className="mt-10 mb-4 text-xl font-semibold tracking-tight">Последние проверки сайтов</h2>
      {failed && <p role="alert" className="mb-3 text-destructive">Не удалось обновить историю. Через несколько секунд попробуем снова.</p>}
      {scans ? <History scans={scans} /> : !failed && <p role="status">Загружаем историю…</p>}
      {!!scans?.length && (
        <details className="mt-5" onToggle={e => setSummary(e.currentTarget.open)}>
          <summary className="w-fit py-2 font-medium text-primary">Сводка по всем проверкам сайтов</summary>
          {summary && <Statistics />}
        </details>
      )}
    </div>
  );
}
