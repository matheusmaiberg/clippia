"""Download de asset (B-roll) por episódio: `<campanha>/assets/<ep>/broll/<slug>-<id>-<t0>s.<ext>`;
metadados embutidos no manifesto do episódio (`episode-assets/2`, chaves em inglês, ver `assets/schema.py`) e folha de quadros
em `<campanha>/assets/<ep>/_manifest/`. NÃO existe sidecar `.meta.json`.

Usa a mesma porta do episódio (`ytdlp.Downloader`). Depois da folha de quadros (`_manifest/<arquivo>.frames.jpg`),
a visão (modelo NVIDIA, `factories.assets.describe`) lê a FOLHA e preenche `visual` (em inglês) com
`read_by = "<modelo> <data>"` — falha de visão (sem chave, rede, parse) vira aviso e o item segue com visual
vazio. `ai_generated` nasce FALSE (download é sempre footage real, nunca gerado por IA); o humano revisa
`visual.sensitive`/`read_by`. Não existe detector automático de logo. Só vídeo (sem áudio): o render descarta o áudio do B-roll.
Ordem de escrita: baixa em tmp -> ffprobe + sha1 -> vídeo -> folha de quadros -> descrição por visão da folha (não bloqueante)
-> grava o manifesto do episódio com os metadados no item -> atualiza a projeção do catálogo pela porta de
assets (RF5 do PRD broll-biblioteca; sem mover arquivo de mídia).
"""
from __future__ import annotations

import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Callable

from core.hashing import sha1_file
from core.paths import Campaign, roots
from core.settings import load as settings
from core.cliplayout import (
    parse_clip_ref, episode_assets_dir, episode_manifest_dir,
    asset_file_name, load_episode_manifest, save_episode_manifest, register_asset_use
)

from ..assets import api
from .ytdlp import Downloader, Request, YtDlp

DUR_MAX_S = 20.0            # teto do trecho baixado (o uso no clipe é ainda menor: ver preflight.BROLL_MAX_S)
SCHEMA = "video-meta/2"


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
    """Folha de quadros (1/s) para quem revisa ler o que aparece, com a grade do tamanho do trecho (sem faixa preta). Altura 400 px por quadro
    (legível em vertical). Falha = sem folha, não derruba o download."""
    cols, rows, n = sheet_grid(dur_s)
    r = runner(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", f"fps=1,scale=-2:400,tile={cols}x{rows}", "-frames:v", "1", str(out)],
               capture_output=True, text=True, timeout=120)
    return r.returncode == 0 and out.exists()


def build_meta(url: str, info: dict, start: float, dur: float, real: dict, sha1: str, note: str) -> dict:
    """Blocos de metadados (video-meta/2) para embutir no item do manifesto. O `visual` nasce vazio (só a nota como rascunho de `description`, em inglês)."""
    canal = info.get("channel") or info.get("uploader", "")
    m = {
        "schema": SCHEMA,
        "source": {"site": info.get("extractor_key") or info.get("extractor", ""), "page": info.get("webpage_url") or url, "title": info.get("title", ""),
                   "channel": canal, "upload_date": info.get("upload_date", ""), "downloaded_at": datetime.now().isoformat(timespec="seconds")},
        "clip": {"requested": {"start_s": start, "dur_s": dur}, "actual": {"duration_s": real.get("duration_s")}},
        "technical": {"duration_s": real.get("duration_s"), "width": real.get("width"), "height": real.get("height"), "sha1": sha1},
        "defaults": {"license": "third-party", "ai_generated": False},
        "credit": f"{canal} — {info.get('title', '')} ({info.get('webpage_url') or url})".strip(" —"),
        "visual": {"description": note, "tags": []},
    }
    return api.schema.normalize_video_meta(m)


