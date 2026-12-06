import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  BookOpen, Database, FileSearch, LayoutDashboard, ListChecks, Menu, ShieldCheck,
} from "lucide-react";
import { listDictionaries, type DictionariesResponse } from "@/api";
import { cn } from "@/lib/utils";
import { fmtNum } from "@/lib/format";

const NAV_WORK = [
  { to: "/", label: "Дашборд", icon: LayoutDashboard, end: true },
  { to: "/text", label: "Текст и файлы", icon: FileSearch },
];
const NAV_REFS = [
  { to: "/dictionaries", label: "Словари", icon: BookOpen },
  { to: "/exceptions", label: "Исключения", icon: ListChecks },
  { to: "/trademarks", label: "Товарные знаки", icon: ShieldCheck },
];

const CRUMBS: [RegExp, string][] = [
  [/^\/$/, "Дашборд"],
  [/^\/scan\//, "Скан сайта"],
  [/^\/text/, "Текст и файлы"],
  [/^\/dictionaries/, "Словари"],
  [/^\/exceptions/, "Исключения"],
  [/^\/trademarks/, "Товарные знаки"],
];

function NavSection({ title, items }: { title: string; items: typeof NAV_WORK }) {
  return (
    <>
      <div className="px-2.5 pb-1 pt-4 text-[10.5px] font-medium uppercase tracking-wider text-muted-foreground/70">
        {title}
      </div>
      <div className="flex flex-col gap-0.5">
        {items.map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={"end" in n ? n.end : undefined}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13.5px] font-medium text-muted-foreground transition-colors",
                "hover:bg-accent hover:text-foreground",
                isActive && "bg-primary/10 text-primary hover:bg-primary/10 hover:text-primary",
              )
            }
          >
            <n.icon className="size-4 opacity-80" />
            {n.label}
          </NavLink>
        ))}
      </div>
    </>
  );
}

export default function AppShell() {
  const { pathname } = useLocation();
  const [dicts, setDicts] = useState<DictionariesResponse | null>(null);
  const [navOpen, setNavOpen] = useState(false);

  useEffect(() => {
    listDictionaries().then(setDicts).catch(() => {});
  }, []);

  useEffect(() => {
    setNavOpen(false);
  }, [pathname]);

  const crumb = CRUMBS.find(([re]) => re.test(pathname))?.[1] ?? "";

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Backdrop для мобильного drawer */}
      {navOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/50 md:hidden"
          onClick={() => setNavOpen(false)}
        />
      )}

      {/* Sidebar: на мобильных — выдвижная панель */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-[228px] shrink-0 flex-col border-r border-border bg-card px-3 py-4",
          "transition-transform duration-200 md:static md:z-auto md:translate-x-0",
          navOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex items-center gap-2.5 px-2.5 pb-4">
          <div className="flex size-[30px] items-center justify-center rounded-lg bg-gradient-to-br from-primary to-[#9a6dff] text-[15px] font-bold text-white">
            Л
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight">LinguaChecker</div>
            <div className="text-[10.5px] text-muted-foreground">проверка по 168-ФЗ</div>
          </div>
        </div>

        <nav className="flex-1">
          <NavSection title="Работа" items={NAV_WORK} />
          <NavSection title="Справочники" items={NAV_REFS} />
        </nav>

        <div className="mt-auto space-y-2 border-t border-border px-2.5 pt-3 text-[11.5px] text-muted-foreground">
          <div className="flex items-center gap-2">
            <span className="size-[7px] rounded-full bg-ok shadow-[0_0_6px_rgba(62,207,142,.6)]" />
            Лексикон: {dicts ? fmtNum(dicts.lexicon_total) : "…"} форм
          </div>
          <div className="flex items-center gap-2">
            <Database className="size-3" />
            {dicts ? `${dicts.dictionaries.length} словарей` : "словарей…"}
          </div>
        </div>
      </aside>

      {/* Main */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex h-[52px] shrink-0 items-center justify-between gap-3 border-b border-border bg-background/85 px-4 backdrop-blur md:px-7">
          <div className="flex min-w-0 items-center gap-2">
            <button
              className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground md:hidden"
              onClick={() => setNavOpen(true)}
              aria-label="Меню"
            >
              <Menu className="size-5" />
            </button>
            <div className="truncate text-[13px] text-muted-foreground">
              {crumb && <b className="font-semibold text-foreground">{crumb}</b>}
            </div>
          </div>
          <span className="hidden shrink-0 rounded-full border border-border px-2.5 py-1 text-[11px] text-muted-foreground sm:inline">
            локально · v0.2
          </span>
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-[1180px] px-4 pb-16 pt-6 md:px-7">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
