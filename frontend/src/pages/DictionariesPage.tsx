import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { toast } from "sonner";
import { listDictionaries, reloadDictionaries, type DictionariesResponse } from "@/api";
import { PageHeader } from "@/components/ui-bits";
import { fmtNum } from "@/lib/format";

export default function DictionariesPage() {
  const [data, setData] = useState<DictionariesResponse | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = () => listDictionaries().then(setData).catch(() => {});
  useEffect(() => { refresh(); }, []);

  const reload = async () => {
    setBusy(true);
    try {
      const r = await reloadDictionaries();
      toast.success(`Лексикон перезагружен: ${fmtNum(r.lexicon_total)} форм`);
      refresh();
    } catch {
      toast.error("Ошибка перезагрузки");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Нормативные словари"
        sub="Официальные словари ИРЯ РАН · Распоряжения Правительства РФ №1102-р, №757-р, №1406-р"
      >
        <Button variant="outline" onClick={reload} disabled={busy}>
          {busy ? "Перезагрузка…" : "Перезагрузить лексикон"}
        </Button>
      </PageHeader>

      {!data ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <>
          <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Card className="p-4">
              <div className="mb-1.5 text-[11.5px] font-medium uppercase tracking-wider text-muted-foreground">Словарей</div>
              <div className="text-[26px] font-semibold tabular-nums">{data.dictionaries.length}</div>
            </Card>
            <Card className="p-4">
              <div className="mb-1.5 text-[11.5px] font-medium uppercase tracking-wider text-muted-foreground">Записей в БД</div>
              <div className="text-[26px] font-semibold tabular-nums">{fmtNum(data.dictionaries.reduce((a, d) => a + d.word_count, 0))}</div>
            </Card>
            <Card className="p-4">
              <div className="mb-1.5 text-[11.5px] font-medium uppercase tracking-wider text-muted-foreground">Нормальных форм</div>
              <div className="text-[26px] font-semibold tabular-nums">{fmtNum(data.lexicon_total)}</div>
            </Card>
          </div>

          <Card className="overflow-hidden p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Словарь</TableHead>
                  <TableHead className="text-right">Записей</TableHead>
                  <TableHead>Версия</TableHead>
                  <TableHead>Источник</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.dictionaries.map((d) => (
                  <TableRow key={d.name}>
                    <TableCell className="font-medium">{d.name}</TableCell>
                    <TableCell className="text-right tabular-nums">{fmtNum(d.word_count)}</TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">{d.version || "—"}</TableCell>
                    <TableCell className="max-w-[280px] truncate text-xs text-muted-foreground">{d.source || "—"}</TableCell>
                  </TableRow>
                ))}
                {!data.dictionaries.length && (
                  <TableRow>
                    <TableCell colSpan={4} className="py-10 text-center text-muted-foreground">
                      Словари не загружены — выполните scripts/build_lexicon.py
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </Card>
        </>
      )}
    </div>
  );
}
