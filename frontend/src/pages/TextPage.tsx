import { useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "sonner";
import { addException, checkText, checkUrl, errDetail, exportTextCheck, uploadFile, type CheckTextResponse, type TextFinding } from "@/api";
import { LawChips, SeverityBadge, TypeDot, ConfidenceFilter, confidenceThreshold } from "@/components/ui-bits";
import { suggestionFor } from "@/lib/suggestions";
import { cn } from "@/lib/utils";
import { fmtNum } from "@/lib/format";

interface Segment {
  text: string;
  finding?: TextFinding;
}

function buildSegments(text: string, findings: TextFinding[]): Segment[] {
  const sorted = [...findings].sort((a, b) => a.start - b.start);
  const segs: Segment[] = [];
  let pos = 0;
  for (const f of sorted) {
    if (f.start < pos || f.end <= f.start || f.end > text.length) continue;
    if (f.start > pos) segs.push({ text: text.slice(pos, f.start) });
    segs.push({ text: text.slice(f.start, f.end), finding: f });
    pos = f.end;
  }
  if (pos < text.length) segs.push({ text: text.slice(pos) });
  return segs;
}

export default function TextPage() {
  const [params] = useSearchParams();
  const [mode, setMode] = useState<"text" | "url" | "file">(
    params.get("mode") === "url" ? "url" : "text",
  );
  const [text, setText] = useState("");
  const [url, setUrl] = useState(params.get("u") ?? "");
  const [resultText, setResultText] = useState("");
  const [findings, setFindings] = useState<TextFinding[] | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [sourceUrl, setSourceUrl] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [totalTokens, setTotalTokens] = useState(0);
  const [busy, setBusy] = useState(false);
  const [selIdx, setSelIdx] = useState<number | null>(null);
  const [exclBusy, setExclBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState(false);
  const [minConf, setMinConf] = useState("all");
  const fileRef = useRef<HTMLInputElement>(null);

  const markNotViolation = async () => {
    if (!selected) return;
    setExclBusy(true);
    try {
      await addException(selected.normal_form);
      toast.success(`«${selected.normal_form}» — в исключениях, больше не находка`);
    } catch (e: any) {
      toast.error(errDetail(e, "Не удалось добавить исключение"));
    } finally {
      setExclBusy(false);
    }
  };

  const applyResult = (r: CheckTextResponse) => {
    setResultText(r.text || "");
    setFindings(r.findings);
    setNote(r.note ?? null);
    setSourceUrl(r.source_url ?? null);
    setTotalTokens(r.total_tokens);
    setSelIdx(r.findings.length ? 0 : null);
  };

  const doExport = async (format: "xlsx" | "pdf") => {
    if (!viewFindings) return;
    setExportBusy(true);
    try {
      await exportTextCheck({
        source: sourceUrl ?? fileName ?? "Вставленный текст",
        findings: viewFindings,
        total_tokens: totalTokens,
        format,
      });
      toast.success(`Отчёт ${format.toUpperCase()} скачан`);
    } catch (e: any) {
      toast.error(errDetail(e, "Ошибка экспорта"));
    } finally {
      setExportBusy(false);
    }
  };

  const run = async (t?: string) => {
    const value = (t ?? text).trim();
    if (!value) return;
    setBusy(true);
    try {
      const r = await checkText(value);
      setFileName(null);
      applyResult(r);
      if (r.note) toast.info(r.note);
      else if (!r.findings.length) toast.success("Нарушений не найдено");
    } catch (e: any) {
      toast.error(errDetail(e, "Ошибка проверки"));
    } finally {
      setBusy(false);
    }
  };

  const runUrl = async () => {
    const value = url.trim();
    if (!value) return;
    setBusy(true);
    try {
      const r = await checkUrl(value);
      setFileName(null);
      applyResult(r);
      if (r.note) toast.info(r.note);
      else toast.success(`Страница проверена: ${r.findings_count} находок`);
    } catch (e: any) {
      toast.error(errDetail(e, "Не удалось проверить страницу"));
    } finally {
      setBusy(false);
    }
  };

  const onFile = async (f: File | null) => {
    if (!f) return;
    setBusy(true);
    try {
      const r = await uploadFile(f);
      setFileName(f.name);
      applyResult(r);
      toast.success(`Файл проверен: ${r.findings_count} находок`);
    } catch (e: any) {
      toast.error(errDetail(e, "Ошибка файла"));
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  // фильтр по уверенности — применяется к разметке, инспектору и экспорту
  const thr = confidenceThreshold(minConf);
  const viewFindings = useMemo(
    () => (findings && thr ? findings.filter((f) => f.confidence * 100 >= thr) : findings),
    [findings, thr],
  );

  const segments = useMemo(
    () => (resultText && viewFindings ? buildSegments(resultText, viewFindings) : []),
    [resultText, viewFindings],
  );

  // индекс выбранной находки в плоском списке viewFindings
  const selected = selIdx !== null ? viewFindings?.[selIdx] ?? null : null;

  // сгруппированный список для инспектора
  const grouped = useMemo(() => {
    if (!viewFindings) return [];
    const m = new Map<string, { finding: TextFinding; count: number }>();
    for (const f of viewFindings) {
      const k = `${f.normal_form}|${f.violation_type}`;
      const cur = m.get(k);
      if (cur) cur.count += 1;
      else m.set(k, { finding: f, count: 1 });
    }
    return [...m.values()].sort((a, b) => b.count - a.count);
  }, [viewFindings]);

  const badCount = viewFindings?.filter((f) => f.violation_type !== "possible_trademark" && f.violation_type !== "unrecognized_word").length ?? 0;
  const tmCount = viewFindings?.filter((f) => f.violation_type === "possible_trademark").length ?? 0;

  return (
    <div>
      <div className="mb-5">
        <h1 className="text-xl font-semibold tracking-tight">Проверка текста</h1>
        <p className="mt-1 text-[13px] text-muted-foreground">
          Вставьте текст или загрузите файл (.txt, .docx, .pdf) — находки подсветятся прямо в тексте
        </p>
      </div>

      <Card className="mb-3.5 p-5">
        <Tabs value={mode} onValueChange={(v) => setMode(v as "text" | "url" | "file")}>
          <TabsList>
            <TabsTrigger value="text">Текст</TabsTrigger>
            <TabsTrigger value="url">Страница</TabsTrigger>
            <TabsTrigger value="file">Файл</TabsTrigger>
          </TabsList>
        </Tabs>

        {mode === "text" && (
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Вставьте текст для проверки…"
            className="mt-4 min-h-[190px] resize-y border-0 bg-transparent p-0 text-[14px] leading-[1.7] shadow-none focus-visible:ring-0"
          />
        )}
        {mode === "url" && (
          <div className="mt-4">
            <Input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && runUrl()}
              placeholder="https://example.ru/page — одна страница, без обхода сайта"
              className="font-mono text-[13px]"
            />
            <p className="mt-2 text-xs text-muted-foreground">
              Быстрая проверка одной страницы. Для обхода всего сайта — «Скан сайта» на дашборде.
            </p>
          </div>
        )}
        {mode === "file" && (
          <div className="mt-4 rounded-lg border border-dashed border-border p-6 text-center text-[13px] text-muted-foreground">
            Выберите файл .txt, .docx или .pdf — проверим его содержимое.
            <div className="mt-2 text-xs">До {10} МБ.</div>
          </div>
        )}

        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3.5">
          <div className="flex items-center gap-2 text-xs">
            {viewFindings && (
              <>
                {badCount > 0 && <span className="rounded-full border border-bad/40 bg-bad/10 px-2 py-0.5 text-bad">{badCount} иностр.</span>}
                {tmCount > 0 && <span className="rounded-full border border-tm/40 bg-tm/10 px-2 py-0.5 text-tm">{tmCount} возможных ТЗ</span>}
                {viewFindings.length === 0 && !note && <span className="text-ok">чисто</span>}
              </>
            )}
          </div>
          <div className="flex items-center gap-2">
            {mode !== "file" ? (
              <Button
                onClick={mode === "url" ? runUrl : () => run()}
                disabled={busy || (mode === "url" ? !url.trim() : !text.trim())}
              >
                {busy ? "Проверка…" : mode === "url" ? "Проверить страницу" : "Проверить текст"}
              </Button>
            ) : (
              <>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".txt,.docx,.pdf"
                  className="hidden"
                  onChange={(e) => onFile(e.target.files?.[0] ?? null)}
                />
                <Button variant="outline" onClick={() => fileRef.current?.click()} disabled={busy}>
                  Выбрать файл
                </Button>
              </>
            )}
          </div>
        </div>
      </Card>

      {findings !== null && (
        <div className="grid grid-cols-1 items-start gap-3.5 xl:grid-cols-[minmax(0,1fr)_300px]">
          <Card className="p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="text-[13.5px] font-semibold">
                Результат: {viewFindings && viewFindings.length === 0
                  ? "нарушений не найдено"
                  : `${fmtNum(viewFindings?.length ?? 0)} находок в ${fmtNum(viewFindings?.length ? new Set((viewFindings ?? []).map((f) => f.normal_form)).size : 0)} словах`}
                {thr > 0 && findings && findings.length !== (viewFindings?.length ?? 0) && (
                  <span className="ml-2 text-xs font-normal text-muted-foreground">
                    (показано из {fmtNum(findings.length)})
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1.5">
                <ConfidenceFilter
                  value={minConf}
                  onChange={(v) => { setMinConf(v); setSelIdx(findings?.length ? 0 : null); }}
                />
                <Button variant="outline" size="sm" className="h-7 px-2.5 text-xs" disabled={exportBusy} onClick={() => doExport("pdf")}>
                  PDF
                </Button>
                <Button variant="outline" size="sm" className="h-7 px-2.5 text-xs" disabled={exportBusy} onClick={() => doExport("xlsx")}>
                  XLSX
                </Button>
              </div>
            </div>
            {sourceUrl && (
              <div className="mb-2 truncate font-mono text-[11.5px] text-muted-foreground">
                источник: {sourceUrl}
              </div>
            )}
            {!viewFindings?.length ? (
              <p className={cn("text-sm", note ? "text-muted-foreground" : "text-ok")}>
                {note ?? "Текст соответствует требованиям — иностранных слов без кириллического сопровождения не обнаружено."}
              </p>
            ) : (
              <div className="text-[14.5px] leading-[1.85]">
                {segments.map((seg, i) =>
                  seg.finding ? (
                    <mark
                      key={i}
                      data-idx={viewFindings.indexOf(seg.finding)}
                      onClick={() => setSelIdx(viewFindings.indexOf(seg.finding!))}
                      className={cn(
                        "cursor-pointer rounded-[3px] border-b-2 bg-transparent px-px text-inherit transition-colors",
                        seg.finding.violation_type === "possible_trademark" || seg.finding.violation_type === "unrecognized_word"
                          ? "border-tm hover:bg-tm/10"
                          : "border-bad hover:bg-bad/10",
                        selected === seg.finding && "bg-bad/15 outline outline-1 outline-bad",
                        selected === seg.finding && (seg.finding.violation_type === "possible_trademark" || seg.finding.violation_type === "unrecognized_word") && "bg-tm/15 outline-tm",
                      )}
                    >
                      {seg.text}
                    </mark>
                  ) : (
                    <span key={i}>{seg.text}</span>
                  ),
                )}
              </div>
            )}
          </Card>

          {/* Инспектор */}
          <div className="xl:sticky xl:top-[66px]">
            <Card className="p-4">
              {selected ? (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[15px] font-semibold">{selected.word}</span>
                    <SeverityBadge type={selected.violation_type} />
                  </div>
                  <div className="mt-0.5 text-xs text-muted-foreground">
                    норм. форма: <span className="font-mono">{selected.normal_form}</span>
                  </div>
                  {(selected.violation_type === "foreign_word" || selected.violation_type === "cyrillic_loanspelling") &&
                    suggestionFor(selected.normal_form) && (
                    <div className="mt-1 text-xs text-muted-foreground">
                      возможная замена: <b className="text-foreground">{suggestionFor(selected.normal_form)}</b>
                    </div>
                  )}
                  <div className="my-2.5 space-y-1 border-y border-dashed border-border py-1 text-xs">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">уверенность</span>
                      <b className="font-medium text-foreground">{Math.round(selected.confidence * 100)}%</b>
                    </div>
                  </div>
                  <div className="mb-1 text-xs text-muted-foreground">правовое основание</div>
                  <LawChips normRef={selected.norm_ref} />
                  <div className="mt-3 rounded-md bg-muted p-2.5 text-[12.5px] leading-relaxed text-muted-foreground">
                    «{selected.context}»
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-3 w-full text-xs"
                    disabled={exclBusy}
                    onClick={markNotViolation}
                  >
                    {exclBusy ? "Добавление…" : "Не нарушение — в исключения"}
                  </Button>
                </>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Кликните по подсвеченному слову в тексте, чтобы увидеть разбор.
                </p>
              )}

              {grouped.length > 1 && (
                <div className="mt-3.5 border-t border-border pt-2">
                  {grouped.map((g) => {
                    const idx = viewFindings?.indexOf(g.finding) ?? -1;
                    return (
                      <button
                        key={`${g.finding.normal_form}|${g.finding.violation_type}`}
                        onClick={() => setSelIdx(idx)}
                        className={cn(
                          "flex w-full items-center gap-2 border-b border-border py-2 text-left text-[12.5px] last:border-0",
                          "hover:text-primary",
                          selIdx === idx && "text-primary",
                        )}
                      >
                        <TypeDot type={g.finding.violation_type} />
                        <span className="font-mono font-medium">{g.finding.word}</span>
                        <span className="ml-auto text-[11.5px] text-muted-foreground">×{g.count}</span>
                      </button>
                    );
                  })}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
