"""Porta e adaptador de download (yt-dlp), SEM nada de campanha: quem chama decide o destino.

`Downloader` é a porta (contrato); `YtDlp` é o adaptador que chama o executável `yt-dlp` por subprocess (o projeto não usa o módulo Python).
Episódio (`episode.py`) e asset (`asset.py`) usam esta mesma porta, então trocar de ferramenta ou simular nos testes é trocar UM objeto.

Escrita segura: o yt-dlp grava numa pasta `.tmp-<id>` ao lado do destino; só depois de baixar, o arquivo é movido com `os.rename`
(no Windows falha se o destino existe, então nunca sobrescreve em silêncio). A pasta temporária some no `finally`.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

_SKIP = {".json", ".part", ".ytdl", ".tmp"}
_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def _env_sem_proxy() -> dict[str, str]:
    """Env do subprocesso yt-dlp sem proxy: via proxy do ambiente o player API
    do YouTube responde 403 e só sobra storyboard (nenhum formato de vídeo)."""
    return {k: v for k, v in os.environ.items() if k not in _PROXY_VARS}


@dataclass(frozen=True)
class Request:
    url: str
    video_only: bool = False
    max_res: int = 1080                              # LADO MENOR em px (yt-dlp `res`): vídeo vertical 1080x1920 é res 1080; `height<=1080` o excluiria e entregaria 608x1080
    section: tuple[float, float] | None = None      # (início_s, fim_s) na fonte; recorte exato (recodifica nos cortes)
    merge: str = "mp4"


@dataclass
class Result:
    file: Path
    info: dict = field(default_factory=dict)         # info.json do yt-dlp (título, canal, id, webpage_url, extractor, upload_date...)


class Downloader(Protocol):
    def fetch(self, req: Request, dest_dir: Path, name: str) -> Result: ...


def build_command(req: Request, out_template: str) -> list[str]:
    fmt = "bv*" if req.video_only else "bv*+ba/b"
    cmd = ["yt-dlp", "-f", fmt, "-S", f"res:{req.max_res}", "--no-playlist", "--no-warnings", "--no-progress", "--write-info-json", "-o", out_template]
    if shutil.which("node"):
        # yt-dlp atual só habilita deno por padrão; sem JS runtime os formatos somem.
        cmd += ["--js-runtimes", "node"]
    if not req.video_only:
        cmd += ["--merge-output-format", req.merge]
    if req.section:
        a, b = req.section
        cmd += ["--download-sections", f"*{a:g}-{b:g}", "--force-keyframes-at-cuts"]
    return cmd + [req.url]


class YtDlp:
    def __init__(self, runner: Callable = subprocess.run, timeout: int = 1800):
        self.runner, self.timeout = runner, timeout

    def fetch(self, req: Request, dest_dir: Path, name: str) -> Result:
        """Baixa `req` e entrega em `dest_dir/<name><ext>`. `name` sem extensão. Recusa sobrescrever."""
        dest_dir.mkdir(parents=True, exist_ok=True)
        tmp = dest_dir / f".tmp-{uuid.uuid4().hex[:8]}"
        tmp.mkdir()
        try:
            r = self.runner(build_command(req, str(tmp / "dl.%(ext)s")), capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=self.timeout, env=_env_sem_proxy())
            if r.returncode != 0:
                raise SystemExit(f"yt-dlp falhou (código {r.returncode}): {(r.stderr or r.stdout or '')[-400:]}")
            vids = [p for p in tmp.iterdir() if p.suffix.lower() not in _SKIP and not p.name.endswith(".info.json")]
            if not vids:
                raise SystemExit("yt-dlp terminou sem gerar arquivo de vídeo")
            vid = max(vids, key=lambda p: p.stat().st_size)
            final = dest_dir / f"{name}{vid.suffix.lower()}"
            if final.exists():
                raise SystemExit(f"já existe: {final} (não sobrescrevo; apague você mesmo ou use outro nome)")
            info_p = tmp / "dl.info.json"
            info = json.loads(info_p.read_text(encoding="utf-8")) if info_p.exists() else {}
            os.rename(vid, final)
            return Result(final, info)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
