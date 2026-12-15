from io import BytesIO

from openpyxl import load_workbook
from pdfminer.high_level import extract_text

from app.services.export import ReportRow, to_pdf, to_xlsx


def test_report_preserves_excerpt_and_translates_phrase_type():
    row = ReportRow(
        word="big sale", normal_form="big sale", violation_type="foreign_phrase",
        confidence=0.9, norm_ref=None, count=3, page_count=2,
        example_context="Скидка <b>big sale</b> до пятницы", example_url=None,
    )
    sheet = load_workbook(BytesIO(to_xlsx("example.ru", [row]))).active
    assert sheet["C6"].value == "Иностранное выражение"
    assert sheet["G6"].value == row.example_context
    text = extract_text(BytesIO(to_pdf("example.ru", [row], "Пример")))
    assert "<b>big sale</b>" in text
    assert "foreign_phrase" not in text


def test_coverage_and_locations_export():
    row = ReportRow("Email", "email", "foreign_word", 0.7, None, 2, 2,
                    "Укажите Email", "https://example.test/", "Форма", repeated_pages=2)
    meta = "Завершена частично · Проверено: 2 · Ошибок: 1"
    sheet = load_workbook(BytesIO(to_xlsx("example.test", [row], meta))).active
    assert sheet["A4"].value == meta
    assert sheet["J6"].value == "Форма"
    assert sheet["K6"].value == 2
    text = extract_text(BytesIO(to_pdf("example.test", [row], meta)))
    assert "Завершена частично" in text and "Форма" in text
    assert "Общий блок на 2 стр." in text
