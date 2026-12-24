"""Adaptador YouTube do download F5: subprocesso ``yt-dlp`` injetável.

Espelha a porta já provada de ``factories/download/ytdlp.py`` (formato
``bv*+ba/b`` com merge mp4, teto ``res:1080``, pasta temporária ao lado do
destino) SEM importar factories/: aqui ``dest_tmp`` é o arquivo temporário
do stage, e o retorno é (bytes, sha1) em streaming. O runner é injetável
(``subprocess.run`` em produção, fake nos testes); timeout e formato são
constantes nomeadas e toda falha vira ``DownloadError`` com código.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Callable

from ..ports import DownloadError, DownloadRef, DownloadResult

FORMATO = "bv*+ba/b"  # melhor vídeo+áudio, com fallback p/ arquivo único
MERGE_FORMAT = "mp4"
MAX_RES = 1080  # lado menor em px (mesma semântica do download-episode)
YTDLP_TIMEOUT_S = 1800
_IGNORAR_SUFIXOS = {".json", ".part", ".ytdl", ".tmp"}
_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def _env_sem_proxy() -> dict[str, str]:
    """Env do subprocesso yt-dlp sem proxy: via proxy do ambiente o player API
    do YouTube responde 403 e só sobra storyboard (nenhum formato de vídeo)."""
    return {k: v for k, v in os.environ.items() if k not in _PROXY_VARS}


def url_canonica(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def build_command(url: str, out_template: str) -> list[str]:
    cmd = [
        "yt-dlp", "-f", FORMATO, "-S", f"res:{MAX_RES}",
        "--no-playlist", "--no-warnings", "--no-progress",
        "--write-info-json", "-o", out_template,
        "--merge-output-format", MERGE_FORMAT,
    ]
    if shutil.which("node"):
        # yt-dlp atual só habilita deno por padrão; sem JS runtime os formatos somem.
        cmd += ["--js-runtimes", "node"]
    return cmd + [url]


class YoutubeDownloader:
    """``Downloader`` p/ kind ``youtube`` via executável ``yt-dlp``."""

    def __init__(
        self,
        runner: Callable = subprocess.run,
        *,
        timeout_s: int = YTDLP_TIMEOUT_S,
    ):
        self._runner = runner
        self._timeout_s = timeout_s

    def download(self, ref: DownloadRef, dest_tmp: Path) -> DownloadResult:
        url = ref.url or (url_canonica(ref.video_id) if ref.video_id else "")
        if not url:
            raise DownloadError("sem_url", "episódio youtube sem URL nem video_id")
        dest_tmp = Path(dest_tmp)
        dest_tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest_tmp.parent / f".yt-dlp-{uuid.uuid4().hex[:12]}"
        tmp.mkdir()
        try:
            try:
                r = self._runner(
                    build_command(url, str(tmp / "dl.%(ext)s")),
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=self._timeout_s,
                    env=_env_sem_proxy(),
                )
            except FileNotFoundError as exc:
                raise DownloadError(
                    "yt_dlp_ausente", "executável yt-dlp não encontrado no PATH"
                ) from exc
            except subprocess.TimeoutExpired as exc:
                raise DownloadError(
                    "yt_dlp_timeout",
                    f"yt-dlp excedeu o timeout de {self._timeout_s}s",
                ) from exc
            except OSError as exc:
                raise DownloadError("yt_dlp_falhou", f"yt-dlp não executou: {exc}") from exc
            if r.returncode != 0:
                detalhe = (r.stderr or r.stdout or "")[-400:]
                raise DownloadError(
                    "yt_dlp_falhou", f"yt-dlp falhou (código {r.returncode}): {detalhe}"
                )
            candidatos = [
                p for p in tmp.iterdir()
                if p.suffix.lower() not in _IGNORAR_SUFIXOS
                and not p.name.endswith(".info.json")
            ]
            if not candidatos:
                raise DownloadError(
                    "yt_dlp_sem_arquivo", "yt-dlp terminou sem gerar arquivo de vídeo"
                )
            fonte = max(candidatos, key=lambda p: p.stat().st_size)
            hasher = hashlib.sha1()
            total = 0
            with fonte.open("rb") as origem, dest_tmp.open("wb") as destino:
                while True:
                    chunk = origem.read(1024 * 1024)
                    if not chunk:
                        break
                    destino.write(chunk)
                    hasher.update(chunk)
                    total += len(chunk)
                destino.flush()
                os.fsync(destino.fileno())
            return DownloadResult(bytes=total, sha1=hasher.hexdigest())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
