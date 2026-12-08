"""Download de asset (B-roll) para UM clipe: `cortes/C##/assets/<slug>-<id>-<t0>s.<ext>`; sidecar `video-meta/1` e folha de quadros ficam em `cortes/C##/assets/_manifest/` (assets/ só com vídeos).

Usa a mesma porta do episódio (`ytdlp.Downloader`). O sidecar reaproveita os blocos `fonte`/`defaults`/`visual` de `assets/meta.py`:
`visual.logos`/`ia_gerado` nascem NULOS (ninguém olhou ainda) e `lido_por` vazio: o pré-voo avisa `broll_nao_revisado` até alguém ler a folha de
quadros (`_manifest/<arquivo>.frames.jpg`) e preencher. Não existe detector automático de logo. Só vídeo (sem áudio): o render descarta o áudio do B-roll.
Ordem de escrita: baixa em tmp -> ffprobe + sha1 -> vídeo -> folha de quadros -> sidecar por último (sidecar ausente = pré-voo pega).
"""
from __future__ import annotations

import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Callable

from core.atomicio import write_json
from core.hashing import sha1_file
from core.paths import Campaign
from core.settings import load as settings
from core.cliplayout import clip_dir, parse_clip_ref

from ..assets import manifest as AM
from .ytdlp import Downloader, Request, YtDlp

DUR_MAX_S = 20.0            # teto do trecho baixado (o uso no clipe é ainda menor: ver preflight.BROLL_MAX_S)
SCHEMA = "video-meta/1"


def validar_clip(valor: str) -> str:
    v = str(valor or "").strip()
    # Validação básica: não pode ser caminho, não pode ter separadores perigosos
    if not v or v in (".", "..") or ".." in Path(v).parts or "/" in v or "\\" in v:
        raise SystemExit(f"--clip {valor!r} inválido: use C01, 1, 001 ou '001 Título'")
    return v


def slug(texto: str, n: int = 40) -> str:
    return (re.sub(r"[^a-z0-9]+", "-", (texto or "asset").lower()).strip("-")[:n].strip("-")) or "asset"


def assets_dir(c: Campaign, clip: str) -> Path:
    try:
        cr = parse_clip_ref(c.root, clip)
    except SystemExit as e:
        raise SystemExit(f"--clip {clip!r}: {e}")
    return clip_dir(c, cr.folder.name) / settings().naming.clipes["assets"]


def manifest_dir(video: Path) -> Path:
    return video.parent / settings().naming.clipes["manifesto"]


def sidecar_path(video: Path) -> Path:
    return manifest_dir(video) / f"{video.name}.meta.json"


def frames_path(video: Path) -> Path:
    return manifest_dir(video) / f"{video.name}.frames.jpg"


def sheet_grid(dur_s: float | None, max_cols: int = 6) -> tuple[int, int, int]:
    """(colunas, linhas, quadros) de uma folha de 1 quadro/s sem faixa preta sobrando: só as linhas necessárias."""
    n = max(1, min(int(round(dur_s)) if dur_s else 24, 24))
    cols = min(n, max_cols)
    return cols, -(-n // cols), n


def sheet(video: Path, out: Path, runner: Callable = subprocess.run, dur_s: float | None = None) -> bool:
    """Folha de quadros (1/s) para quem revisa ler o que aparece e se há logo, com a grade do tamanho do trecho (sem faixa preta). Altura 400 px por quadro
    (legível em vertical). Falha = sem folha, não derruba o download."""
    cols, rows, n = sheet_grid(dur_s)
    r = runner(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", f"fps=1,scale=-2:400,tile={cols}x{rows}", "-frames:v", "1", str(out)],
               capture_output=True, text=True, timeout=120)
    return r.returncode == 0 and out.exists()


def build_meta(url: str, info: dict, start: float, dur: float, real: dict, sha1: str, note: str) -> dict:
    canal = info.get("channel") or info.get("uploader", "")
    return {
        "schema": SCHEMA,
        "fonte": {"site": info.get("extractor_key") or info.get("extractor", ""), "pagina": info.get("webpage_url") or url, "titulo": info.get("title", ""),
                  "canal": canal, "data_upload": info.get("upload_date", ""), "baixado_em": datetime.now().isoformat(timespec="seconds")},
        "trecho": {"pedido": {"start_s": start, "dur_s": dur}, "real": {"dur_s": real.get("duracao_s")}},
        "tecnico": {"dur_s": real.get("duracao_s"), "w": real.get("largura"), "h": real.get("altura"), "sha1": sha1},
        "defaults": {"licenca": "terceiros", "ia_gerado": None},
        "credito": f"{canal} — {info.get('title', '')} ({info.get('webpage_url') or url})".strip(" —"),
        "visual": {"acao": note, "tags": [], "cena": "", "enquadramento": "", "pessoas": None, "foco": {"x": 0.5, "y": 0.5}, "logos": None,
                   "textos": "", "energia": "", "tom": [], "cor": "", "sensivel": "", "lido_por": ""},
    }


def download_asset(c: Campaign, clip: str, url: str, start: float, dur: float, note: str = "", dl: Downloader | None = None,
                   runner: Callable = subprocess.run) -> dict:
    if not (0 < dur <= DUR_MAX_S):
        raise SystemExit(f"--dur {dur} fora de (0, {DUR_MAX_S:g}] s: baixe só o trecho que vai usar")
    if start < 0:
        raise SystemExit("--start não pode ser negativo")
    dest = assets_dir(c, clip)
    # o nome final depende do título, só conhecido depois de baixar: baixa com nome provisório e renomeia sem sobrescrever
    prov = f"asset-{abs(hash((url, start))) % 10**8}"
    res = (dl or YtDlp()).fetch(Request(url, video_only=True, section=(start, start + dur)), dest, prov)
    final = dest / f"{slug(res.info.get('title', ''))}-{res.info.get('id', 'x')}-{start:g}s{res.file.suffix}"
    if final.exists():
        res.file.unlink()
        raise SystemExit(f"já existe: {final} (não sobrescrevo)")
    res.file.rename(final)
    real = AM.probe(final)
    sha1 = sha1_file(final)
    manifest_dir(final).mkdir(exist_ok=True)
    fr = frames_path(final)
    sheet(final, fr, runner, real.get("duracao_s"))
    write_json(sidecar_path(final), build_meta(url, res.info, start, dur, real, sha1, note), indent=1)      # por último: sem sidecar = o pré-voo pega
    return {"arquivo": final, "dur_s": real.get("duracao_s"), "sheet": fr, "sidecar": sidecar_path(final)}