def default_describer(frames_file: Path) -> tuple[dict | None, str | None]:
    """Folha de quadros -> (bloco `visual` v2 em inglês com `read_by`, mensagem de erro) via modelo de visão NVIDIA
    (`factories.assets.describe.describe_image`; cache L1 por sha1 da folha em params image_sha1).
    Levanta exceção de chave/rede/cliente — quem chama trata como aviso não bloqueante."""
    from datetime import date
    from core import prompt_store
    from ..assets import api
    prompt = prompt_store.load(api.describe.PROMPT_ID)
    client, _catalogo, _chave = api.describe.make_client(api.describe.DEFAULT_MODEL)
    bloco, err, _reqs = api.describe.describe_image(client, frames_file, model=api.describe.DEFAULT_MODEL, prompt=prompt, today=date.today().isoformat())
    return bloco, err


def _video_id_da_url(url: str) -> str:
    m = re.search(r"(?:v=|shorts/|youtu\.be/|embed/)([A-Za-z0-9_-]{6,20})", url or "")
    return m.group(1) if m else ""


def _asset_existente(c: Campaign, episode: str, url: str, start: float, dur: float, *, exigir_read_by: bool) -> dict | None:
    """Item já baixado neste episódio com a mesma fonte+trecho (±0,2 s) e arquivo presente, ou None.

    Com ``exigir_read_by=True`` só volta item descrito (reuso sem rede); com False, só o item cuja
    visão falhou (`visual.read_by` vazio) — base do retry que redescreve em vez de "já existe"."""
    vid = _video_id_da_url(url)
    try:
        itens = load_episode_manifest(c.root, episode).get("items") or {}
    except Exception:
        return None
    broll_dir = episode_assets_dir(c.root, episode)
    man_dir = episode_manifest_dir(c.root, episode)
    for sha, it in itens.items():
        it = it or {}
        mesmo = (vid and str(it.get("video_id") or "") == vid) or (url and str(it.get("url") or "") == url)
        if not mesmo:
            continue
        req = ((it.get("clip") or {}).get("requested") or {})
        s0 = req.get("start_s", it.get("src_start"))
        d0 = req.get("dur_s")
        if s0 is None or d0 is None:
            continue
        if abs(float(s0) - float(start)) > 0.05 or abs(float(d0) - float(dur)) > 0.2:
            continue
        visual = it.get("visual") or {}
        tem_read_by = bool(str(visual.get("read_by") or "").strip())
        if tem_read_by != exigir_read_by:
            continue
        arquivo = it.get("file") or ""
        final = broll_dir / arquivo
        if not arquivo or not final.is_file():
            continue
        return {"sha1": str(sha), "arquivo": final, "item": it,
                "sheet": man_dir / str(it.get("frames") or f"{arquivo}.frames.jpg"),
                "dur_s": it.get("duration_s")}


def _asset_reutilizavel(c: Campaign, episode: str, url: str, start: float, dur: float) -> dict | None:
    """Item já descrito com a mesma fonte+trecho (reuso sem baixar nem redescrever); ver `_asset_existente`."""
    return _asset_existente(c, episode, url, start, dur, exigir_read_by=True)


def _atualiza_projecao(c: Campaign) -> bool:
    """RF5 (PRD broll-biblioteca): download concluído dispara o refresh da projeção do catálogo
    pela porta de assets (`api.refresh_projection` = `catalog.build`); nenhum arquivo de mídia
    é movido. Só quando a campanha está sob uma das raízes de campanha (`roots()`: saida + legado,
    o mesmo universo de `Campaign.find` — mesmo critério do adapter de `broll_reuse`): fora delas
    (fixture tmp sem settings isolado) o download NÃO toca a biblioteca real e degrada COM AVISO
    nomeado. Falha do refresh (ex.: biblioteca em fallback somente-leitura) também vira aviso
    impresso e segue — o download já gravou o manifesto do episódio."""
    try:
        alvo = Path(c.root).resolve()
        dentro = any(alvo.is_relative_to(Path(r).resolve()) for r in roots())
    except (OSError, RuntimeError, ValueError, AttributeError) as e:
        print(f"aviso: projeção do catálogo não atualizada — não deu para conferir roots() ({e}); "
              "download segue só com o manifesto do episódio")
        return False
    if not dentro:
        print(f"aviso: projeção do catálogo não atualizada — campanha fora de roots.saida/roots.legado "
              f"({c.root}); download segue só com o manifesto do episódio")
        return False
    try:
        api.refresh_projection()
        return True
    except (Exception, SystemExit) as e:
        print(f"aviso: download ok, mas a projeção do catálogo não foi atualizada: {e}")
        return False


