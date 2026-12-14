"""Adaptador Dropbox do download F5: URL compartilhada com ``dl=1``.

Módulo próprio (ruling F5) porque o contrato difere do Drive: o id sozinho
não reconstrói nada — ``/scl/fi/<id>/<arquivo>`` exige o path completo, que
vem de ``Episode.url`` sanitizada pelo extractor. Sem URL é erro nomeado
``sem_url`` SEM tocar a rede. O stream HTTP é o de ``_http`` (mesma peek-free
gravação em streaming usada pelo Drive).
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from ..ports import DownloadError, DownloadRef, DownloadResult
from ._http import TIMEOUT_S, Opener, baixar_url, opener_padrao

__all__ = ["DropboxDownloader", "TIMEOUT_S", "url_download"]


def url_download(url: str) -> str:
    """Mesma URL compartilhada, forçando ``dl=1`` (download direto)."""
    parsed = urlparse(url)
    pares = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
             if k.lower() != "dl"]
    pares.append(("dl", "1"))
    return urlunparse(parsed._replace(query=urlencode(pares)))


class DropboxDownloader:
    """``Downloader`` p/ kind ``dropbox`` via HTTP stdlib injetável."""

    def __init__(self, opener: Opener = opener_padrao, *, timeout_s: int = TIMEOUT_S):
        self._opener = opener
        self._timeout_s = timeout_s

    def download(self, ref: DownloadRef, dest_tmp: Path) -> DownloadResult:
        if not ref.url:
            raise DownloadError(
                "sem_url",
                "episódio dropbox sem URL de origem (path completo é "
                "obrigatório; o id sozinho não reconstrói o link)",
            )
        return baixar_url(
            self._opener, url_download(ref.url), Path(dest_tmp),
            timeout_s=self._timeout_s,
        )
