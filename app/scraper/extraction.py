"""Извлечение текста из исходного HTML и снимка отрендеренного DOM."""
import re
from dataclasses import dataclass, field
from hashlib import blake2s
from unicodedata import normalize
from urllib.parse import urljoin, urlparse

from lxml import html

from app.analysis.engine import is_known_label

_SKIP = {'head', 'title', 'script', 'style', 'template', 'noscript', 'svg', 'iframe'}
_CONTROLS = {'form', 'label', 'input', 'textarea', 'button', 'select', 'fieldset'}
_ROLES = {'banner': 'header', 'navigation': 'nav', 'contentinfo': 'footer',
          'main': 'main', 'form': 'form', 'search': 'form'}
_HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
_CODE_TOKEN = re.compile(
    r'(?:[!@#.:]{0,2}[A-Za-z_][\w.-]*(?:\(\))?|</?!?[A-Za-z][\w-]*/?>)', re.ASCII,
)
_KEY = re.compile(
    r'ctrl|control|alt|shift|cmd|command|enter|esc|escape|tab|space|backspace|delete|meta|option|'
    r'win|return|home|end|insert|f(?:[1-9]|1\d|2[0-4])', re.I | re.ASCII,
)
_CSS = re.compile(
    r'(?:[.#][a-zA-Z_][\w-]*|[a-z][\w-]*(?=::|:(?:hover|focus|active|nth-|not\()))?'
    r'(?::{1,2}-?[a-zA-Z_][\w-]*(?:\((?:[.#]?[\w-]+|\d*n\s*[+-]\s*\d+)\))?)+'
    r'|position\s*:\s*(?:sticky|absolute|relative|fixed|static);?', re.ASCII,
)
_REFERENCE = re.compile(r'/(?:css|html)/([a-z-]+)/?$')
_CSS_LABELS = {'important': '!important', 'view-transition': '@view-transition'}
_COMMAND = re.compile(r'[\w./@-]+(?: [\w./@-]+)* -- [\w./@-]+(?: [\w./@-]+)* -[a-zA-Z]+ [\w./@-]+', re.ASCII)
_COOKIE = re.compile(r'cookies?|onetrust|cookiebot|куки', re.I)
_LANDMARK = re.compile(r'(?:^|[\s_-])(header|footer|menu|navbar|nav|form)(?:$|[\s_-])', re.I)
_HIDDEN = re.compile(
    r'(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|'
    r'content-visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?)\s*(?:!important\s*)?(?:;|$)', re.I,
)
_DYNAMIC = re.compile(
    r'innerHTML|outerHTML|textContent|innerText|insertAdjacent|append\b|appendChild|'
    r'replaceChildren|document\.write|fetch\s*\(|XMLHttpRequest|createApp|hydrateRoot|'
    r'createRoot|__NEXT_DATA__|__NUXT__|setTimeout|DOMContentLoaded', re.I,
)
_ANALYTICS = re.compile(r'googletagmanager|google-analytics|mc\.yandex\.|/analytics\.js', re.I)


@dataclass
class ExtractedPage:
    text: str = ''
    links: list[str] = field(default_factory=list)
    locations: list[tuple[int, int, str]] = field(default_factory=list)
    dynamic: bool = False
    code_ranges: list[tuple[int, int]] = field(default_factory=list)
    # Только шаблонные участки, без пересечений. Вложенный блок разрывает интервал родителя.
    blocks: list[tuple[int, int, str]] = field(default_factory=list)


def _block_role(node: html.HtmlElement, role: str, in_article: bool) -> str:
    tag = node.tag
    if tag in {'div', 'section', 'aside', 'dialog', 'ul'}:
        marker = ' '.join(node.get(attr, '') for attr in ('id', 'class', 'aria-label'))
        if _COOKIE.search(marker) or (
            re.search(r'policy|consent|privacy', marker, re.I)
            and node.find('.//button') is not None
            and _COOKIE.search(node.text_content())
        ):
            return 'cookie'
        if not role and (match := _LANDMARK.search(marker)):
            role = match[1].lower()
    if tag in {'form', 'search'} or role in {'form', 'search'}:
        return 'form'
    if tag in {'nav', 'menu'} or role in {'navigation', 'menu', 'menubar', 'navbar', 'nav'}:
        return 'nav'
    if not in_article:
        if tag in {'header', 'footer'}:
            return tag
        if role in {'banner', 'contentinfo', 'header', 'footer'}:
            return _ROLES.get(role, role)
    return ''