def download_asset(c: Campaign, clip: str, url: str, start: float, dur: float, note: str = "", dl: Downloader | None = None,
                   runner: Callable = subprocess.run, describer: Callable | None = None, describe: bool = True) -> dict:
    """
    Baixa asset para o episódio do clipe.
    
    Args:
        c: Campanha
        clip: Referência do clipe (C01, 1, 001, '001 Título')
        url: URL do vídeo fonte
        start: Início do trecho em segundos
        dur: Duração do trecho em segundos
        note: Nota sobre o que aparece no trecho (rascunho para visual.description, em inglês)
        dl: Downloader customizado (para testes)
        runner: Função para rodar comandos (para testes)
        describer: Callable injetável `folha -> (bloco visual v2, erro)` (para testes; None = `default_describer`,
            factories.assets.describe — nunca cai na rede em teste)
        describe: False pula a descrição por visão da folha (--no-describe)

    Returns:
        Dict com arquivo, dur_s, sheet, sidecar, sha1, episode, asset_id, descrito, aviso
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
    
    # Deduplicação: mesmo fonte+trecho já descrito neste episódio -> reutiliza sem baixar nem redescrever.
    achado = _asset_reutilizavel(c, episode, url, start, dur)
    if achado:
        register_asset_use(c.root, episode, achado["sha1"], cr.folder.name)
        return {
            "arquivo": achado["arquivo"],
            "dur_s": achado["dur_s"],
            "sheet": achado["sheet"],
            "manifest": episode_manifest_dir(c.root, episode) / "manifesto.json",
            "sha1": achado["sha1"],
            "episode": episode,
            "asset_id": f"asset:{achado['sha1'][:12]}",
            "descrito": True,
            "reutilizado": True,
            "redescrito": False,
            "aviso": "",
        }

    # Retry (Task 1): mesmo fonte+trecho já baixado mas a visão falhou (sem read_by) ->
    # redescreve a partir da folha existente (ou regerada) em vez de morrer em "já existe".
    # Sem folha redescrivível, cai no fluxo atual e o guarda "já existe" continua valendo.
    if describe:
        pend = _asset_existente(c, episode, url, start, dur, exigir_read_by=False)
        if pend:
            final_p = pend["arquivo"]; sheet_p = pend["sheet"]
            if not sheet_p.is_file():
                try:
                    dur_real = api.manifest.probe(final_p).get("duration_s")
                except Exception:
                    dur_real = pend.get("dur_s")
                sheet(final_p, sheet_p, runner, dur_real)
            if sheet_p.is_file():
                visual_p = None; aviso_p = ""
                try:
                    bloco, err = (describer or default_describer)(sheet_p)
                    if err or not bloco:
                        raise RuntimeError(err or "describer não devolveu bloco visual")
                    visual_p = bloco
                except (Exception, SystemExit) as e:
                    from core.llm_client import mask
                    aviso_p = f"visão não descreveu: {mask(str(e))[:200]}; item fica com visual vazio"
                    print(aviso_p)
                register_asset_use(c.root, episode, pend["sha1"], cr.folder.name)
                if visual_p:
                    man = load_episode_manifest(c.root, episode)
                    if pend["sha1"] in man.get("items", {}):
                        man["items"][pend["sha1"]]["visual"] = api.schema.normalize_video_meta(
                            {"visual": visual_p})["visual"]
                        save_episode_manifest(c.root, episode, man)
                    return {
                        "arquivo": final_p, "dur_s": pend["dur_s"], "sheet": sheet_p,
                        "manifest": episode_manifest_dir(c.root, episode) / "manifesto.json",
                        "sha1": pend["sha1"], "episode": episode,
                        "asset_id": f"asset:{pend['sha1'][:12]}",
                        "descrito": True, "reutilizado": True, "redescrito": True, "aviso": "",
                        "catalogo_atualizado": _atualiza_projecao(c),
                    }
                return {
                    "arquivo": final_p, "dur_s": pend["dur_s"], "sheet": sheet_p,
                    "manifest": episode_manifest_dir(c.root, episode) / "manifesto.json",
                    "sha1": pend["sha1"], "episode": episode,
                    "asset_id": f"asset:{pend['sha1'][:12]}",
                    "descrito": False, "reutilizado": True, "redescrito": False, "aviso": aviso_p,
                }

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
    real = api.manifest.probe(final)
    sha1 = sha1_file(final)
    
    # Manifesto do episódio
    manifest_dir = episode_manifest_dir(c.root, episode)
    manifest_dir.mkdir(parents=True, exist_ok=True)
    
    # Folha de quadros
    frames_file = manifest_dir / f"{final.name}.frames.jpg"
    sheet_ok = sheet(final, frames_file, runner, real.get("duration_s"))

    # Descrição por visão DA FOLHA (não bloqueante; sem folha ou describe=False pula sem erro)
    visual = None
    aviso = ""
    if describe and sheet_ok and frames_file.exists():
        try:
            bloco, err = (describer or default_describer)(frames_file)
            if err or not bloco:
                raise RuntimeError(err or "describer não devolveu bloco visual")
            visual = bloco
        except (Exception, SystemExit) as e:              # sem chave, rede, parse: aviso e segue
            from core.llm_client import mask
            aviso = f"visão não descreveu: {mask(str(e))[:200]}; item fica com visual vazio"
            print(aviso)

    # Metadados embutidos no item do manifesto (sem sidecar)
    meta = build_meta(url, res.info, start, dur, real, sha1, note)
    if visual:
        meta["visual"] = visual                            # bloco já normalizado (visual v2) com read_by = "<modelo> <data>"
    meta = api.schema.normalize_video_meta(meta)

    # Atualizar manifesto do episódio com o novo asset (metadados no próprio item)
    ep_manifest = load_episode_manifest(c.root, episode)
    asset_id = f"asset:{sha1[:12]}"
    ep_manifest["items"][sha1] = {
        "file": final.name,
        "sha1": sha1,
        "duration_s": real.get("duration_s"),
        "width": real.get("width"),
        "height": real.get("height"),
        "frames": frames_file.name,
        "used_in": [],
        "downloaded_at": datetime.now().isoformat(timespec="seconds"),
        "note": note,
        "url": url,
        "video_id": res.info.get('id', ''),
        "title": res.info.get('title', ''),
        "source": meta["source"],
        "clip": meta["clip"],
        "technical": meta["technical"],
        "defaults": meta["defaults"],
        "credit": meta["credit"],
        "visual": meta["visual"],
    }
    save_episode_manifest(c.root, episode, ep_manifest)
    
    # Se --clip foi passado, registrar uso no manifesto
    # (o clip_ref já é o parâmetro clip)
    register_asset_use(c.root, episode, sha1, cr.folder.name)

    # RF5: o item já está no manifesto do episódio — alimenta a projeção do catálogo na mesma
    # execução (sem rebuild manual e sem mover arquivo algum).
    catalogo_atualizado = _atualiza_projecao(c)

    return {
        "arquivo": final,
        "dur_s": real.get("duration_s"),
        "sheet": frames_file,
        "manifest": manifest_dir / "manifesto.json",
        "sha1": sha1,
        "episode": episode,
        "asset_id": asset_id,
        "descrito": bool(visual),
        "reutilizado": False,
        "aviso": aviso,
        "catalogo_atualizado": catalogo_atualizado,
    }


def read_json(path: Path) -> dict:
    import json
    return json.loads(path.read_text(encoding="utf-8"))