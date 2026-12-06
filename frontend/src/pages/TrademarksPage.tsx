import { useEffect, useState } from "react";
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
import {
  addTrademark, deleteTrademark, listTrademarks, type Trademark,
} from "@/api";
import { EmptyState, PageHeader } from "@/components/ui-bits";

export default function TrademarksPage() {
  const [items, setItems] = useState<Trademark[] | null>(null);
  const [word, setWord] = useState("");
  const [note, setNote] = useState("");
  const [opened, setOpened] = useState(false);

  const refresh = () => listTrademarks().then(setItems).catch(() => {});
  useEffect(() => { refresh(); }, []);

  const add = async () => {
    if (!word.trim()) return;
    try {
      await addTrademark(word.trim(), note.trim() || undefined);
      setWord(""); setNote(""); setOpened(false);
      toast.success("Товарный знак добавлен");
      refresh();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Ошибка");
    }
  };

  const del = async (id: string) => {
    await deleteTrademark(id);
    refresh();
  };

  return (
    <div>
      <PageHeader
        title="Товарные знаки"
        sub="Зарегистрированные обозначения и фирменные наименования — не считаются нарушениями"
      >
        <Button onClick={() => setOpened(true)}>+ Добавить ТЗ</Button>
      </PageHeader>

      <Card className="overflow-hidden p-0">
        {!items ? (
          <div className="space-y-2 p-4"><Skeleton className="h-9 w-full" /><Skeleton className="h-9 w-full" /></div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Обозначение</TableHead>
                <TableHead>Норм. форма</TableHead>
                <TableHead>Примечание</TableHead>
                <TableHead className="w-[100px]" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((t) => (
                <TableRow key={t.id}>
                  <TableCell className="font-mono font-semibold">{t.word}</TableCell>
                  <TableCell className="font-mono text-xs text-muted-foreground">{t.normal_form}</TableCell>
                  <TableCell className="max-w-[300px] truncate text-muted-foreground">{t.note || "—"}</TableCell>
                  <TableCell className="text-right">
                    <Button variant="ghost" size="sm" className="text-bad hover:text-bad" onClick={() => del(t.id)}>
                      Удалить
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {!items.length && (
                <TableRow>
                  <TableCell colSpan={4}>
                    <EmptyState title="Товарных знаков нет" hint="Добавьте обозначения, которые не должны флаговаться" />
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        )}
      </Card>

      <Dialog open={opened} onOpenChange={setOpened}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Новый товарный знак</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <Input
              autoFocus
              placeholder="Обозначение, напр. Melkom"
              value={word}
              onChange={(e) => setWord(e.currentTarget.value)}
            />
            <Input
              placeholder="Примечание (необязательно)"
              value={note}
              onChange={(e) => setNote(e.currentTarget.value)}
              onKeyDown={(e) => e.key === "Enter" && add()}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpened(false)}>Отмена</Button>
            <Button onClick={add}>Сохранить</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
