"""Контрольные фрагменты от 15.12.2026. Запуск из корня через python -m scripts.qa_sector_sample."""
from collections import Counter

from app.analysis.engine import analyze_text, mask_code
from app.config import settings
from app.scraper.extraction import extract_html
from scripts.qa_site_coverage import read_lexicon

# Разметка для отладки, включая отрицательные примеры. Учитываем также марки и имена.
# HTML сокращён до смысловых элементов. Сравниваем точные границы без проверки типа.
SAMPLE = {
    'www.labirint.ru': [
        ('Comfort and Joy. Подарки к праздникам', ['Comfort and Joy']),
        ('Аркадия : Black and White', ['Black and White']),
        ('Мы используем файлы cookie', ['cookie']),
        ('23 рец. 86 фото Акция с подарком', []),
        ('Поиск по Лабиринту', []), ('Лаб\u200bиринт', []),
        ('В КОРЗИНУ УЖЕ ПОКУПАЛИ', []),
    ],
    'sushiwok.ru/msk/': [
        ('Добрый Сola без сахара', ['Сola']), ('Добрый Cola 1,0 л', ['Cola']),
        ('Вок 2 ролла комбо WOK M классический', ['WOK']),
        ('сеть суши-баров «Суши Wok»', ['Wok']),
        ('запеч. ролл Сырный XL', []), ('Не забудьте добавить специи в заказ', []),
        ('ролл Окунь спайси', ['спайси']),
    ],
    'www.kaspersky.ru': [
        ('Лучшая защита для Android', ['Android']), ('Мой Аккаунт', []),
        ('Kaspersky Premium лучше, чем Kaspersky Total Security',
         ['Kaspersky Premium', 'Kaspersky Total Security']),
        ('Защита от мошенничества при покупках', []), ('macOS®', ['macOS']),
    ],
    'doka.guide': [
        ('Множества ( <code>Set</code> )', []), ('<kbd>Ctrl</kbd> K', []),
        ('<code>order</code>', []), ('<code>accept</code>', []),
        ('<li>Работа с GitHub</li><li>React</li>', ['GitHub', 'React']),
        ('<code>&lt;button&gt;</code>', []), ('<code>Math</code>', []),
        ('<code>claude mcp add doka -- npx -y @doka-guide/mcp</code>', []),
    ],
}


CHECK = {
    'www.mvideo.ru': [
        ('На сайте mvideo.ru используются файлы cookie', ['cookie']),
        ('Отклонить Принять', []),
    ],
    'sushiwok.ru/msk/': [
        # Первоначально ожидали «фреш». Сверка с двумя нормативными словарями
        # показала, что это ошибка в разметке. Правило движка не менялось.
        ('Хочу! набор', []), ('ролл Филадельфия фреш', []),
        ('ДОПОЛНИТЕЛЬНО', []), ('В корзину', []),
    ],
    'www.1c.ru': [
        ('Новости фирмы «1С» в MAX', ['MAX']), ('Купить 1С:Предприятие', []),
        ('English', ['English']), ('по стандарту ISO 9001', []),
    ],
    'doka.guide': [
        ('Работа с изображениями', []), ('<code>color()</code>', []),
        ('<code>!important</code>', []), ('Core Web Vitals', ['Core Web Vitals']),
    ],
}


REFERENCE_LINKS = {
    'doka.guide': [
        ('<a href="/css/order/"><code>order</code></a>', []),
        ('<a href="/html/accept/">Атрибут <code>accept</code></a>', []),
    ],
    'Контрольные подписи': [
        ('<a href="/shop/order/"><code>order</code></a>', ['order']),
        ('<button><code>accept</code></button>', ['accept']),
        ('<a role="button" href="/css/order/"><code>order</code></a>', ['order']),
        ('<a href="/html/accept/">accept</a>', ['accept']),
    ],
}


def evaluate(rows, lexicon):
    tp = fp = fn = 0
    for source, words in rows:
        page = extract_html(source, 'https://example.test/')
        text = page.text
        expected = Counter((text.index(word), word) for word in words)
        findings = analyze_text(text, lexicon, analysis_text=mask_code(text, page.code_ranges))
        actual = Counter((item.position, item.word) for item in findings)
        if actual != expected:
            print(source, 'FP', list((actual - expected).elements()), 'FN', list((expected - actual).elements()))
        tp += (actual & expected).total()
        fp += (actual - expected).total()
        fn += (expected - actual).total()
    return tp, fp, fn


def report(sample, lexicon):
    scores = []
    for domain, rows in sample.items():
        scores.append(evaluate(rows, lexicon))
        print(domain, len(rows), 'TP/FP/FN', scores[-1])
    tp, fp, fn = map(sum, zip(*scores))
    print(f'{tp=} {fp=} {fn=} P={tp/max(1,tp+fp):.1%} R={tp/max(1,tp+fn):.1%}')


if __name__ == '__main__':
    lexicon = read_lexicon(settings.database_url)
    if not lexicon.total_words:
        raise SystemExit('Для сравнения нужен заполненный нормативный словарь')
    print('lexicon', lexicon.total_words)
    for title, sample in [('Настройка', SAMPLE), ('Проверка', CHECK), ('Ссылки', REFERENCE_LINKS)]:
        print(title)
        report(sample, lexicon)
