from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from time import monotonic

import pytest

from app.analysis.lexicon import Lexicon
from app.scraper import site_scan
from app.scraper.extraction import extract_html


def test_visible_text_and_locations():
    page = extract_html('''<title>Ignore</title><body>Старт
        <header>Шапка<nav><a href="/info">Меню</a></nav></header>
        <main title="Ignore">Текст <span hidden>Ignore</span> после
        <form><label>Имя<input placeholder="Your   name"></label>
        <input type="hidden" value="Ignore" placeholder="Ignore">
        <input type="password" value="Ignore"><input type="submit" value="Send">
        <textarea placeholder="Message"></textarea><button value="Ignore">OK</button></form>
        <script>Ignore</script><template>Ignore</template><div aria-hidden="true">Ignore</div>
        <div style="DISPLAY : none !important"><b>Ignore</b></div>
        <span style="visibility:hidden">Ignore</span></main>
        <div role="contentinfo">Подвал</div></body>''', 'https://example.test/')
    assert page.links == ['https://example.test/info']
    expected = [('Старт', 'other'), ('Шапка', 'header'), ('Меню', 'nav'),
                ('Текст после', 'main'), ('Имя Your name Send Message OK', 'form'),
                ('Подвал', 'footer')]
    assert page.text == 'Старт Шапка\nМеню\nТекст после Имя Your name Send Message OK Подвал'
    assert [(page.text[a:b], code) for a, b, code in page.locations] == expected


def test_html_comments_preserve_following_text():
    page = site_scan.extract_html('<body>Каталог<!-- метка --> продукции</body>', 'https://example.test')
    assert page.text == 'Каталог продукции'


@pytest.mark.parametrize('technical', [
    '<kbd><kbd><span>Ctrl</span><span>Command</span></kbd><kbd>K</kbd></kbd>',
    '<kbd><kbd>Ctrl</kbd> + <kbd>Shift</kbd> + P</kbd>',
    '<kbd>Ctrl+Alt+Delete</kbd>', '<kbd>Command / Ctrl</kbd>',
    '<code>::-webkit-scrollbar</code>', '<code>:nth-child(2n + 1)</code>',
    '<code>.card:hover::before</code>', '<code>:not(.disabled)</code>', '<code>li:hover</code>',
    '<code>position<wbr>: sticky</code>',
])
def test_technical_markup_preserves_surrounding_offsets(technical):
    page = extract_html(f'Sale {technical} Download', 'https://example.test')
    masked = site_scan.mask_code(page.text, page.code_ranges)
    assert masked.split() == ['Sale', 'Download']
    assert masked.index('Download') == page.text.index('Download')


def test_shortcuts_and_css_preserve_labels():
    page = extract_html('<kbd>Ctrl Download</kbd><kbd>Delete</kbd><code>Sale: Free</code><code>sale:free</code>'
                        '<button><kbd>Command</kbd></button><button><code>:not(.new)</code></button>',
                        'https://example.test')
    assert site_scan.mask_code(page.text, page.code_ranges) == page.text


def test_css_reference_labels_outside_code():
    page = extract_html('''<section id="important"><h3>!important</h3>
        <li><a href="/css/important/">!important</a>
        <span>Тема</span><span>!important</span><span><code>!important</code></span></li></section>
        <a href="/docs/css/view-transition/"><span>@view-transition</span></a>
        <button>Download</button>''', 'https://example.test/')
    masked = site_scan.mask_code(page.text, page.code_ranges)
    assert masked.split() == ['Тема', 'Download']
    assert masked.index('Download') == page.text.index('Download')


def test_css_reference_does_not_hide_promotions_or_unrelated_labels():
    page = extract_html('''<h3>!important</h3><a href="/shop/important/">!important</a>
        <a href="/css/important/" role="button">!important</a>
        <a href="/css/view-transition/">@view-transition Sale</a>
        <a href="/css/important/">@view-transition</a>
        <li><a href="/html/important/">!important</a><span>!important</span></li>
        <a href="/css/sale/">@sale</a><button>!important</button>''', 'https://example.test/')
    assert site_scan.mask_code(page.text, page.code_ranges) == page.text


