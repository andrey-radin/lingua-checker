from app.analysis.engine import analyze_text
from app.analysis.lexicon import Lexicon
from app.analysis.tokenizer import tokenize


def test_sector_context_and_offsets():
    text = '23 рец. запеч. ролл. Добрый Сola и латинская Cola. 42 рец без точки'
    findings = analyze_text(text, Lexicon())
    assert [(f.word, f.position) for f in findings] == [
        ('Сola', text.index('Сola')), ('Cola', text.index('Cola')), ('рец', text.rindex('рец')),
    ]


def test_standard_number_is_not_a_brand():
    text = 'Стандарт ISO 9001, стандарт ISO/IEC 27001, бренд ISO.'
    assert [(f.word, f.position) for f in analyze_text(text, Lexicon())] == [('ISO', text.rindex('ISO'))]


def test_source_offsets_and_nfc():
    text = "тыквои\u0306 &amp; перепелкои\u0306, лаи\u0306фхаков, Email"
    tokens = tokenize(text)
    assert [t["normal_form"] for t in tokens] == ["тыква", "перепёлка", "лайфхак", "email"]
    for token in tokens:
        assert text[token["start"]:token["end"]] == token["raw_text"]
    findings = analyze_text(text, Lexicon())
    assert [f.word for f in findings] == ["лаи\u0306фхаков", "Email"]
    for finding in findings:
        assert finding.position == text.index(finding.word)


def test_russian_compounds_and_loans():
    text = ("152-ФЗ, охл., перепеловодству, выставке-ярмарке, по-шотландски, "
            "информационно-телекоммуникационных, крамбл, лайфхаков")
    assert [(f.normal_form, f.violation_type) for f in analyze_text(text, Lexicon())] == [
        ("крамбл", "cyrillic_loanspelling"), ("лайфхак", "cyrillic_loanspelling"),
    ]
    assert analyze_text("выставка-фывапролдж", Lexicon())


def test_address_exclusion_is_local():
    text = "Email: email+cookie@online.ru, cookie https://example.com/offline online/offline"
    findings = analyze_text(text, Lexicon())
    assert [f.word for f in findings] == ["Email", "cookie", "online", "offline"]
    assert all(f.violation_type == "foreign_word" for f in findings)


def test_foreign_phrases_and_context():
    text = ("MOSCOW FOOD FUSION 2026, Yandex SmartCaptcha, Chefs Team, "
            "шеф-повар Andrea Mattei. Бренд Blue Lake. Автор Blue Lake.")
    assert [(f.word, f.violation_type) for f in analyze_text(text, Lexicon())] == [
        ("MOSCOW FOOD FUSION 2026", "foreign_phrase"),
        ("Yandex SmartCaptcha", "possible_trademark"),
        ("Chefs Team", "foreign_phrase"),
        ("Andrea Mattei", "possible_name"),
        ("Blue Lake", "possible_trademark"),
        ("Blue Lake", "possible_name"),
    ]


def test_references_and_boundaries():
    text = "Yandex\u00a0SmartCaptcha, Chefs Team, лайфхаков, Email, Free\nDelivery"
    findings = analyze_text(text, Lexicon(), exceptions={"chefs team", "лайфхак", "email"},
                            trademarks={"Yandex SmartCaptcha"})
    assert [f.word for f in findings] == ["Free", "Delivery"]


def test_registered_phrase_inside_heading():
    findings = analyze_text("Sale Blue Lake Delivery", Lexicon(), trademarks={"blue lake"})
    assert [f.word for f in findings] == ["Sale", "Delivery"]


def test_industry_and_brand_mentions():
    findings = analyze_text("Компания Qegg работает в сфере HoReCa. Новости Qegg.", Lexicon())
    assert [(f.word, f.violation_type) for f in findings] == [
        ("Qegg", "possible_trademark"), ("HoReCa", "foreign_word"), ("Qegg", "possible_trademark"),
    ]


def test_speaker_after_introductory_phrase():
    findings = analyze_text("На сцене выступали: Andrea Mattei, шеф ресторана Bistrot", Lexicon())
    assert [(f.word, f.violation_type) for f in findings] == [
        ("Andrea Mattei", "possible_name"), ("Bistrot", "possible_trademark"),
    ]
