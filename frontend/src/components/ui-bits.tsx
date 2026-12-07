import { Badge } from "@/components/ui/badge";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

// --- Статусы сканов ----------------------------------------------------------
export const SCAN_STATUS: Record<string, { label: string; cls: string; dot: string }> = {
  queued:           { label: "в очереди",      cls: "border-border text-muted-foreground",            dot: "bg-muted-foreground" },
  running:          { label: "сканируется",    cls: "border-warn/40 bg-warn/10 text-warn",            dot: "bg-warn animate-pulse" },
  pause_requested:  { label: "ставится на паузу", cls: "border-warn/40 bg-warn/10 text-warn",         dot: "bg-warn animate-pulse" },
  stop_requested:   { label: "останавливается", cls: "border-warn/40 bg-warn/10 text-warn",            dot: "bg-warn animate-pulse" },
  paused:           { label: "на паузе",       cls: "border-warn/40 bg-warn/10 text-warn",            dot: "bg-warn" },
  completed:        { label: "завершён",       cls: "border-ok/40 bg-ok/10 text-ok",                  dot: "bg-ok" },
  stopped:          { label: "остановлен",     cls: "border-border text-muted-foreground",            dot: "bg-muted-foreground" },
  failed:           { label: "ошибка",         cls: "border-bad/40 bg-bad/10 text-bad",               dot: "bg-bad" },
};

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  const s = SCAN_STATUS[status] ?? { label: status, cls: "", dot: "bg-muted-foreground" };
  return (
    <Badge variant="outline" className={cn("gap-1.5 font-medium", s.cls, className)}>
      <span className={cn("size-1.5 rounded-full", s.dot)} />
      {s.label}
    </Badge>
  );
}

export const ACTIVE_STATUSES = ["queued", "running", "paused", "pause_requested", "stop_requested"];

// --- Типы нарушений ----------------------------------------------------------
export const VIOLATION_TYPE: Record<string, { label: string; cls: string; dot: string }> = {
  foreign_word:          { label: "иностр. слово",    cls: "border-bad/40 bg-bad/10 text-bad",   dot: "bg-bad" },
  cyrillic_loanspelling: { label: "кирилл. англицизм", cls: "border-bad/40 bg-bad/10 text-bad",   dot: "bg-bad" },
  unrecognized_word:     { label: "не распознано",     cls: "border-border text-muted-foreground", dot: "bg-muted-foreground" },
  possible_trademark:    { label: "возможный ТЗ",      cls: "border-tm/40 bg-tm/10 text-tm",       dot: "bg-tm" },
  foreign_phrase:        { label: "иностр. выражение", cls: "border-bad/40 bg-bad/10 text-bad",   dot: "bg-bad" },
};

export function SeverityBadge({ type, className }: { type: string; className?: string }) {
  const t = VIOLATION_TYPE[type] ?? { label: type, cls: "", dot: "bg-muted-foreground" };
  return (
    <Badge variant="outline" className={cn("gap-1.5 font-medium", t.cls, className)}>
      <span className={cn("size-1.5 rounded-full", t.dot)} />
      {t.label}
    </Badge>
  );
}

export function TypeDot({ type, className }: { type: string; className?: string }) {
  const t = VIOLATION_TYPE[type];
  return <span className={cn("size-2 shrink-0 rounded-full", t?.dot ?? "bg-muted-foreground", className)} />;
}

// --- Правовые основания -------------------------------------------------------
export function LawChips({ normRef }: { normRef?: string | null }) {
  if (!normRef) return null;
  const parts = normRef.split(";").map((s) => s.trim()).filter(Boolean);
  return (
    <div className="flex flex-wrap gap-1.5">
      {parts.map((p) => (
        <span key={p} className="rounded border border-primary/30 bg-primary/10 px-1.5 py-0.5 font-mono text-[11px] text-primary">
          {p}
        </span>
      ))}
    </div>
  );
}

// --- Уверенность --------------------------------------------------------------
export function ConfidenceMeter({ value, className }: { value: number; className?: string }) {
  const pct = Math.round(value * 100);
  const color = pct >= 60 ? "bg-ok" : pct >= 40 ? "bg-warn" : "bg-muted-foreground";
  return (
    <span className={cn("inline-flex items-center gap-2 text-xs text-muted-foreground", className)}>
      <span className="h-1 w-14 overflow-hidden rounded-full bg-muted">
        <span className={cn("block h-full rounded-full", color)} style={{ width: `${pct}%` }} />
      </span>
      {pct}%
    </span>
  );
}

// --- Фильтр по уверенности ---------------------------------------------------
export function ConfidenceFilter({
  value, onChange,
}: { value: string; onChange: (v: string) => void }) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger size="sm" className="h-8 w-[132px] text-xs">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="all">все находки</SelectItem>
        <SelectItem value="60">уверенность ≥ 60%</SelectItem>
        <SelectItem value="40">уверенность ≥ 40%</SelectItem>
      </SelectContent>
    </Select>
  );
}

export function confidenceThreshold(v: string): number {
  return v === "all" ? 0 : parseInt(v, 10);
}

// --- Страница -----------------------------------------------------------------
export function PageHeader({ title, sub, children }: { title: string; sub?: string; children?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {sub && <p className="mt-1 text-[13px] text-muted-foreground">{sub}</p>}
      </div>
      {children && <div className="flex shrink-0 items-center gap-2">{children}</div>}
    </div>
  );
}

// --- Пустое состояние ---------------------------------------------------------
export function EmptyState({ icon, title, hint }: { icon?: React.ReactNode; title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-12 text-center">
      {icon}
      <div className="text-sm font-medium text-muted-foreground">{title}</div>
      {hint && <div className="text-xs text-muted-foreground/70">{hint}</div>}
    </div>
  );
}
