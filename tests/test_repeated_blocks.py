from app.scraper.extraction import extract_html


def test_nested_templates_have_disjoint_ranges_and_stable_keys():
    source = '''<header>Бренд<nav><a>New arrivals</a><a>Sale</a></nav>Телефон</header>
        <main><article><p>Sale</p></article></main>
        <div role="contentinfo">Контакты</div>'''
    first = extract_html(source, 'https://example.test/a')
    second = extract_html('<p>Вступление</p>' + source.replace('New arrivals', 'NEW&nbsp;  arrivals')
                          .replace('Телефон', 'Адрес'), 'https://example.test/b')
    assert [first.text[a:b] for a, b, _ in first.blocks] == [
        'Бренд', 'New arrivals\nSale', 'Телефон', 'Контакты',
    ]
    assert first.blocks[1][2] == second.blocks[1][2]
    assert first.blocks[-1][2] == second.blocks[-1][2]
    assert first.blocks[0][2] == first.blocks[2][2] != second.blocks[0][2]
    assert all(0 < len(key) <= 32 for _, _, key in first.blocks)


def test_form_identity_uses_structure_purpose_and_complete_visible_text():
    source = '''<form action="/join"><input name="email" placeholder="Email">
        <input type="hidden" value="123"><button>Sign up</button></form>'''

    def key(html):
        page = extract_html(html, 'https://example.test/')
        [(start, end, digest)] = page.blocks
        assert (start, end) == (0, len(page.text))
        return digest

    assert key(source) == key(source.replace('123', '456'))
    for old, new in [('/join', '/login'), ('email', 'login'), ('Email', 'Address'),
                     ('<button>Sign up</button>', '<input type="submit" value="Sign up">')]:
        assert key(source) != key(source.replace(old, new))


def test_adjacent_forms_in_shared_wrapper_are_independent():
    page = extract_html('''<div class="form-wrapper">
        <form id="login"><button>Continue</button></form>
        <form id="checkout"><button>Continue</button></form></div>''', 'https://example.test/')
    assert page.text == 'Continue\nContinue'
    assert len({key for _, _, key in page.blocks}) == 2


def test_cookie_banner_includes_button_but_preserves_locations():
    page = extract_html('''<div id="cookie-consent"><p>Мы используем cookies</p>
        <button>Accept</button></div><p>После</p>''', 'https://example.test/')
    [(start, end, _)] = page.blocks
    assert page.text[start:end] == 'Мы используем cookies Accept'
    assert [(page.text[a:b], role) for a, b, role in page.locations] == [
        ('Мы используем cookies', 'other'), ('Accept', 'form'), ('После', 'other'),
    ]


def test_identical_text_in_different_roles_is_distinct():
    page = extract_html('<div role="banner">Sale</div><div role="navigation">Sale</div>'
                        '<div role="contentinfo">Sale</div>', 'https://example.test/')
    assert len({key for _, _, key in page.blocks}) == 3


def test_policy_banner_requires_cookie_notice_and_control():
    banner = '<div class="policy-box"><p>Мы используем cookie</p><button>Согласен</button></div>'
    assert len(extract_html(banner, 'https://example.test').blocks) == 1
    assert not extract_html(banner.replace('cookie', 'файлы'), 'https://example.test').blocks


def test_article_content_is_not_a_template_and_headings_break_phrases():
    page = extract_html('''<main><article><header><h1>New <i>York</i></h1></header>
        <h2>Times</h2><p>Sale</p></article><p>Sale</p></main>''', 'https://example.test/')
    assert page.blocks == []
    assert page.text.startswith('New York\nTimes\nSale')
    assert page.text[page.locations[1][0]:] == 'Times\nSale Sale'
