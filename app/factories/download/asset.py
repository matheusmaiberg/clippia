"""Download de asset (B-roll) por episódio: `<campanha>/assets/<ep>/broll/<slug>-<id>-<t0>s.<ext>`;
sidecar `video-meta/1` e folha de quadros em `<campanha>/assets/<ep>/_manifest/`;
manifesto por episódio em `<campanha>/assets/<ep>/_manifest/manifesto.json` com `usado_em: [clip_refs]`.

Usa a mesma porta do episódio (`ytdlp.Downloader`). O sidecar reaproveita os blocos `fonte`/`defaults`/`visual` de `assets/meta.py`:
`visual.logos`/`ia_gerado` nascem NULOS (ninguém olhou ainda) e `lido_por` vazio: o pré-voo avisa `broll_nao_revisado` até alguém ler a folha de
quadros (`_manifest/<arquivo>.frames.jpg`) e preencher. Não existe detector automático de logo. Só vídeo (sem áudio): o render descarta o áudio do B-roll.
Ordem de escrita: baixa em tmp -> ffprobe + sha1 -> vídeo -> folha de quadros -> sidecar por último -> atualiza manifesto do episódio (sidecar ausente = pré-voo pega).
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
from core.cliplayout import (
    parse_clip_ref, episode_assets_dir, episode_manifest_dir,
    asset_file_name, load_episode_manifest, save_episode_manifest, register_asset_use
)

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
    """
    Baixa asset para o episódio do clipe.
    
    Args:
        c: Campanha
        clip: Referência do clipe (C01, 1, 001, '001 Título')
        url: URL do vídeo fonte
        start: Início do trecho em segundos
        dur: Duração do trecho em segundos
        note: Nota sobre o que aparece no trecho (rascunho para visual.acao)
        dl: Downloader customizado (para testes)
        runner: Função para rodar comandos (para testes)
    
    Returns:
        Dict com arquivo, dur_s, sheet, sidecar, sha1, episode
    """
    if not (0 < dur <= DUR_MAX_S):
        raise SystemExit(f"--dur {dur} fora de (0, {DUR_MAX_S:g}] s: baixe só o trecho que vai usar")
    if start < 0:
        raise SystemExit("--start não pode ser negativo")
    
    # Resolver clipe para obter o episódio
    cr = parse_clip_ref(c.root, clip)
    clip_folder = cr.folder                     # sem mkdir (`clip_dir` criaria pasta vazia para um --clip errado)
    if not clip_folder.is_dir():
        raise SystemExit(f"--clip {clip!r}: o clipe não existe ({clip_folder}); crie/monte o clipe antes de baixar B-roll")
    
    # Obter episódio do clip.json (precisa ler o clip.json)
    episode = ""
    metadados = settings().naming.clipes["metadados"]
    fontes_dir = clip_folder / metadados
    clip_json_path = None
    # Procurar clip.json na versão mais recente
    for v_dir in sorted(fontes_dir.glob("*"), reverse=True):
        if v_dir.is_dir():
            cand = v_dir / "clip.json"
            if cand.exists():
                clip_json_path = cand
                break
    if not clip_json_path:
        cand = fontes_dir / "clip.json"
        if cand.exists():
            clip_json_path = cand
    
    if clip_json_path:
        spec = read_json(clip_json_path)
        episode = spec.get("episode", "")
    
    if not episode:
        raise SystemExit("não foi possível determinar o episódio do clipe (clip.json sem episode)")
    
    # Destino: assets/<ep>/broll/
    broll_dir = episode_assets_dir(c.root, episode)
    broll_dir.mkdir(parents=True, exist_ok=True)
    
    # Baixar com nome provisório
    prov = f"asset-{abs(hash((url, start))) % 10**8}"
    res = (dl or YtDlp()).fetch(Request(url, video_only=True, section=(start, start + dur)), broll_dir, prov)
    
    # Nome final: <slug>-<id>-<t0>s.<ext>
    final_name = asset_file_name(
        slug(res.info.get('title', '')),
        res.info.get('id', 'x'),
        start,
        res.file.suffix
    )
    final = broll_dir / final_name
    
    if final.exists():
        res.file.unlink()
        raise SystemExit(f"já existe: {final} (não sobrescrevo)")
    
    res.file.rename(final)
    
    # Probe e SHA1
    real = AM.probe(final)
    sha1 = sha1_file(final)
    
    # Manifesto do episódio
    manifest_dir = episode_manifest_dir(c.root, episode)
    manifest_dir.mkdir(parents=True, exist_ok=True)
    
    # Folha de quadros
    frames_file = manifest_dir / f"{final.name}.frames.jpg"
    sheet(final, frames_file, runner, real.get("duracao_s"))
    
    # Sidecar
    sidecar_file = manifest_dir / f"{final.name}.meta.json"
    write_json(sidecar_file, build_meta(url, res.info, start, dur, real, sha1, note), indent=1)
    
    # Atualizar manifesto do episódio com o novo asset
    ep_manifest = load_episode_manifest(c.root, episode)
    asset_id = f"asset:{sha1[:12]}"
    ep_manifest["itens"][sha1] = {
        "arquivo": final.name,
        "sha1": sha1,
        "dur_s": real.get("duracao_s"),
        "w": real.get("largura"),
        "h": real.get("altura"),
        "sidecar": sidecar_file.name,
        "frames": frames_file.name,
        "usado_em": [],
        "baixado_em": datetime.now().isoformat(timespec="seconds"),
        "note": note,
        "url": url,
        "video_id": res.info.get('id', ''),
        "title": res.info.get('title', ''),
    }
    save_episode_manifest(c.root, episode, ep_manifest)
    
    # Se --clip foi passado, registrar uso no manifesto
    # (o clip_ref já é o parâmetro clip)
    register_asset_use(c.root, episode, sha1, cr.folder.name)
    
    return {
        "arquivo": final,
        "dur_s": real.get("duracao_s"),
        "sheet": frames_file,
        "sidecar": sidecar_file,
        "sha1": sha1,
        "episode": episode,
        "asset_id": asset_id
    }


def read_json(path: Path) -> dict:
    import json
    return json.loads(path.read_text(encoding="utf-8"))