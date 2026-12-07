import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { toast } from "sonner";
import {
  addException, deleteScan, exportScanUrl, getScan, getScanDiff, listScans,
  openScanStream, pauseScan, resumeScan, scanGrouped, scanViolations, stopScan,
  unscheduleScan,
  type Scan, type ScanDetail, type ScanDiff, type ScanGroupedItem,
  type Violation, errDetail,
} from "@/api";
import {
  ACTIVE_STATUSES, ConfidenceFilter, ConfidenceMeter, LawChips,
  SeverityBadge, StatusBadge, TypeDot, confidenceThreshold,
} from "@/components/ui-bits";
import { suggestionFor } from "@/lib/suggestions";
import { cn } from "@/lib/utils";
import { fmtDate, fmtDateShort, fmtNum, hostOf } from "@/lib/format";

export default function ScanPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const [scan, setScan] = useState<ScanDetail | null>(null);
  const [grouped, setGrouped] = useState<ScanGroupedItem[]>([]);
  const [violations, setViolations] = useState<Violation[]>([]);
  const [sel, setSel] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [diffOpen, setDiffOpen] = useState(false);
  const [candidates, setCandidates] = useState<Scan[]>([]);
  const [baselineId, setBaselineId] = useState("");
  const [diff, setDiff] = useState<ScanDiff | null>(null);
  const [diffBusy, setDiffBusy] = useState(false);
  const [minConf, setMinConf] = useState("all");

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const s = await getScan(id);
      setScan(s);
      const done = ["completed", "stopped", "paused", "failed"].includes(s.status);
      if (done) {
        const [g, v] = await Promise.all([scanGrouped(id), scanViolations(id)]);
        setGrouped(g);
        setViolations(v);
      }
    } catch { /* ignore */ }
  }, [id]);

  useEffect(() => {
    load();
    if (!id) return;
    const es = openScanStream(id, (e) => {
      setScan((prev) => (prev ? { ...prev, ...e } : prev));
      if (["completed", "failed", "stopped", "paused"].includes(e.status)) {
        es.close();
        load();
      }
    });
    return () => es.close();
  }, [id, load]);

  const thr = confidenceThreshold(minConf);
  const visibleGrouped = useMemo(
    () => (thr ? grouped.filter((g) => g.confidence * 100 >= thr) : grouped),
    [grouped, thr],
  );

  const selected = useMemo(
    () => visibleGrouped.find((g) => `${g.normal_form}|${g.violation_type}` === sel) ?? visibleGrouped[0] ?? null,
    [visibleGrouped, sel],
  );
  useEffect(() => {
    if (!sel && grouped.length) setSel(`${grouped[0].normal_form}|${grouped[0].violation_type}`);
  }, [grouped, sel]);

  const occurrences = useMemo(
    () =>
      violations
        .filter((v) => v.normal_form === selected?.normal_form && v.violation_type === selected?.violation_type)
        .slice(0, 50),
    [violations, selected],
  );

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      await load();
    } catch (e: any) {
      toast.error(errDetail(e, "Ошибка"));
    } finally {
      setBusy(false);
    }
  };

  const markNotViolation = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      await addException(selected.normal_form);
      toast.success(`«${selected.normal_form}» — в исключениях`);
    } catch (e: any) {
      toast.error(errDetail(e, "Не удалось добавить исключение"));
    } finally {
      setBusy(false);
    }
  };

  const openDiff = async () => {
    try {
      const all = await listScans();
      const others = all
        .filter((s) => s.id !== id && s.status === "completed")
        .sort((a, b) => {
          // тот же URL — первым: типичный сценарий «перепроверка после правок»
          const same = Number(b.url === scan?.url) - Number(a.url === scan?.url);
          return same || b.created_at.localeCompare(a.created_at);
        });
      setCandidates(others);
      setBaselineId(others[0]?.id ?? "");
      setDiff(null);
      setDiffOpen(true);
    } catch (e: any) {
      toast.error(errDetail(e, "Не удалось загрузить список сканов"));
    }
  };

  const runDiff = async () => {
    if (!id || !baselineId) return;
    setDiffBusy(true);
    try {
      setDiff(await getScanDiff(id, baselineId));
    } catch (e: any) {
      toast.error(errDetail(e, "Ошибка сравнения"));
    } finally {
      setDiffBusy(false);
    }
  };

  if (!scan) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-96" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  const active = ACTIVE_STATUSES.includes(scan.status);
  const pagesDone = scan.stats?.pages_processed ?? 0;
  const totalViol = scan.stats?.total_violations ?? 0;

  return (
    <div>
      {/* Шапка отчёта */}
      <div className="mb-2 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="truncate font-mono text-[21px] font-semibold tracking-tight">{scan.url}</h1>
          <p className="mt-1 text-[12.5px] text-muted-foreground">
            запущен {fmtDate(scan.created_at)} · depth {scan.max_depth} · до {scan.max_pages} страниц
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {scan.status === "running" && (
            <Button variant="outline" disabled={busy} onClick={() => act(() => pauseScan(id!))}>Пауза</Button>
          )}
          {scan.status === "paused" && (
            <Button disabled={busy} onClick={() => act(() => resumeScan(id!))}>Продолжить</Button>
          )}
          {active && scan.status !== "paused" && (
            <Button variant="outline" disabled={busy} onClick={() => act(() => stopScan(id!))}>Стоп</Button>
          )}
          {scan.status === "paused" && (
            <Button variant="outline" disabled={busy} onClick={() => act(() => stopScan(id!))}>Стоп</Button>
          )}
          {grouped.length > 0 && (
            <>
              <Button variant="outline" asChild>
                <a href={exportScanUrl(id!, "xlsx")}>XLSX</a>
              </Button>
              <Button variant="outline" asChild>
                <a href={exportScanUrl(id!, "pdf")}>PDF</a>
              </Button>
            </>
          )}
          {!active && (
            <Button variant="outline" onClick={openDiff}>Сравнить</Button>
          )}
          <Button
            variant="outline"
            className="text-bad hover:text-bad"
            onClick={async () => {
              if (!confirm("Удалить сканирование и все его данные?")) return;
              await deleteScan(id!);
              nav("/");
            }}
          >
            Удалить
          </Button>
        </div>
      </div>

      {/* Мета-чипы */}
      <div className="mb-5 mt-3 flex flex-wrap gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground">
          <StatusBadge status={scan.status} className="border-0 bg-transparent px-0" />
        </span>
        <span className="rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground">
          страниц: <b className="font-semibold text-foreground tabular-nums">{pagesDone} / {scan.max_pages}</b>
        </span>
        <span className="rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground">
          слов: <b className="font-semibold text-foreground tabular-nums">{fmtNum(Math.round((scan.stats?.chars_analyzed ?? 0) / 6) || 0)}</b>
        </span>
        <span className="rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground">
          находок: <b className="font-semibold text-bad tabular-nums">{totalViol}</b>
        </span>
        {scan.stats?.rescan_hours ? (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-primary/30 bg-primary/10 px-2.5 py-1 text-xs text-primary">
            автопроверка: каждые {scan.stats.rescan_hours} ч
            <button
              className="text-primary/60 hover:text-primary"
              title="Отключить автопроверку"
              onClick={() => act(async () => {
                await unscheduleScan(id!);
                toast.success("Автопроверка отключена");
              })}
            >
              ✕
            </button>
          </span>
        ) : null}
        {scan.stats?.last_url && active && (
          <span className="max-w-[420px] truncate rounded-full border border-border bg-card px-2.5 py-1 font-mono text-[11px] text-muted-foreground">
            {scan.stats.last_url}
          </span>
        )}
      </div>

      {scan.stats?.error && (
        <Card className="mb-4 border-bad/30 bg-bad/5 p-3.5 text-[13px] text-bad">
          {scan.stats.error}
        </Card>
      )}

      {active && (
        <Card className="mb-4 p-3.5">
          <div className="mb-1.5 flex justify-between text-xs text-muted-foreground">
            <span>идёт сканирование…</span>
            <span className="tabular-nums">{pagesDone} / {scan.max_pages} стр.</span>
          </div>
          <Progress value={Math.min(100, (pagesDone / Math.max(1, scan.max_pages)) * 100)} className="h-1.5" />
        </Card>
      )}

      {/* Master-detail */}
      {grouped.length > 0 ? (
        <div>
          <div className="mb-3 flex items-center justify-between gap-2">
            <div className="text-xs text-muted-foreground">
              {thr ? `показано ${visibleGrouped.length} из ${grouped.length}` : `${grouped.length} групп находок`}
            </div>
            <ConfidenceFilter value={minConf} onChange={setMinConf} />
          </div>
        <div className="grid grid-cols-1 items-start gap-3.5 xl:grid-cols-[340px_minmax(0,1fr)]">
          <Card className="overflow-hidden p-0">
            <div className="max-h-[50vh] overflow-y-auto xl:max-h-[70vh]">
              {visibleGrouped.map((g) => {
                const key = `${g.normal_form}|${g.violation_type}`;
                const isSel = key === `${selected?.normal_form}|${selected?.violation_type}`;
                return (
                  <button
                    key={key}
                    onClick={() => setSel(key)}
                    className={cn(
                      "flex w-full items-center gap-2.5 border-b border-border px-4 py-2.5 text-left transition-colors last:border-0",
                      "hover:bg-accent",
                      isSel && "bg-primary/10 shadow-[inset_2px_0_0_var(--primary)]",
                    )}
                  >
                    <TypeDot type={g.violation_type} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[13.5px] font-semibold">{g.word}</span>
                      {g.normal_form !== g.word && (
                        <span className="font-mono text-[11px] text-muted-foreground">{g.normal_form}</span>
                      )}
                    </span>
                    <span className="text-xs tabular-nums text-muted-foreground">×{g.count}</span>
                  </button>
                );
              })}
              {!visibleGrouped.length && (
                <div className="p-6 text-center text-xs text-muted-foreground">
                  Нет находок с такой уверенностью
                </div>
              )}
            </div>
          </Card>

          {selected && (
            <Card className="p-5">
              <div className="mb-1 flex flex-wrap items-baseline gap-2.5">
                <span className="text-[17px] font-semibold">{selected.word}</span>
                {selected.normal_form !== selected.word && (
                  <span className="font-mono text-xs text-muted-foreground">норм. форма: {selected.normal_form}</span>
                )}
                <SeverityBadge type={selected.violation_type} />
                <ConfidenceMeter value={selected.confidence} />
              </div>
              <div className="mb-3.5 text-xs text-muted-foreground">
                найдено на {selected.page_count} стр. · {selected.count} вхождений
              </div>
              {(selected.violation_type === "foreign_word" || selected.violation_type === "cyrillic_loanspelling") &&
                suggestionFor(selected.normal_form) && (
                <div className="mb-3 text-xs text-muted-foreground">
                  возможная замена: <b className="text-foreground">{suggestionFor(selected.normal_form)}</b>
                </div>
              )}
              <div className="mb-4">
                <LawChips normRef={selected.norm_ref} />
              </div>
              <Button
                variant="outline"
                size="sm"
                className="mb-4 text-xs"
                disabled={busy}
                onClick={markNotViolation}
              >
                Не нарушение — в исключения
              </Button>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-[160px] sm:w-[200px]">Страница</TableHead>
                    <TableHead>Контекст</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {occurrences.map((v) => (
                    <TableRow key={v.id}>
                      <TableCell className="max-w-[140px] truncate font-mono text-[11px] text-muted-foreground sm:max-w-[200px]">
                        {v.page_url || "—"}
                      </TableCell>
                      <TableCell className="max-w-[280px] sm:max-w-[520px]">
                        <ContextWithMark context={v.context} word={v.word} />
                      </TableCell>
                    </TableRow>
                  ))}
                  {!occurrences.length && (
                    <TableRow>
                      <TableCell colSpan={2} className="py-6 text-center text-muted-foreground">
                        Вхождения не загружены
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
              {selected.count > occurrences.length && (
                <div className="mt-2.5 text-xs text-muted-foreground">
                  показано {occurrences.length} из {selected.count}
                </div>
              )}
            </Card>
          )}
        </div>
        </div>
      ) : !active ? (
        <Card>
          <div className="py-10 text-center text-sm text-muted-foreground">
            {totalViol === 0 ? "Нарушений не найдено" : "Загрузка находок…"}
          </div>
        </Card>
      ) : null}

      {/* Страницы */}
      {scan.pages.length > 0 && (
        <>
          <h2 className="mb-3 mt-7 text-[14.5px] font-semibold">
            Обработанные страницы <span className="font-normal text-muted-foreground">({scan.pages.length})</span>
          </h2>
          <Card className="max-h-[420px] overflow-auto p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>URL</TableHead>
                  <TableHead>Глубина</TableHead>
                  <TableHead>Статус</TableHead>
                  <TableHead className="text-right">Находок</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {scan.pages.map((p) => (
                  <TableRow key={p.id}>
                    <TableCell className="max-w-[460px] truncate font-mono text-[11.5px]">{p.url}</TableCell>
                    <TableCell className="text-muted-foreground">{p.depth}</TableCell>
                    <TableCell className="text-muted-foreground">{p.status}</TableCell>
                    <TableCell className="text-right tabular-nums">
                      {p.violations_count || "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </>
      )}

      {/* Diff с другим сканом */}
      <Dialog open={diffOpen} onOpenChange={setDiffOpen}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>Сравнение сканирований</DialogTitle>
          </DialogHeader>
          <div className="flex items-center gap-2">
            <Select value={baselineId} onValueChange={setBaselineId}>
              <SelectTrigger className="flex-1">
                <SelectValue placeholder="Выберите базовый скан" />
              </SelectTrigger>
              <SelectContent>
                {candidates.map((s) => (
                  <SelectItem key={s.id} value={s.id}>
                    {hostOf(s.url)} · {fmtDateShort(s.created_at)} · {s.stats?.total_violations ?? 0} находок
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button onClick={runDiff} disabled={diffBusy || !baselineId}>
              {diffBusy ? "Сравнение…" : "Сравнить"}
            </Button>
          </div>
          {!candidates.length && (
            <p className="py-4 text-center text-sm text-muted-foreground">
              Нет других завершённых сканирований для сравнения
            </p>
          )}
          {diff && (
            <div className="mt-2">
              <div className="mb-3 flex flex-wrap gap-2 text-xs">
                <span className="rounded-full border border-bad/40 bg-bad/10 px-2.5 py-1 text-bad">
                  новых: {diff.new_count}
                </span>
                <span className="rounded-full border border-ok/40 bg-ok/10 px-2.5 py-1 text-ok">
                  исправлено: {diff.fixed_count}
                </span>
                <span className="rounded-full border border-border px-2.5 py-1 text-muted-foreground">
                  без изменений: {diff.common_count}
                </span>
              </div>
              <div className="max-h-[50vh] overflow-auto rounded-md border border-border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Слово</TableHead>
                      <TableHead>Тип</TableHead>
                      <TableHead className="text-right">Было</TableHead>
                      <TableHead className="text-right">Стало</TableHead>
                      <TableHead>Статус</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {!diff.items.length && (
                      <TableRow>
                        <TableCell colSpan={5} className="py-6 text-center text-muted-foreground">
                          Различий нет — наборы находок совпадают
                        </TableCell>
                      </TableRow>
                    )}
                    {diff.items.map((it) => (
                      <TableRow key={`${it.normal_form}|${it.violation_type}`}>
                        <TableCell>
                          <div className="font-medium">{it.word}</div>
                          {it.normal_form !== it.word && (
                            <div className="font-mono text-[11px] text-muted-foreground">{it.normal_form}</div>
                          )}
                        </TableCell>
                        <TableCell><SeverityBadge type={it.violation_type} /></TableCell>
                        <TableCell className="text-right tabular-nums text-muted-foreground">
                          {it.count_baseline || "—"}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {it.count_current || "—"}
                        </TableCell>
                        <TableCell>
                          <DiffBadge status={it.status} />
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

const DIFF_BADGE: Record<string, { label: string; cls: string }> = {
  new:     { label: "новое",           cls: "border-bad/40 bg-bad/10 text-bad" },
  fixed:   { label: "исправлено",      cls: "border-ok/40 bg-ok/10 text-ok" },
  common:  { label: "без изменений",   cls: "border-border text-muted-foreground" },
};

function DiffBadge({ status }: { status: string }) {
  const s = DIFF_BADGE[status] ?? DIFF_BADGE.common;
  return (
    <span className={cn("inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium", s.cls)}>
      {s.label}
    </span>
  );
}

function ContextWithMark({ context, word }: { context: string; word: string }) {
  const idx = context.toLowerCase().indexOf(word.toLowerCase());
  if (idx < 0) return <span className="line-clamp-2 text-[13px] text-muted-foreground">{context}</span>;
  return (
    <span className="line-clamp-2 text-[13px] text-muted-foreground">
      {context.slice(0, idx)}
      <mark className="rounded bg-bad/15 px-0.5 font-semibold text-bad">{context.slice(idx, idx + word.length)}</mark>
      {context.slice(idx + word.length)}
    </span>
  );
}
