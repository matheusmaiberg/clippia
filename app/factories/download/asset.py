"""Download de asset (B-roll) por episódio: `<campanha>/assets/<ep>/broll/<slug>-<id>-<t0>s.<ext>`;
metadados embutidos no manifesto do episódio (`episode-assets/2`, chaves em inglês, ver `assets/schema.py`) e folha de quadros
em `<campanha>/assets/<ep>/_manifest/`. NÃO existe sidecar `.meta.json`.

Usa a mesma porta do episódio (`ytdlp.Downloader`). Depois da folha de quadros (`_manifest/<arquivo>.frames.jpg`),
a visão (modelo NVIDIA, `factories.assets.describe`) lê a FOLHA e preenche `visual` (em inglês) com
`read_by = "<modelo> <data>"`. Descrição por visão é OBRIGATÓRIA por padrão (decisão do usuário,
2026-12-20): sem `--no-describe`, o download só termina com sucesso se o item tiver visual válido
(portão estrito `describe.visual_erros`: description real da folha, tags não-vazias, scene/framing/focus
válidos, read_by preenchido). Se a visão falhar (sem folha, sem chave, rede/503, parse, visual inválido),
o arquivo e a folha ficam preservados, o item é gravado no manifesto como PENDENTE explícito
(`describe_status="pending"`, visual sem read_by/tags — a nota NÃO vira descrição) e o comando sai com
erro (`SystemExit`) apontando o retry via `assets-describe-episode`.
`--no-describe` é o bypass explícito que aceita o pendente com sucesso. `ai_generated` nasce FALSE
(download é sempre footage real, nunca gerado por IA); o humano revisa `visual.sensitive`/`read_by`.
Não existe detector automático de logo. Só vídeo (sem áudio): o render descarta o áudio do B-roll.
Ordem de escrita: baixa em tmp -> ffprobe + sha1 -> vídeo -> folha de quadros -> descrição por visão da folha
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


def sheet_grid(dur_s: float | None, max_cols: int = 4) -> tuple[int, int, int, float]:
    """(colunas, linhas, quadros, fps) de UMA folha com alvo ~12 quadros (grade <=4x3):
    ate 4 s -> 1 fps (1 quadro/s); acima de 4 s -> fps=12/duracao, amostrando o trecho
    INTEIRO em 12 quadros (sem truncar trecho longo nem forçar linhas pretas). Sem duracao
    conhecida: 12 quadros a 1 fps. Cada tile carimba o timestamp do quadro (ver `sheet`)."""
    try:
        d = float(dur_s) if dur_s else None
    except (TypeError, ValueError):
        d = None
    if d is None or d <= 0:
        return 4, 3, 12, 1.0
    if d <= 4:
        fps = 1.0
        n = max(1, int(round(d)))
    else:
        fps = 12.0 / d
        n = 12
    cols = min(n, max_cols)
    return cols, -(-n // cols), n, fps


def _fonte_drawtext(font: str | None = None) -> str | None:
    """Fontfile do timestamp por tile: o explicito, ou o primeiro existente na lista provada
    no repo (reference.contact_sheets usa C:/Windows/Fonts/arial.ttf). Sem fonte legivel,
    devolve None e a folha sai sem timestamp (nunca falha por fontfile fragil)."""
    if font:
        return str(font)
    for cand in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"):
        if Path(cand).is_file():
            return cand.replace("\\", "/")
    return None


def sheet(video: Path, out: Path, runner: Callable = subprocess.run, dur_s: float | None = None,
          font: str | None = None) -> bool:
    """Folha de quadros para quem revisa (e a visao) ler o que aparece: ~12 tiles com timestamp
    queimado por tile (padrao de reference.contact_sheets: drawtext pts:hms antes do tile).
    Altura 400 px por quadro (legivel em vertical). Falha = sem folha (no download, vira
    pendente obrigatorio quando a descricao por visao esta ligada)."""
    cols, rows, _n, fps = sheet_grid(dur_s)
    vf = f"fps={fps:g},scale=-2:400"
    fonte = _fonte_drawtext(font)
    if fonte:
        # ":" do drive escapado (":\:") como em reference.contact_sheets: sem escape o
        # parser do filtergraph quebra a opcao no meio do caminho (provado em sonda real).
        fonte_vf = fonte.replace(":", r"\:")
        vf += rf",drawtext=fontfile='{fonte_vf}':text='%{{pts\:hms}}':x=6:y=6:fontsize=28:fontcolor=yellow:box=1:boxcolor=black@0.6"
    vf += f",tile={cols}x{rows}"
    r = runner(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", vf, "-frames:v", "1", str(out)],
               capture_output=True, text=True, timeout=120)
    return r.returncode == 0 and out.exists()


def build_meta(url: str, info: dict, start: float, dur: float, real: dict, sha1: str, note: str) -> dict:
    """Blocos de metadados (video-meta/2) para embutir no item do manifesto. O `visual` nasce
    vazio/só pendente (a nota digitada NÃO vira description: pendente explícito é visual sem
    read_by/tags; quem preenche é a visão da folha em `download_asset`)."""
    canal = info.get("channel") or info.get("uploader", "")
    m = {
        "schema": SCHEMA,
        "source": {"site": info.get("extractor_key") or info.get("extractor", ""), "page": info.get("webpage_url") or url, "title": info.get("title", ""),
                   "channel": canal, "upload_date": info.get("upload_date", ""), "downloaded_at": datetime.now().isoformat(timespec="seconds")},
        "clip": {"requested": {"start_s": start, "dur_s": dur}, "actual": {"duration_s": real.get("duration_s")}},
        "technical": {"duration_s": real.get("duration_s"), "width": real.get("width"), "height": real.get("height"), "sha1": sha1},
        "defaults": {"license": "third-party", "ai_generated": False},
        "credit": f"{canal} — {info.get('title', '')} ({info.get('webpage_url') or url})".strip(" —"),
        "visual": {"description": "", "tags": [], "read_by": ""},
    }
    return api.schema.normalize_video_meta(m)


def default_describer(frames_file: Path) -> tuple[dict | None, str | None]:
    """Folha de quadros -> (bloco `visual` v2 em inglês com `read_by`, mensagem de erro) via modelo de visão NVIDIA
    (`factories.assets.describe.describe_image`; cache L1 por sha1 da folha em params image_sha1).
    Levanta exceção de chave/rede/cliente — quem chama trata como falha obrigatória
    (item pendente + erro) quando `describe` está ligado."""
    from datetime import date
    from core import prompt_store
    from ..assets import api
    prompt = prompt_store.load(api.describe.PROMPT_ID)
    client, _catalogo, _chave = api.describe.make_client(api.describe.DEFAULT_MODEL)
    bloco, err, _reqs = api.describe.describe_image_with_fallback(client, frames_file, model=api.describe.DEFAULT_MODEL, prompt=prompt, today=date.today().isoformat())
    return bloco, err


def _video_id_da_url(url: str) -> str:
    m = re.search(r"(?:v=|shorts/|youtu\.be/|embed/)([A-Za-z0-9_-]{6,20})", url or "")
    return m.group(1) if m else ""


def _candidatos_mesmo_trecho(c: Campaign, episode: str, url: str, start: float, dur: float):
    """Itens deste episódio com a mesma fonte+trecho (±0,2 s) e arquivo em disco:
    [(sha, item, caminho, folha)] — base comum do reuso descrito e do retry pendente (P6)."""
    vid = _video_id_da_url(url)
    try:
        itens = load_episode_manifest(c.root, episode).get("items") or {}
    except Exception:
        return []
    broll_dir = episode_assets_dir(c.root, episode)
    man_dir = episode_manifest_dir(c.root, episode)
    out = []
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
        try:
            if abs(float(s0) - float(start)) > 0.05 + 1e-9 or abs(float(d0) - float(dur)) > 0.2 + 1e-9:
                continue
        except (TypeError, ValueError):
            continue
        arquivo = it.get("file") or ""
        final = broll_dir / arquivo
        if not arquivo or not final.is_file():
            continue
        out.append((str(sha), it, final,
                    man_dir / str(it.get("frames") or f"{arquivo}.frames.jpg")))
    return out


def _asset_reutilizavel(c: Campaign, episode: str, url: str, start: float, dur: float) -> dict | None:
    """Item já baixado neste episódio com a mesma fonte+trecho (±0,2 s) e `visual.read_by` preenchido, ou None.

    Evita novo `yt-dlp` + nova descrição por visão para o mesmo trecho (o C003 baixou 1,8 s e 2,0 s do mesmo final).
    Sem `read_by` não reutiliza: a descrição vazia pioraria o ranking de `broll_reuse`."""
    for sha, it, final, folha in _candidatos_mesmo_trecho(c, episode, url, start, dur):
        visual = it.get("visual") or {}
        if not str(visual.get("read_by") or "").strip():
            continue
        if api.describe.visual_erros(visual):
            continue
        return {"sha1": sha, "arquivo": final, "item": it, "sheet": folha,
                "dur_s": it.get("duration_s")}
    return None


def _pendente_reutilizavel(c: Campaign, episode: str, url: str, start: float, dur: float) -> dict | None:
    """P6 (retry BEC0): mesmo trecho já baixado mas PENDENTE/magro (describe_status=pending ou
    visual reprovado no portão estrito) com arquivo preservado — o retry redescreve a folha
    em vez de morrer no "já existe" do download. Descrito/válido NÃO entra aqui (reuso acima)."""
    for sha, it, final, folha in _candidatos_mesmo_trecho(c, episode, url, start, dur):
        if str(it.get("describe_status") or "") == "pending" or api.describe.visual_erros(it.get("visual") or {}):
            return {"sha1": sha, "arquivo": final, "item": it, "sheet": folha,
                    "dur_s": it.get("duration_s")}
    return None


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


def _episode_do_clip(clip_folder: Path, fontes_dir: Path) -> str:
    """Episódio do clipe: lê `clip.json` OU `clip.yaml` (nas versões `_fontes/<v>/` e flat).

    Campanhas como jake-paul vivem de `clip.yaml` (sem clip.json) — só ler json fazia
    `download-asset` exigir um stub manual `{"episode": ...}` em `_fontes/clip.json`.
    Mesmo caminho de busca dos dois lados; `episode` é chave escalar simples nos dois
    formatos (parse completo via PyYAML quando disponível; fallback: linha `episode:`)."""
    nomes = ("clip.json", "clip.yaml", "clip.yml")
    def _le(cand: Path) -> str:
        if cand.suffix.lower() in (".yaml", ".yml"):
            try:
                import yaml
                spec = yaml.safe_load(cand.read_text(encoding="utf-8-sig")) or {}
                if isinstance(spec, dict):
                    return str(spec.get("episode") or "").strip()
            except Exception:
                pass
            for linha in cand.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
                m = re.match(r"\s*episode\s*:\s*(.+?)\s*$", linha)
                if m and not linha.strip().startswith("#"):
                    return m.group(1).strip().strip("'\"")
            return ""
        spec = read_json(cand)
        return str(spec.get("episode", "") or "").strip()
    def _chave_versao(p: Path):
        # ordenação natural: v10 > v9 (lexicográfica invertia: "v9" > "v10")
        return tuple((0, int(t)) if t.isdigit() else (1, t.lower())
                     for t in re.split(r"(\d+)", p.name))
    for v_dir in sorted(fontes_dir.glob("*"), key=_chave_versao, reverse=True):
        if v_dir.is_dir():
            for nome in nomes:
                cand = v_dir / nome
                if cand.exists():
                    ep = _le(cand)
                    if ep:
                        return ep
                    break
    for nome in nomes:
        cand = fontes_dir / nome
        if cand.exists():
            ep = _le(cand)
            if ep:
                return ep
    return ""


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
    
    # Obter episódio do clip.json/clip.yaml (jake-paul só tem clip.yaml; ver _episode_do_clip)
    metadados = settings().naming.clipes["metadados"]
    fontes_dir = clip_folder / metadados
    episode = _episode_do_clip(clip_folder, fontes_dir)

    if not episode:
        raise SystemExit("não foi possível determinar o episódio do clipe "
                         "(clip.json/clip.yaml sem episode em _fontes/)")
    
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
            "aviso": "",
        }

    # P6 (retry BEC0): mesmo trecho já baixado e PENDENTE — redescreve a folha preservada
    # (ou a regenera dela) em vez de baixar de novo e morrer no "já existe". Só com visão
    # ligada: --no-describe mantém o comportamento atual (colisão nomeada). Sem rede de
    # download; a única rede possível é a da descrição, como no fluxo normal.
    if describe:
        pend = _pendente_reutilizavel(c, episode, url, start, dur)
        if pend:
            folha = pend["sheet"]
            if not folha.is_file():
                sheet(pend["arquivo"], folha, runner, pend.get("dur_s"))
            falha_retry = ""
            bloco_retry = None
            if not folha.is_file():
                falha_retry = f"folha de quadros não gerada: {folha}"
            else:
                try:
                    bloco_r, err_r = (describer or default_describer)(folha)
                    if err_r or not bloco_r:
                        raise RuntimeError(err_r or "describer não devolveu bloco visual")
                    bloco_r = api.schema.normalize_visual(bloco_r)
                    erros_r = api.describe.visual_erros(bloco_r)
                    if erros_r:
                        raise RuntimeError("visual inválido: " + "; ".join(erros_r))
                    bloco_retry = bloco_r
                except (Exception, SystemExit) as e:
                    from core.llm_client import mask
                    falha_retry = mask(str(e))[:200]
            man_retry = load_episode_manifest(c.root, episode)
            item_retry = man_retry["items"][pend["sha1"]]
            if bloco_retry:
                item_retry["visual"] = bloco_retry
                item_retry["describe_status"] = "described"
                item_retry["describe_error"] = ""
                save_episode_manifest(c.root, episode, man_retry)
                register_asset_use(c.root, episode, pend["sha1"], cr.folder.name)
                _atualiza_projecao(c)
                return {
                    "arquivo": pend["arquivo"],
                    "dur_s": pend.get("dur_s"),
                    "sheet": folha,
                    "manifest": episode_manifest_dir(c.root, episode) / "manifesto.json",
                    "sha1": pend["sha1"],
                    "episode": episode,
                    "asset_id": f"asset:{pend['sha1'][:12]}",
                    "descrito": True,
                    "reutilizado": True,
                    "aviso": "",
                }
            item_retry["describe_status"] = "pending"
            item_retry["describe_error"] = falha_retry[:200]
            save_episode_manifest(c.root, episode, man_retry)
            raise SystemExit(
                f"asset já baixado mas SEM descrição por visão (obrigatória): visão não descreveu: "
                f"{falha_retry}; arquivo preservado em {pend['arquivo']}; folha em {folha}; "
                f"item pendente (describe_status=pending, describe_error gravado) "
                f"(asset:{pend['sha1'][:12]}). Retry de novo quando a visão responder.")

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

    # Descrição por visão DA FOLHA — OBRIGATÓRIA por padrão (decisão do usuário 2026-12-20).
    # Falha (sem folha, sem chave, rede/503, parse, visual inválido) NÃO é sucesso silencioso:
    # o item é gravado como pendente explícito (describe_status="pending", visual vazio sem
    # read_by/tags — a nota nunca vira description) e o comando sai com erro apontando o retry.
    # --no-describe (describe=False) é o bypass explícito: pendente com sucesso.
    visual = None
    aviso = ""
    falha_visao = ""
    if describe:
        if not sheet_ok or not frames_file.exists():
            falha_visao = f"folha de quadros não gerada: {frames_file}"
        else:
            try:
                bloco, err = (describer or default_describer)(frames_file)
                if err or not bloco:
                    raise RuntimeError(err or "describer não devolveu bloco visual")
                bloco = api.schema.normalize_visual(bloco)
                erros_v = api.describe.visual_erros(bloco)
                if erros_v:
                    raise RuntimeError("visual inválido: " + "; ".join(erros_v))
                visual = bloco
            except (Exception, SystemExit) as e:          # sem chave, rede/503, parse: falhou
                from core.llm_client import mask
                falha_visao = mask(str(e))[:200]
        if falha_visao:
            aviso = f"visão não descreveu: {falha_visao}; item fica pendente (describe_status=pending)"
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
        "describe_status": "described" if visual else "pending",
        "describe_error": "" if visual else falha_visao[:200],   # P8: motivo da falha de visão gravado no item
    }
    save_episode_manifest(c.root, episode, ep_manifest)
    
    # Se --clip foi passado, registrar uso no manifesto
    # (o clip_ref já é o parâmetro clip)
    register_asset_use(c.root, episode, sha1, cr.folder.name)

    # RF5: o item já está no manifesto do episódio — alimenta a projeção do catálogo na mesma
    # execução (sem rebuild manual e sem mover arquivo algum).
    catalogo_atualizado = _atualiza_projecao(c)

    retorno = {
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
    if describe and not visual:
        # Obrigatório sem bypass: item+folha preservados, mas NÃO é sucesso. Retry rastreável:
        # o backfill re-descreve só os pendentes/magros deste episódio a partir da folha.
        raise SystemExit(
            f"asset baixado mas SEM descrição por visão (obrigatória): {aviso}. "
            f"Arquivo preservado em {final}; folha em {frames_file}; item pendente "
            f"(describe_status=pending) em {manifest_dir / 'manifesto.json'} "
            f"(asset:{sha1[:12]}). Retry: clippia assets-describe-episode "
            f"--campaign <campanha> --episode {episode} "
            f"(ou rode de novo com --no-describe para aceitar o pendente explicitamente).")
    return retorno


def read_json(path: Path) -> dict:
    import json
    return json.loads(path.read_text(encoding="utf-8"))