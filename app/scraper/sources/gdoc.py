"""Leitura de Google Doc público via export txt (RF4/R3, spike F4).

``GET /document/d/<id>/export?format=txt`` sem auth devolve o texto completo
quando o Doc é compartilhado por link. Qualquer falha — HTTP não-200, corpo
vazio, página de login/HTML, erro do fetcher — vira ``GdocUnavailable``
nomeado (com ``code`` estável); nunca texto inventado ou parcial.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ..ports import Fetcher

_DOC_ID_RE = re.compile(r"/document/d/([A-Za-z0-9_-]+)")


class GdocUnavailable(RuntimeError):
    """Falha nomeada do export do Doc; ``code`` é estável para log/testes."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def doc_id_from_url(url: str) -> str | None:
    """Id do Doc de uma URL ``docs.google.com/document/d/<id>/…``; senão None."""
    if not url or not isinstance(url, str):
        return None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host != "docs.google.com" and not host.endswith(".docs.google.com"):
        return None
    match = _DOC_ID_RE.search(parsed.path)
    return match.group(1) if match else None


def export_url(doc_id: str) -> str:
    """URL de export txt (sem auth) para um id de Google Doc."""
    return f"https://docs.google.com/document/d/{doc_id}/export?format=txt"


def fetch_gdoc_text(url: str, fetcher: Fetcher) -> str:
    """Baixa o texto do Doc da URL (material) pela porta ``Fetcher``."""
    doc_id = doc_id_from_url(url)
    if not doc_id:
        raise GdocUnavailable(
            "gdoc_url_invalida", f"URL sem id de Google Doc (/document/d/<id>): {url!r}"
        )
    target = export_url(doc_id)
    try:
        response = fetcher.get(target)
    except Exception as exc:
        raise GdocUnavailable(
            "gdoc_falha_fetch",
            f"fetch do export txt falhou ({type(exc).__name__}): {target}",
        ) from exc
    if response.status != 200:
        raise GdocUnavailable(
            f"gdoc_http_{response.status}",
            f"export txt respondeu HTTP {response.status}: {target}",
        )
    try:
        text = response.text(encoding="utf-8-sig")
    except (UnicodeDecodeError, LookupError) as exc:
        raise GdocUnavailable(
            "gdoc_resposta_invalida", f"export txt não é texto utf-8: {target}"
        ) from exc
    if not text.strip():
        raise GdocUnavailable("gdoc_vazio", f"export txt vazio: {target}")
    if text.lstrip().startswith("<"):
        raise GdocUnavailable(
            "gdoc_login_ou_html",
            f"resposta HTML (login/erro), não o texto do Doc: {target}",
        )
    return text
