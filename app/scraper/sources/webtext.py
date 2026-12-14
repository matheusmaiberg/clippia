"""Leitura de página pública de regras como texto (RF4, F4).

Fetch simples pela porta ``Fetcher`` + strip HTML→texto via ``html.parser``
(stdlib): ``script``, ``style`` e ``head`` são ignorados; elementos de bloco
viram quebra de linha; o ``href`` de links http(s) é anexado ao texto do link
entre parênteses (senão URL de episódio só no atributo se perderia). Falha
(HTTP não-200, texto vazio, erro do fetcher/decodificação) vira
``WebtextUnavailable`` nomeado, nunca texto inventado.
"""
from __future__ import annotations

from html.parser import HTMLParser

from ..ports import Fetcher

_SKIP_TAGS = {"script", "style", "head"}
_BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt",
    "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "li", "ol", "p",
    "section", "table", "tr", "ul",
}


class WebtextUnavailable(RuntimeError):
    """Falha nomeada da página de regras; ``code`` é estável para log/testes."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        self._skip_depth = 0
        self._anchors: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag in _BLOCK_TAGS:
            self.chunks.append("\n")
        if tag == "a":
            href = dict(attrs).get("href") or ""
            self._anchors.append(href if href.startswith(("http://", "https://")) else "")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag in _BLOCK_TAGS:
            self.chunks.append("\n")
        if tag == "a" and self._anchors:
            href = self._anchors.pop()
            if href:
                self.chunks.append(f" ({href})")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.chunks.append(data)


def strip_html(html: str) -> str:
    """Texto visível do HTML: sem script/style/head, uma linha por bloco."""
    parser = _TextExtractor()
    parser.feed(html or "")
    parser.close()
    lines = [line.strip() for line in "".join(parser.chunks).splitlines()]
    return "\n".join(line for line in lines if line)


def fetch_webtext(url: str, fetcher: Fetcher) -> str:
    """Baixa a página e devolve o texto visível; falha vira erro nomeado."""
    try:
        response = fetcher.get(url)
    except Exception as exc:
        raise WebtextUnavailable(
            "webtext_falha_fetch",
            f"fetch da página falhou ({type(exc).__name__}): {url}",
        ) from exc
    if response.status != 200:
        raise WebtextUnavailable(
            f"webtext_http_{response.status}",
            f"página respondeu HTTP {response.status}: {url}",
        )
    try:
        body = response.text(encoding="utf-8-sig")
    except (UnicodeDecodeError, LookupError) as exc:
        raise WebtextUnavailable(
            "webtext_resposta_invalida", f"página não é texto utf-8: {url}"
        ) from exc
    text = strip_html(body)
    if not text.strip():
        raise WebtextUnavailable("webtext_vazio", f"página sem texto visível: {url}")
    return text
