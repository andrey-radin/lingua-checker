"""Экспорт отчёта сканирования в XLSX и PDF."""
import io
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape

logger = logging.getLogger(__name__)


@dataclass
class ReportRow:
    word: str
    normal_form: str
    violation_type: str
    confidence: float
    norm_ref: str | None
    count: int
    page_count: int
    example_context: str
    example_url: str | None
    locations: str = ""
    repeated_pages: int = 0


LOCATION_LABEL = {
    "header": "Шапка", "footer": "Подвал", "nav": "Навигация",
    "form": "Форма", "main": "Основной текст", "other": "Другие блоки",
}


TYPE_LABEL = {
    "foreign_word": "Иностранное слово",
    "foreign_phrase": "Иностранное выражение",
    "cyrillic_loanspelling": "Заимствование кириллицей",
    "unrecognized_word": "Слово не распознано",
    "possible_trademark": "Возможный товарный знак",
    "possible_name": "Возможное имя человека",
}


def _type_label(t: str) -> str:
    return TYPE_LABEL.get(t, t)


def build_rows(grouped: list[dict]) -> list[ReportRow]:
    return [
        ReportRow(
            word=g["word"],
            normal_form=g["normal_form"],
            violation_type=g["violation_type"],
            confidence=g["confidence"],
            norm_ref=g["norm_ref"],
            count=g["count"],
            page_count=g["page_count"],
            example_context=g.get("example_context", ""),
            example_url=g.get("example_url"),
            locations=", ".join(LOCATION_LABEL.get(code, code) for code in g.get("locations", [])),
            repeated_pages=g.get("repeated_pages", 0),
        )
        for g in grouped
    ]


# --- XLSX -------------------------------------------------------------------
def to_xlsx(source: str, rows: list[ReportRow], meta_line: str = "") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Замечания"

    headers = [
        "Слово или выражение", "Начальная форма", "Тип", "Уверенность, %",
        "Упоминаний", "Страниц", "Фрагмент текста", "Страница", "Норма права",
    ]
    if meta_line:
        headers.extend(["Где встречается", "Страниц с общим блоком"])
    ws.append(["Отчёт LinguaChecker"])
    ws.append([f"Источник: {source}"])
    ws.append([f"Дата: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"])
    ws.append([meta_line])
    ws.append(headers)

    header_fill = PatternFill("solid", fgColor="1F4E79")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[5]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center")

    for r in rows:
        values = [
            r.word, r.normal_form, _type_label(r.violation_type),
            round(r.confidence * 100), r.count, r.page_count,
            r.example_context[:500], r.example_url or "", r.norm_ref or "",
        ]
        if meta_line:
            values.extend([r.locations, r.repeated_pages or None])
        ws.append(values)

    widths = [28, 22, 30, 19, 15, 11, 60, 40, 45, 35, 30]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A6"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --- PDF --------------------------------------------------------------------
_FONT_PATHS = [
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\times.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def _register_font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for path in _FONT_PATHS:
        try:
            pdfmetrics.registerFont(TTFont("ReportFont", path))
            return "ReportFont"
        except Exception:
            continue
    return "Helvetica"  # кириллица не отобразится, но PDF соберётся


def to_pdf(source: str, rows: list[ReportRow], meta_line: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )

    font = _register_font()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(A4),
        leftMargin=10 * mm, rightMargin=10 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
        title="LinguaChecker — отчёт",
    )

    title_style = ParagraphStyle("t", fontName=font, fontSize=16, leading=20, spaceAfter=6)
    meta_style = ParagraphStyle("m", fontName=font, fontSize=9, leading=13, textColor=colors.HexColor("#444444"))
    cell_style = ParagraphStyle("c", fontName=font, fontSize=7.5, leading=10)
    head_style = ParagraphStyle("h", fontName=font, fontSize=8, leading=10, textColor=colors.white)

    story = [
        Paragraph("LinguaChecker — результаты проверки", title_style),
        Paragraph(f"Источник: {escape(source)}", meta_style),
        Paragraph(
            f"{escape(meta_line)} · Групп замечаний: {len(rows)} · "
            f"Дата: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC",
            meta_style,
        ),
        Spacer(1, 8),
    ]

    data = [[
        Paragraph("Слово", head_style), Paragraph("Тип", head_style),
        Paragraph("Всего", head_style), Paragraph("Стр.", head_style),
        Paragraph("Уверенность", head_style), Paragraph("Норма права", head_style),
        Paragraph("Фрагмент текста", head_style), Paragraph("Страница", head_style),
    ]]
    for r in rows:
        data.append([
            Paragraph(escape(r.word), cell_style),
            Paragraph(escape(_type_label(r.violation_type)), cell_style),
            Paragraph(str(r.count), cell_style),
            Paragraph(str(r.page_count), cell_style),
            Paragraph(f"{round(r.confidence * 100)}%", cell_style),
            Paragraph(escape(r.norm_ref or "—"), cell_style),
            Paragraph(escape((r.example_context or "")[:300]), cell_style),
            Paragraph(escape(r.example_url or "—")
                      + ("<br/>" + escape(r.locations) if r.locations else "")
                      + (f"<br/>Общий блок на {r.repeated_pages} стр." if r.repeated_pages else ""), cell_style),
        ])

    col_widths = [75, 85, 38, 32, 65, 94, 228, 152]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FA")]),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(table)
    doc.build(story)
    return buf.getvalue()