def test_optional_break_preserves_identifier_and_real_spaces():
    page = extract_html('<code>current<wbr>Color</code><button>Down<wbr>load</button>'
                        '<code>Free <wbr>Shipping</code>', 'https://example.test')
    assert page.text.split() == ['currentColor', 'Download', 'Free', 'Shipping']
    assert site_scan.mask_code(page.text, page.code_ranges).split() == ['Download', 'Free', 'Shipping']


def test_invisible_break_and_command_keep_adjacent_labels():
    page = extract_html('<main>Лаб\u200bиринт <code>tool run -- npx -y @org/module</code>'
                        '<button>Download</button></main>', 'https://example.test')
    assert page.text.startswith('Лабиринт ')
    masked = site_scan.mask_code(page.text, page.code_ranges)
    assert masked.split() == ['Лабиринт', 'Download']
    assert masked.index('Download') == page.text.index('Download')


@pytest.mark.parametrize('control, label', [
    ('<button><code>order</code></button>', 'order'),
    ('<span role="button"><code>accept</code></span>', 'accept'),
    ('<code><button>Explore</button></code>', 'Explore'),
    ('<code><span role="button">Discover</span></code>', 'Discover'),
    ('<code><input type="submit" value="Proceed"></code>', 'Proceed'),
])
def test_button_label_between_technical_tokens(control, label):
    page = extract_html(f'<code>color</code>{control}<code>width</code>', 'https://example.test')
    masked = site_scan.mask_code(page.text, page.code_ranges)
    assert masked.split() == [label]
    assert masked.index(label) == page.text.index(label)


@pytest.mark.parametrize('word, path', [('order', '/css/order/'), ('accept', '/html/accept/')])
def test_reference_link_preserves_same_word_in_controls(word, path):
    page = extract_html(
        f'<li><a href="{path}"><code>{word}</code></a></li>'
        f'<li><a href="/shop/{word}/"><code>{word}</code></a></li>'
        f'<li><a role="button" href="{path}"><code>{word}</code></a></li>'
        f'<li><code>{word}</code></li>', 'https://example.test/')
    masked = site_scan.mask_code(page.text, page.code_ranges)
    assert masked == '\n' * len(word) + page.text[len(word):]


@pytest.fixture
def server():
    requests = []
    release = Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            if self.path == '/slow.js':
                release.wait(15)
                return
            status = int(self.path[1:]) if self.path[1:].isdigit() else 200
            self.send_response(status)
            mime = 'application/javascript' if self.path.endswith('.js') else 'text/html'
            self.send_header('Content-Type', mime + '; charset=utf-8')
            self.end_headers()
            html = '<main>Коротко</main><script src="/analytics.js"></script>'
            if self.path == '/terms':
                html = '''<main>Справочник по языкам программирования. Пример свойства
                    <a href="/color"><code>color</code></a> и класса <code><span>Math</span></code>
                    <code>&lt;button&gt;</code> <code>:hover</code> <kbd><span>Ctrl</span></kbd>
                    <code>linear-gradient()</code> Товар color. <code>Free Shipping</code>
                    <pre>Download</pre> <button><code>Search</code></button>
                    Акция <code>Sale</code>. Разделы
                    <ul><li>Работа с GitHub</li><li>React</li></ul></main>'''
            if self.path == '/analytics.js':
                html = ''
            if self.path == '/dir/page?q=test':
                html = '''<main>Начало</main><script src="update.js"></script>
                          <script defer src="/slow.js"></script>'''
            if self.path == '/dir/update.js':
                html = "setTimeout(() => document.querySelector('main').textContent = 'Готово ' + location.href, 120)"
            if self.path == '/js':
                html = '<main>' + 'Описание ' * 80 + '''</main>
                    <style>.gone {display:none}</style><div class="gone">Ignore</div>
                    <script>setTimeout(() => document.querySelector('main').innerHTML =
                        '<a href="/new">Новинка</a><input placeholder="Search">', 120)</script>'''
            self.wfile.write(html.encode())

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as httpd:
        thread = Thread(target=httpd.serve_forever, kwargs={'poll_interval': 0.02})
        thread.start()
        try:
            yield f'http://127.0.0.1:{httpd.server_port}', requests
        finally:
            release.set()
            httpd.shutdown()
            thread.join()