@dataclass
class _Block:
    role: str
    signature: list[tuple] = field(default_factory=list)
    digest: str = ''

    def key(self) -> str:
        if not self.digest:
            data = repr((self.role, self.signature)).encode('utf-8')
            self.digest = blake2s(data, digest_size=12).hexdigest()
        return self.digest


def _is_shortcut(value: str) -> bool:
    named_key = False
    for key in re.split(r'\s*[+/]\s*|\s+', value):
        if _KEY.fullmatch(key):
            named_key = True
        elif not re.fullmatch(r'[a-zA-Z0-9]', key):
            return False
    return named_key


def extract_html(source: str, url: str) -> ExtractedPage:
    page = ExtractedPage()
    if not source.strip():
        return page
    root = html.document_fromstring(source)
    # Возможный перенос не добавляет пробела внутри слова.
    for marker in list(root.iter('wbr')):
        marker.drop_tag()
    for script in root.iter('script'):
        kind = script.get('type', '').lower().split(';')[0].strip()
        if kind not in {'', 'module', 'text/javascript', 'application/javascript'}:
            continue
        src = script.get('src', '')
        if (src and not _ANALYTICS.search(src)) or _DYNAMIC.search(script.text or ''):
            page.dynamic = True
            break
    body = root.find('body')
    if body is None:
        return page
    parts = []
    ranges: list[tuple[int, int, _Block]] = []
    line_break = False
    previous_block = None
    css_groups = set()
    css_labels = []

    def add(value: str | None, location: str, block: _Block | None) -> None:
        nonlocal line_break, previous_block
        text = ' '.join((value or '').replace('\u200b', '').split())
        if not text:
            return
        # Полуинтервалы [start, end) в итоговой строке, включая пробелы внутри блока.
        start = page.locations[-1][1] + 1 if parts else 0
        end = start + len(text)
        if block is not None:
            block.signature.append(('text', normalize('NFKC', text).casefold()))
            if ranges and ranges[-1][2] is block and ranges[-1][1] + 1 == start:
                ranges[-1] = (ranges[-1][0], end, block)
            else:
                ranges.append((start, end, block))
        if parts and page.locations[-1][2] == location:
            start = page.locations.pop()[0]
        page.locations.append((start, end, location))
        if parts:
            if previous_block is not block and 'A' <= text[0] <= 'Z' and parts[-1][-1].isascii():
                line_break = True
            parts.append('\n' if line_break else ' ')
        parts.append(text)
        previous_block = block
        line_break = False

    def visit(node: html.HtmlElement, location: str, block: _Block | None = None,
              in_article: bool = False, in_button: bool = False, reference: str = '') -> bool:
        """Возвращает True, если в поддереве есть видимая кнопка с текстом."""
        nonlocal line_break
        tag = node.tag
        if not isinstance(tag, str):
            return False  # Комментарии и инструкции обработки не имеют атрибутов HTML.
        kind = node.get('type', '').lower()
        if (tag in _SKIP or 'hidden' in node.attrib
                or node.get('aria-hidden', '').lower() == 'true'
                or _HIDDEN.search(node.get('style', ''))
                or (tag == 'input' and kind == 'hidden')
                or (tag == 'dialog' and 'open' not in node.attrib)):
            return False
        role = node.get('role', '').lower()
        in_button = in_button or tag == 'button' or role == 'button' or (
            tag == 'input' and kind in {'submit', 'button', 'reset', 'image'}
        )
        has_button = in_button
        first_part = len(parts)
        in_article = in_article or tag == 'article' or role == 'article'
        candidate = _block_role(node, role, in_article)
        explicit_form = tag == 'form' or role in {'form', 'search'}
        if candidate and (block is None or explicit_form or (
                block.role in {'header', 'footer', 'nav'} and candidate != block.role)):
            block = _Block(candidate)
        if block is not None:
            # Не включаем значения полей, активные CSS-классы пунктов меню и URL страницы.
            attrs = ()
            if tag in _CONTROLS or candidate == 'form':
                attrs = tuple(node.get(k, '').strip() for k in ('name', 'action', 'aria-label'))
                if candidate == 'form':
                    attrs += (node.get('id', ''), tuple(sorted(node.get('class', '').split())))
            block.signature.append((tag, role, kind, attrs))
        separate = tag in _HEADINGS or role == 'heading' or tag in {'br', 'pre', 'li'} or (
            tag in {'a', 'button'} and block is not None and block.role in {'nav', 'header', 'footer'}
        )
        line_break |= separate
        if tag in _CONTROLS:
            location = 'form'
        elif tag in {'header', 'footer', 'nav', 'main'}:
            location = tag
        else:
            location = _ROLES.get(role, location)
        css_label = None
        if tag == 'a':
            reference = ''
            href = node.get('href', '').strip()
            if href and not href.startswith('#'):
                try:
                    link = urljoin(url, href)
                    parsed = urlparse(link)
                    if parsed.scheme in {'http', 'https'}:
                        page.links.append(link)
                        match = _REFERENCE.search(parsed.path)
                        if match:
                            reference = match[1]
                            if match[0].startswith('/css/'):
                                css_label = _CSS_LABELS.get(reference)
                except ValueError:
                    pass  # Некорректная ссылка не должна прерывать разбор страницы.
        if tag == 'input' and kind in {'submit', 'button', 'reset'}:
            add(node.get('value'), location, block)
        elif tag == 'input' and kind == 'image':
            add(node.get('alt'), location, block)
        elif tag in {'input', 'textarea'} and not (node.text or node.get('value')):
            add(node.get('placeholder'), location, block)
        if tag == 'details' and 'open' not in node.attrib:
            summary = node.find('summary')
            if summary is not None:
                has_button |= visit(summary, location, block, in_article, in_button, reference)
        else:
            add(node.text, location, block)
            for child in node:
                has_button |= visit(child, location, block, in_article, in_button, reference)
                add(child.tail, location, block)
        # Проверяем элемент целиком, чтобы подсветка синтаксиса не дробила фразы.
        if not has_button and len(parts) > first_part and (
            tag in {'code', 'kbd'} or css_label or tag in _HEADINGS
            or (tag == 'span' and node.getparent().tag == 'li')
        ):
            value = ''.join(parts[first_part:]).strip()
            end = page.locations[-1][1]
            start = end - len(value)
            if tag == 'kbd':
                technical = _is_shortcut(value) and not is_known_label(value)
            elif tag == 'code':
                technical = (_CSS.fullmatch(value) or _COMMAND.fullmatch(value) or
                             (_CODE_TOKEN.fullmatch(value) and
                              (value == reference or not is_known_label(value))))
            elif css_label:
                technical = value == css_label
                if technical:
                    parent = node.getparent()
                    while parent is not None and parent.tag != 'section':
                        if parent.tag == 'li':
                            css_groups.add((parent, value))
                            break
                        parent = parent.getparent()
                    while parent is not None and parent.tag != 'section':
                        parent = parent.getparent()
                    if parent is not None and parent.get('id') == reference:
                        css_groups.add((parent, value))
            else:
                technical = False
                if value in _CSS_LABELS.values():
                    parent = node.getparent()
                    if parent.tag == ('li' if tag == 'span' else 'section'):
                        css_labels.append((parent, value, start, end))
            if technical:
                # Внешнее сочетание заменяет уже обработанные вложенные клавиши.
                while page.code_ranges and page.code_ranges[-1][0] >= start:
                    page.code_ranges.pop()
                page.code_ranges.append((start, end))
        if block is not None:
            block.signature.append(('/', tag))
        line_break |= separate
        return has_button and len(parts) > first_part

    visit(body, 'other')
    # Заголовок может встретиться раньше ссылки на статью в том же разделе.
    if css_labels:
        page.code_ranges.extend((a, b) for parent, value, a, b in css_labels
                                if (parent, value) in css_groups)
        # Подпись может уже содержать <code> с тем же или меньшим диапазоном.
        merged = []
        for start, end in sorted(page.code_ranges):
            if merged and start < merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        page.code_ranges = merged
    page.text = ''.join(parts)
    page.blocks = [(start, end, block.key()) for start, end, block in ranges]
    page.links = list(dict.fromkeys(page.links))
    return page
