"""Ручная синтетическая выборка. Запуск: python -m pytest -qs tests/test_classification_sample.py

Вне скобок находок не ожидаем. Имена и марки тоже считаются находками.
Пустой Lexicon изолирует правила от локальной БД. Это регрессия, не независимый тест.
"""
from app.analysis.engine import analyze_text
from app.analysis.lexicon import Lexicon


TYPES = {
    'W': 'foreign_word', 'P': 'foreign_phrase', 'B': 'possible_trademark',
    'N': 'possible_name', 'C': 'cyrillic_loanspelling', 'U': 'unrecognized_word',
}

SAMPLE = (
    'Заказ с [PFree Shipping]',
    'Банк предлагает [PInstant Transfer]',
    'В гостинице [PEarly Check-In]',
    'Подписка [PMonthly Plan]',
    'Обучение [PMachine Learning]',
    'Каталог [PNew Arrivals]',
    '[PPrivacy Policy] и [PTerms Of Use]',
    'Концерт [PLIVE MUSIC 2025]',
    '[PBook Now] | [PRead More]',
    '[PSign in]',
    '[PAdd to Cart]',
    '[PBuy now]',
    '[WLogin]',
    'Кнопка «[WSubscribe]»',
    'Нажмите [WDownload]',
    '[WCheckout] / [WCancel]',
    '[WSearch]\n[WRegister]',
    '[WShop]',
    'Тариф [WPremium]',
    'Работа в сфере [WMarketing]',
    'Питание для [WHoReCa]',
    'Режим [Woffline], заказ [Wonline]',
    'Политика [Wcookies]',
    'Лекция про [Wblockchain]',
    'Меню [Wcafé], [Wcrème]',
    'Танец [Wflamenco]',
    'Бренд [BWhite River]',
    'Марка «[BFree Bird]»',
    'Приложение [BiCloud]',
    'Новости [BApple]',
    '[BYouTube]',
    'Компания [BNORTH WIND]',
    'Производитель [BBlue Moon], автор [NBlue Moon]',
    'Автор [NJohn Smith]',
    'Врач [NMary Ann Green]',
    'Спикер — [NJean-Pierre Martin]',
    'Режиссёр [NFrançois O’Connor]',
    'Эксперт [NAna de Souza]',
    'Тренер [NAlex]',
    'Дизайнер [NSarah McDonald]',
    'Фото: [NJames Bond]',
    'Интервью с [NPeter Brown]',
    '[WEmail]: sale+web@post.ru, [Wsale]',
    'https://example.org/shop, [Wshop]',
    'Сайт example.travel/deals и [Wdeals]',
    'Пишите на a.b+news@sub.example.com',
    'mailto:support@example.org',
    'www.example.net/path?lang=en#menu',
    'https://пример.рф/заказ',
    'docs.example.io/guide',
    'ул. Ленина, д. 15, кв. 7',
    'Курс USD EUR',
    'API JSON XML',
    'Файл PDF',
    'HTML и CSS',
    'Глава XIV',
    'Модель X500',
    'Выставка в музее',
    'Рецепт тыквенного супа',
    'Иван Петров — врач',
    'Поезд прибыл на восток',
    'Чистый поток воды',
    'Кофе и чай',
    'Новый [Cлайфхак]',
    'Порция [Cкрамбла]',
    'Ошибка [Uфывапролдж]',
)


def annotated(row: str) -> tuple[str, set[tuple[int, str, str]]]:
    text, *marks = row.split('[')
    expected = set()
    for mark in marks:
        label, tail = mark.split(']')
        expected.add((len(text), label[1:], TYPES[label[0]]))
        text += label[1:] + tail
    return text, expected


def test_classification_sample():
    lexicon = Lexicon()
    exact = correct = wrong_type = missed = extra = negatives = 0
    for row in SAMPLE:
        text, expected = annotated(row)
        negatives += not expected
        findings = analyze_text(text, lexicon)
        actual = {(f.position, f.word, f.violation_type) for f in findings}
        assert len(actual) == len(findings)
        assert all(text[p:p + len(w)] == w for p, w, _ in actual)
        exact += actual == expected
        correct += len(actual & expected)
        missing, unexpected = expected - actual, actual - expected
        changed = len({x[:2] for x in missing} & {x[:2] for x in unexpected})
        wrong_type += changed
        missed += len(missing) - changed
        extra += len(unexpected) - changed
        if missing or unexpected:
            print(row, 'missing', sorted(missing), 'extra', sorted(unexpected))

    # Неверный тип даёт и FP, и FN. При неверной границе также нет совпадения.
    predicted = correct + wrong_type + extra
    gold = correct + wrong_type + missed
    print(f'{exact=}/{len(SAMPLE)} {negatives=} {gold=} {correct=} {wrong_type=} {missed=} {extra=}')
    print(f'P={correct / max(predicted, 1):.3%} R={correct / gold:.3%} F1={2 * correct / (gold + predicted):.3%}')
    assert exact == len(SAMPLE)
