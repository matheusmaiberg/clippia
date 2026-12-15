"""HTTP em streaming p/ Drive/Dropbox (F5), sem montar o arquivo em memória.

O ``opener`` injetável tem a assinatura de ``urllib.request.urlopen``:
``opener(url, timeout=...)`` devolvendo um contexto com ``read(n)``,
``headers`` e ``status`` (real ou fake de teste). Falha vira
``DownloadError`` nomeado — nunca traceback cru nem corpo inteiro em RAM.
"""
from __future__ import annotations

import hashlib
import http.client
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from ..ports import DownloadError, DownloadResult

TIMEOUT_S = 1800  # por operação de socket; arquivo grande não é timeout total
_CHUNK = 1024 * 1024

Opener = Callable[..., object]


def opener_padrao(url: str, timeout: float | None = None):
    """``urlopen`` real, com o timeout nomeado do módulo."""
    return urllib.request.urlopen(url, timeout=TIMEOUT_S if timeout is None else timeout)


def _status(resp) -> int | None:
    status = getattr(resp, "status", None) or getattr(resp, "code", None)
    return int(status) if isinstance(status, int) else None


def garantir_ok(resp) -> None:
    status = _status(resp)
    if status is not None and status != 200:
        raise DownloadError(f"http_{status}", f"HTTP {status} ao baixar o arquivo")


def content_type(resp) -> str:
    headers = getattr(resp, "headers", None)
    if headers is None and callable(getattr(resp, "info", None)):
        headers = resp.info()
    if headers is None:
        return ""
    for chave in ("Content-Type", "content-type"):
        try:
            valor = headers.get(chave)  # type: ignore[attr-defined]
        except Exception:  # pragma: não deve ocorrer com mapping/urllib
            valor = None
        if valor:
            return str(valor).lower()
    try:
        itens = headers.items()  # type: ignore[attr-defined]
    except Exception:  # pragma: não deve ocorrer
        return ""
    for chave, valor in itens:
        if str(chave).lower() == "content-type":
            return str(valor).lower()
    return ""


def abrir(opener: Opener, url: str, timeout_s: int) -> object:
    """Abre ``url`` via opener injetável; erro de rede vira código nomeado."""
    try:
        return opener(url, timeout=timeout_s)
    except urllib.error.HTTPError as exc:
        raise DownloadError(f"http_{exc.code}", f"HTTP {exc.code} ao baixar o arquivo") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DownloadError("http_falha", f"falha de rede ao baixar o arquivo: {exc}") from exc


def gravar_stream(resp, dest_tmp: Path, prefixo: bytes = b"") -> DownloadResult:
    """Grava a resposta em ``dest_tmp`` (streaming + fsync), devolve bytes/sha1."""
    dest_tmp = Path(dest_tmp)
    dest_tmp.parent.mkdir(parents=True, exist_ok=True)
    hasher = hashlib.sha1()
    total = 0
    try:
        with dest_tmp.open("wb") as fh:
            def escrever(chunk: bytes) -> None:
                nonlocal total
                fh.write(chunk)
                hasher.update(chunk)
                total += len(chunk)

            if prefixo:
                escrever(prefixo)
            while True:
                chunk = resp.read(_CHUNK)
                if not chunk:
                    break
                escrever(chunk)
            fh.flush()
            os.fsync(fh.fileno())
    except (OSError, http.client.HTTPException) as exc:
        raise DownloadError("http_falha", f"falha ao gravar o download: {exc}") from exc
    return DownloadResult(bytes=total, sha1=hasher.hexdigest())


def baixar_url(
    opener: Opener, url: str, dest_tmp: Path, *, timeout_s: int = TIMEOUT_S
) -> DownloadResult:
    """GET simples (redirects do opener real inclusos) gravando em ``dest_tmp``."""
    with abrir(opener, url, timeout_s) as resp:
        garantir_ok(resp)
        return gravar_stream(resp, Path(dest_tmp))
