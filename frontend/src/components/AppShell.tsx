import { useEffect } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { ChevronDown, CircleHelp } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup, DropdownMenuItem, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

const references = [
  ["/dictionaries", "Словари"],
  ["/exceptions", "Исключения"],
  ["/trademarks", "Товарные знаки"],
];

function Help() {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="ghost" aria-label="Как это работает?" className="ml-auto">
          <CircleHelp aria-hidden="true" />
          <span className="hidden lg:inline">Как это работает?</span>
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Как проверить текст</DialogTitle>
          <DialogDescription>
            LinguaChecker отмечает иностранные слова и выражения, рядом с которыми может понадобиться перевод.
          </DialogDescription>
        </DialogHeader>
        <div className="border-l-2 border-primary bg-muted p-4">
          <p><mark>Sale</mark> до воскресенья</p>
          <p className="mt-2"><strong>Распродажа</strong> до воскресенья</p>
        </div>
        <ol className="flex list-decimal flex-col gap-2 pl-5">
          <li>Укажите адрес сайта или отдельной страницы. Можно также вставить текст или выбрать файл.</li>
          <li>Откройте замечание и прочитайте фразу целиком. Проверьте, есть ли перевод и подходит ли предложенная замена.</li>
          <li>Исправьте текст в источнике и запустите проверку ещё раз.</li>
        </ol>
        <p className="text-sm text-muted-foreground">Само по себе замечание не означает, что вы нарушили закон.</p>
      </DialogContent>
    </Dialog>
  );
}

export default function AppShell() {
  const { pathname } = useLocation();
  const current = references.find(([path]) => path === pathname)?.[1];
  const report = pathname.startsWith("/scan/");
  const title = current ?? (report ? "Отчёт о проверке" : pathname === "/" ? "Проверка сайта" : "Проверка текста");
  useEffect(() => {
    document.title = `${title} — LinguaChecker`;
    window.scrollTo(0, 0);
    document.getElementById("content")?.focus({ preventScroll: true });
  }, [title, pathname]);

  return (
    <>
      <a className="sr-only focus:not-sr-only" href="#content">К содержанию</a>
      <header className="border-b">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 px-4 py-2 sm:gap-x-8 sm:px-8 sm:py-3">
          <Link to="/" className="flex items-center gap-2 text-xl font-semibold tracking-tight">
            <img width="32" height="32" src="/favicon.svg" alt="" />LinguaChecker
          </Link>
          <nav className="flex items-center gap-5 max-sm:order-last max-sm:w-full" aria-label="Основное меню">
            <Link to="/" aria-current={!current ? "location" : undefined}
              className="py-2 font-medium hover:underline aria-[current=location]:text-primary">Проверки</Link>
            <DropdownMenu>
              <DropdownMenuTrigger className={cn("flex items-center gap-1 py-2 font-medium hover:underline", current && "text-primary")}>
                Справочники <ChevronDown aria-hidden="true" className="size-4" />
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start">
                <DropdownMenuGroup>
                  {references.map(([to, label]) => (
                    <DropdownMenuItem key={to} asChild>
                      <NavLink to={to} className="min-h-10 aria-[current=page]:font-semibold">{label}</NavLink>
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuGroup>
              </DropdownMenuContent>
            </DropdownMenu>
          </nav>
          <Help />
        </div>
      </header>
      <main id="content" tabIndex={-1} className="mx-auto max-w-6xl px-4 pt-6 pb-16 outline-none sm:px-8 sm:pt-10">
        <Outlet />
      </main>
    </>
  );
}
