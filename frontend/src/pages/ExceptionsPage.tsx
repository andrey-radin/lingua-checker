import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { toast } from "sonner";
import { Textarea } from "@/components/ui/textarea";
import {
  addException, addExceptionsBulk, deleteException, listExceptions,
  type ExceptionEntry, errDetail,
} from "@/api";
import { EmptyState, PageHeader } from "@/components/ui-bits";

export default function ExceptionsPage() {
  const [items, setItems] = useState<ExceptionEntry[] | null>(null);
  const [word, setWord] = useState("");
  const [opened, setOpened] = useState(false);
  const [bulkOpened, setBulkOpened] = useState(false);
  const [bulkText, setBulkText] = useState("");
  const [bulkBusy, setBulkBusy] = useState(false);
  const nav = useNavigate();

  const refresh = () => listExceptions().then(setItems).catch(() => {});
  useEffect(() => { refresh(); }, []);

  const add = async () => {
    if (!word.trim()) return;
    try {
      await addException(word.trim());
      setWord("");
      setOpened(false);
      toast.success("Исключение добавлено");
      refresh();
    } catch (e: any) {
      toast.error(errDetail(e, "Ошибка"));
    }
  };

  const del = async (id: string) => {
    await deleteException(id);
    refresh();
  };

  const importBulk = async () => {
    // разделители: переводы строк, запятые, точки с запятой, пробелы
    const words = bulkText
      .split(/[\s,;]+/)
      .map((w) => w.trim())
      .filter(Boolean);
    if (!words.length) {
      toast.error("Вставьте хотя бы одно слово");
      return;
    }
    setBulkBusy(true);
    try {
      const r = await addExceptionsBulk(words);
      toast.success(`Добавлено: ${r.added}${r.skipped ? `, пропущено дублей/мусора: ${r.skipped}` : ""}`);
      setBulkText("");
      setBulkOpened(false);
      refresh();
    } catch (e: any) {
      toast.error(errDetail(e, "Ошибка импорта"));
    } finally {
      setBulkBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Исключения"
        sub="Слова из этого списка не считаются нарушениями — бренды, внутренние термины"
      >
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={() => setBulkOpened(true)}>Импорт списком</Button>
          <Button onClick={() => setOpened(true)}>+ Добавить слово</Button>
        </div>
      </PageHeader>

      <Card className="mb-3.5 overflow-hidden p-0">
        {!items ? (
          <div className="space-y-2 p-4"><Skeleton className="h-9 w-full" /><Skeleton className="h-9 w-full" /></div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Слово</TableHead>
                <TableHead className="w-[160px]" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="font-mono font-semibold">{e.word}</TableCell>
                  <TableCell className="text-right">
                    <Button variant="ghost" size="sm" className="text-bad hover:text-bad" onClick={() => del(e.id)}>
                      Удалить
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {!items.length && (
                <TableRow>
                  <TableCell colSpan={2}>
                    <EmptyState title="Исключений нет" hint="Добавьте слова, которые не должны считаться нарушениями" />
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        )}
      </Card>

      <Card className="p-4">
        <div className="text-[13.5px] font-semibold">Товарные знаки</div>
        <p className="mt-1 text-[12.5px] text-muted-foreground">
          Составные выражения и зарегистрированные обозначения ведутся на отдельной странице.
        </p>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => nav("/trademarks")}>
          Перейти к товарным знакам →
        </Button>
      </Card>

      <Dialog open={opened} onOpenChange={setOpened}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Новое исключение</DialogTitle>
          </DialogHeader>
          <Input
            autoFocus
            placeholder="напр. mybrand"
            value={word}
            onChange={(e) => setWord(e.currentTarget.value)}
            onKeyDown={(e) => e.key === "Enter" && add()}
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpened(false)}>Отмена</Button>
            <Button onClick={add}>Сохранить</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={bulkOpened} onOpenChange={setBulkOpened}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Импорт исключений списком</DialogTitle>
          </DialogHeader>
          <Textarea
            autoFocus
            placeholder={"checkout\nsmartwatch\nmybrand, premium"}
            value={bulkText}
            onChange={(e) => setBulkText(e.currentTarget.value)}
            className="min-h-[180px] font-mono text-[13px]"
          />
          <p className="text-xs text-muted-foreground">
            По одному слову на строку или через запятую/пробел. Русские слова
            приводятся к нормальной форме («магазинов» → «магазин»);
            латинские — как есть. Дубликаты пропускаются.
          </p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setBulkOpened(false)}>Отмена</Button>
            <Button onClick={importBulk} disabled={bulkBusy}>
              {bulkBusy ? "Импорт…" : "Импортировать"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