@pytest.mark.parametrize('mode', ['fast', 'full'])
async def test_code_is_local_to_technical_markup(server, mode, monkeypatch):
    url, _ = server
    monkeypatch.setattr(site_scan.settings, 'page_delay_s', 0)
    result = await site_scan.process_one_page('test', url + '/terms', 0, Lexicon(), mode)
    assert result.page.status == 'ok'
    assert result.links == [url + '/color']
    assert [(v.word, v.location) for v in result.page.violations] == [
        ('color', 'main'), ('Free Shipping', 'main'), ('Download', 'main'), ('Search', 'form'),
        ('Sale', 'main'), ('GitHub', 'main'), ('React', 'main'),
    ]
    assert 'linear-gradient()' in result.page.violations[0].context


async def test_transient_timeout_retries_once(server, monkeypatch):
    url, requests = server
    get = site_scan.AsyncFetcher.get
    attempts = []

    async def delayed(url, **kwargs):
        attempts.append(url)
        if len(attempts) == 1:
            raise TimeoutError
        return await get(url, **kwargs)

    monkeypatch.setattr(site_scan.AsyncFetcher, 'get', delayed)
    result = await site_scan.fetch_page(url)
    assert result.ok and attempts == [url, url] and requests == ['/']


@pytest.mark.parametrize('status', [401, 403, 429, 503])
async def test_refusal_is_final(server, status):
    url, requests = server
    result = await site_scan.fetch_page_with_fallback(f'{url}/{status}', 'full')
    assert not result.ok and result.status_code == status
    assert result.reason == f'http_{status}' and str(status) in result.error
    assert requests == [f'/{status}']


async def test_fast_and_static_standard(server):
    url, requests = server
    fast = await site_scan.fetch_page_with_fallback(url + '/js', 'fast')
    static = await site_scan.fetch_page_with_fallback(url)
    assert len(fast.text) > 200 and 'Search' not in fast.text
    assert static.text == 'Коротко' and requests == ['/js', '/']


async def test_timeout_is_final(monkeypatch):
    calls = []

    async def timeout(url, **kwargs):
        calls.append(url)
        raise site_scan.httpx.ReadTimeout('timeout')

    monkeypatch.setattr(site_scan.AsyncFetcher, 'get', timeout)
    result = await site_scan.fetch_page_with_fallback('https://example.test', 'full')
    assert not result.ok and result.reason == 'timeout' and result.error
    assert calls == ['https://example.test']


async def test_real_browser(server, monkeypatch):
    pytest.importorskip('playwright.async_api')
    monkeypatch.setattr(site_scan.settings, 'stealth_fallback', True)
    url, requests = server
    rendered = await site_scan.fetch_page_with_fallback(url + '/js')
    if rendered.reason == 'browser_unavailable':
        pytest.skip(rendered.error)
    assert rendered.ok and rendered.text == 'Новинка Search', rendered
    assert rendered.links == [url + '/new']
    assert requests.count('/js') == 1 and not rendered.reason
    assert rendered.locations == [(0, 7, 'main'), (8, 14, 'form')]
    full = await site_scan.fetch_page_with_fallback(url, 'full')
    assert full.ok and full.engine != 'http' and full.text == 'Коротко'
    assert requests.count('/') == 1


async def test_slow_deferred_script_preserves_dynamic_dom(server, monkeypatch):
    pytest.importorskip('playwright.async_api')
    monkeypatch.setattr(site_scan.settings, 'fetch_timeout_s', 8)
    host, requests = server
    url = host + '/dir/page?q=test'
    start = monotonic()
    result = await site_scan.fetch_page_with_fallback(url, 'full')
    if result.reason == 'browser_unavailable':
        pytest.skip(result.error)
    assert monotonic() - start < 8
    assert result.ok and result.engine == 'browser' and result.status_code == 200
    assert result.text == 'Готово ' + url
    assert result.reason and 'DOMContentLoaded' in result.error
    assert requests.count('/dir/page?q=test') == 1
    assert '/slow.js' in requests and '/dir/update.js' in requests
