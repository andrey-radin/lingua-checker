"""Тесты движка анализа."""
from app.analysis.engine import analyze_text, group_findings
from app.analysis.lexicon import Lexicon


def _lex():
    return Lexicon()


def test_latin_words_flagged():
    findings = analyze_text("Купите great товар со скидкой.", _lex())
    words = {f.word.lower() for f in findings if f.violation_type == "foreign_word"}
    assert "great" in words


def test_capitalized_latin_is_trademark_hint():
    findings = analyze_text("Бренд MyShop уже в продаже.", _lex())
    tm = [f for f in findings if f.violation_type == "possible_trademark"]
    assert any(f.word == "MyShop" for f in tm)


def test_online_is_reviewable_but_site_is_assimilated():
    findings = analyze_text("Заходите на сайт online в любое время.", _lex())
    assert any(f.normal_form == "online" and f.violation_type == "foreign_word" for f in findings)
    assert not any(f.normal_form == "сайт" for f in findings)


def test_cyrillic_assimilated_not_flagged():
    # «сайте», «традиция», «музей» — освоенные слова, не должны давать
    # cyrillic_loanspelling.
    findings = analyze_text("На сайте компании развита традиция музеев.", _lex())
    assert not [f for f in findings if f.violation_type == "cyrillic_loanspelling"]


def test_currency_codes_skipped():
    findings = analyze_text("Курс USD и EUR к рублю.", _lex())
    assert not [f for f in findings if f.word in ("USD", "EUR")]


def test_group_findings_counts():
    findings = analyze_text("great great awesome", _lex())
    groups = group_findings(findings)
    great = [g for g in groups if g["normal_form"] == "great"]
    assert great and great[0]["count"] == 2
