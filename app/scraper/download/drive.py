"""Adaptador Drive do download F5: arquivo por id via ``uc?export=download``.

Sem dependência de biblioteca de Drive: HTTP stdlib injetável (``opener``,
ver ``_http``). Arquivo grande pede confirmação de vírus — a página HTML de
confirmação (formulário com hidden ``confirm``) é detectada nos primeiros
bytes, o token é extraído e um segundo GET em
``drive.usercontent.google.com/download`` baixa o arquivo de fato. Pegar só
o primeiro bloco (e descartá-lo nesse caminho) evita montar o arquivo
inteiro em memória; arquivo direto grava o bloco como prefixo do stream.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

from ..ports import DownloadError, DownloadRef, DownloadResult
from ._http import TIMEOUT_S, Opener, abrir, content_type, garantir_ok, gravar_stream, opener_padrao

__all__ = ["DriveDownloader", "TIMEOUT_S"]

_PEAK = 262144  # bytes espiados p/ decidir confirmação (descartados se HTML)
_CONFIRM_RES = (
    re.compile(r"""name=["']confirm["'][^>]*?value=["']([^"']+)["']"""),
    re.compile(r"""value=["']([^"']+)["'][^>]*?name=["']confirm["']"""),
)
_ID_RE = re.compile(r"""name=["']id["'][^>]*?value=["']([^"']+)["']""")


def url_direta(video_id: str) -> str:
    return f"https://drive.google.com/uc?export=download&id={quote(video_id)}"


def url_confirmacao(video_id: str, token: str) -> str:
    return (
        "https://drive.usercontent.google.com/download"
        f"?id={quote(video_id)}&export=download&confirm={quote(token)}"
    )


def _token_confirmacao(html: str) -> tuple[str, str] | None:
    """(confirm, id do formulário) da página de confirmação, se houver."""
    token = ""
    for padrao in _CONFIRM_RES:
        m = padrao.search(html)
        if m:
            token = m.group(1)
            break
    if not token:
        return None
    m_id = _ID_RE.search(html)
    return token, (m_id.group(1) if m_id else "")


class DriveDownloader:
    """``Downloader`` p/ kind ``drive`` (arquivo; pasta não é episódio)."""

    def __init__(self, opener: Opener = opener_padrao, *, timeout_s: int = TIMEOUT_S):
        self._opener = opener
        self._timeout_s = timeout_s

    def download(self, ref: DownloadRef, dest_tmp: Path) -> DownloadResult:
        video_id = ref.video_id
        if not video_id:
            raise DownloadError("sem_id", "episódio drive sem video_id")
        dest_tmp = Path(dest_tmp)
        with abrir(self._opener, url_direta(video_id), self._timeout_s) as resp:
            garantir_ok(resp)
            primeiro = resp.read(_PEAK)
            tipo = content_type(resp)
            eh_html = "text/html" in tipo or (
                not tipo and primeiro.lstrip()[:1] == b"<"
            )
            if not eh_html:
                return gravar_stream(resp, dest_tmp, prefixo=primeiro)
            achado = _token_confirmacao(primeiro.decode("utf-8", errors="replace"))
            if achado is None:
                raise DownloadError(
                    "drive_confirmacao_ausente",
                    "resposta HTML sem token de confirmação (arquivo não "
                    "compartilhado publicamente ou página de login?)",
                )
            token, id_form = achado
            url2 = url_confirmacao(id_form or video_id, token)
        with abrir(self._opener, url2, self._timeout_s) as resp2:
            garantir_ok(resp2)
            primeiro2 = resp2.read(_PEAK)
            tipo2 = content_type(resp2)
            if "text/html" in tipo2 or (
                not tipo2 and primeiro2.lstrip()[:1] == b"<"
            ):
                raise DownloadError(
                    "drive_confirmacao_ausente",
                    "confirmação do Drive não baixou o arquivo (segunda "
                    "resposta também é HTML); nada foi gravado como vídeo",
                )
            return gravar_stream(resp2, dest_tmp, prefixo=primeiro2)
