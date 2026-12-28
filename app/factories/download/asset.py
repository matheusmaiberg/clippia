"""Download de asset (B-roll): original na raiz global `Videos/broll/<sha12>-<slug>-<id>-<t0>s.<ext>`
(decisão 2026-12-23; fonte única `core.paths.broll_root`), folha em `.metadata/frames/` e
metadados embutidos no manifesto global do episódio (`.metadata/manifests/<campanha>-<ep>.json`,
`episode-assets/2`, chaves em inglês, ver `assets/schema.py`). Caminho legado
`<campanha>/assets/<ep>/broll` segue LEGÍVEL (fallback) e só é escrito quando o broll
global está inativo para a campanha (fixtures isoladas). NÃO existe sidecar `.meta.json`.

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
Não existe detector automático de logo. Sem `--with-audio`, só vídeo (o render descarta o áudio do B-roll);
com `--with-audio`, vídeo+áudio (`technical.has_audio` no manifesto) E transcrição de palavras do trecho
(Whisper `word_timestamps` da factory transcribe, tempos relativos ao início do arquivo baixado) gravada
no item como `transcript` {status, model, language, created_at, segments[{start,end,text,words[{w,s,e,p}]}]}
para legendas futuras; `--no-transcribe` dispensa. Falha de transcrição NÃO derruba o download
(status="error" no item + aviso); sem áudio no arquivo baixado, status="skipped". Reuso de item com áudio
mas sem transcript faz backfill oportunístico do arquivo existente; `--refresh` re-transcreve o arquivo novo.
`--refresh` baixa de novo ignorando
reuso/colisão, preserva o arquivo antigo como `<nome>.bak-<timestamp>` ao lado e grava o item sob o novo sha1.
Ordem de escrita: baixa em tmp -> ffprobe + sha1 -> vídeo -> folha de quadros -> descrição por visão da folha
-> grava o manifesto do episódio com os metadados no item -> atualiza a projeção do catálogo pela porta de
assets (RF5 do PRD broll-biblioteca; sem mover arquivo de mídia).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Callable

from core.frame import scene_cuts
from core.hashing import sha1_file
from core.paths import Campaign, roots
from core.sheets import make_sheet, select_frames
from core.settings import load as settings
from core.cliplayout import (
    parse_clip_ref, episode_assets_dir, episode_manifest_dir, episode_manifest_path,
    asset_file_name, load_episode_manifest, save_episode_manifest, register_asset_use
)
from core.paths import broll_para_campanha, broll_subdir

from ..assets import api
from .ytdlp import Downloader, Request, YtDlp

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


def sheet(video: Path, out: Path, runner: Callable | None = None, dur_s: float | None = None,
          font: str | None = None) -> bool:
    """Folha de quadros cena-aware sobre `core.sheets`: 1 quadro no meio de cada plano
    (`scene_cuts` + relleno uniforme via `select_frames`, capado no `n` de `sheet_grid`
    por subamostragem), tiles rotulados (timestamp + shot) via `make_sheet`.
    ``font`` é repassado ao core (None -> resolução padrão do core; ilegível degrada
    para sem labels lá dentro, nunca falha a folha).
    Altura-alvo ~400 px por tile (paridade com o antigo `scale=-2:400`, legivel em vertical):
    sem probe legivel, `tile_w=360`. Falha = sem folha (no download, vira pendente
    obrigatorio quando a descricao por visao esta ligada)."""
    try:
        dados = api.manifest.probe(Path(video)) or {}
    except Exception:
        dados = {}
    dur: float | None = None
    for cand in (dur_s, dados.get("duration_s")):
        try:
            dur = float(cand) if cand else None
        except (TypeError, ValueError):
            dur = None
        if dur:
            break
    if not dur or dur <= 0:
        # Sem duracao (param/probe): arquivo ausente = False direto; presente mas
        # nao sondado mantem o fallback antigo do sheet_grid(None) (janela de 12 s) —
        # make_sheet devolve False se o video nao abrir de fato.
        if not Path(video).is_file():
            return False
        dur = 12.0
    try:
        cols, _rows, n, _fps = sheet_grid(dur)
        try:
            cuts = scene_cuts(video, 0.0, dur)
        except Exception:
            cuts = []
        picks = select_frames(dur, cuts, fill_every_s=max(1.0, dur / 12), max_frames=n)
    except Exception:
        return False
    if not picks:
        return False
    # tile_w derivado da proporcao do probe para altura ~400 px (em vertical, 360 daria
    # tile baixo demais; o antigo scale=-2:400 fixava a altura). Sem probe: 360.
    tile_w = 360
    try:
        w = float(dados.get("width") or 0)
        h = float(dados.get("height") or 0)
        if w > 0 and h > 0:
            tile_w = max(2, round(400.0 * w / h / 2) * 2)
    except (TypeError, ValueError):
        tile_w = 360
    try:
        return bool(make_sheet(video, out, picks, cols=cols, tile_w=tile_w, labels=True,
                               font=font, runner=runner or subprocess.run))
    except Exception:
        return False


def build_meta(url: str, info: dict, start: float, dur: float, real: dict, sha1: str, note: str, has_audio: bool | None = None) -> dict:
    """Blocos de metadados (video-meta/2) para embutir no item do manifesto. O `visual` nasce
    vazio/só pendente (a nota digitada NÃO vira description: pendente explícito é visual sem
    read_by/tags; quem preenche é a visão da folha em `download_asset`)."""
    canal = info.get("channel") or info.get("uploader", "")
    m = {
        "schema": SCHEMA,
        "source": {"site": info.get("extractor_key") or info.get("extractor", ""), "page": info.get("webpage_url") or url, "title": info.get("title", ""),
                   "channel": canal, "upload_date": info.get("upload_date", ""), "downloaded_at": datetime.now().isoformat(timespec="seconds")},
        "clip": {"requested": {"start_s": start, "dur_s": dur}, "actual": {"duration_s": real.get("duration_s")}},
        "technical": {"duration_s": real.get("duration_s"), "width": real.get("width"), "height": real.get("height"), "sha1": sha1,
                      "has_audio": (has_audio if has_audio is not None else bool(real.get("has_audio")))},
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


def default_transcriber(video: Path, runner: Callable = subprocess.run) -> dict:
    """Vídeo -> {language, model, segments} pela factory transcribe: extrai o wav 16 kHz mono do
    arquivo (ffmpeg via `runner`, tempdir) e roda `transcribe_audio_words` (Whisper word_timestamps;
    tempos relativos ao início do arquivo baixado). Levanta em qualquer falha — quem chama
    (`_transcript_bloco`) converte em status="error" sem derrubar o download."""
    import tempfile
    from ..transcribe.transcribe import transcribe_audio_words
    eng = settings().engines
    with tempfile.TemporaryDirectory(prefix="clippia-asset-wav-") as td:
        wav = Path(td) / "audio.wav"
        r = runner(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vn",
                    "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                   capture_output=True, text=True)
        if getattr(r, "returncode", 1) or not wav.is_file():
            raise RuntimeError(f"ffmpeg não extraiu o áudio de {video}: "
                               f"{(getattr(r, 'stderr', '') or '')[-200:]}")
        return transcribe_audio_words(wav, model=eng.whisper_model, threads=eng.whisper_threads)


def _transcript_bloco(video: Path, runner: Callable, transcriber: Callable | None) -> dict:
    """Bloco `transcript` do item: ok (model/language/segments do transcritor) ou error nomeado
    (mascarado, como a falha de visão). NUNCA levanta: falha de transcrição não derruba o download."""
    from core.llm_client import mask
    agora = datetime.now().isoformat(timespec="seconds")
    try:
        bruto = (transcriber or default_transcriber)(video, runner) or {}
        return {"status": "ok", "model": str(bruto.get("model") or ""),
                "language": str(bruto.get("language") or ""), "created_at": agora,
                "segments": bruto.get("segments") or []}
    except (Exception, SystemExit) as e:
        return {"status": "error", "error": mask(str(e))[:200], "created_at": agora}


def _transcript_faltando(item: dict, arquivo: Path, runner: Callable, transcriber: Callable | None) -> dict | None:
    """Bloco novo quando falta transcript ou o vigente é `error`/`skipped` (retry oportunístico
    no reuso — falha transitória não vira permanente); None quando já há bloco `ok` (sem custo
    repetido de Whisper a cada reuso; `--refresh` re-transcreve o arquivo novo)."""
    atual = item.get("transcript") if isinstance(item, dict) else None
    if isinstance(atual, dict) and atual.get("status") == "ok":
        return None
    return _transcript_bloco(Path(arquivo), runner, transcriber)


def _transcript_backfill(c: Campaign, episode: str, sha: str, arquivo: Path,
                         runner: Callable, transcriber: Callable | None) -> dict | None:
    """Reuso com áudio sem transcript: transcreve o arquivo existente, grava no item do manifesto
    (backfill oportunístico) e atualiza a projeção do catálogo. Devolve o bloco vigente ou None."""
    try:
        man = load_episode_manifest(c.root, episode)
    except Exception:
        return None
    item = (man.get("items") or {}).get(sha)
    if not isinstance(item, dict):
        return None
    bloco = _transcript_faltando(item, arquivo, runner, transcriber)
    if bloco is None:
        atual = item.get("transcript")
        return atual if isinstance(atual, dict) else None
    item["transcript"] = bloco
    save_episode_manifest(c.root, episode, man)
    _atualiza_projecao(c)
    return bloco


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
    br = broll_para_campanha(c.root)
    frames_dir = broll_subdir("frames", br) if br is not None else None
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
        if not arquivo:
            continue
        nome = Path(str(arquivo)).name
        cands_final = ([br / nome, br / f"{str(sha)[:12]}-{nome}"] if br is not None else []) \
            + [broll_dir / arquivo]
        final = next((p for p in cands_final if p.is_file()), None)
        if final is None:
            continue
        frames_nome = str(it.get("frames") or f"{arquivo}.frames.jpg")
        cands_folha = ([frames_dir / frames_nome, frames_dir / Path(frames_nome).name,
                        frames_dir / f"{nome}.frames.jpg"] if frames_dir is not None else []) \
            + [man_dir / frames_nome]
        folha = next((p for p in cands_folha if p.is_file()),
                     (frames_dir / Path(frames_nome).name) if frames_dir is not None
                     else man_dir / frames_nome)
        out.append((str(sha), it, final, folha))
    return out


def _has_audio_do_item(it: dict) -> bool:
    tech = it.get("technical") if isinstance(it.get("technical"), dict) else {}
    return bool(tech.get("has_audio"))


def _asset_reutilizavel(c: Campaign, episode: str, url: str, start: float, dur: float,
                        with_audio: bool = False) -> dict | None:
    """Item já baixado neste episódio com a mesma fonte+trecho (±0,2 s) e `visual.read_by` preenchido, ou None.

    Evita novo `yt-dlp` + nova descrição por visão para o mesmo trecho (o C003 baixou 1,8 s e 2,0 s do mesmo final).
    Sem `read_by` não reutiliza: a descrição vazia pioraria o ranking de `broll_reuse`.
    `with_audio=True` só reutiliza item QUE JÁ TEM áudio (mudo não serve p/ pedido com áudio);
    o fluxo padrão (mudo) reutiliza qualquer item do trecho, com ou sem áudio."""
    for sha, it, final, folha in _candidatos_mesmo_trecho(c, episode, url, start, dur):
        if with_audio and not _has_audio_do_item(it):
            continue
        visual = it.get("visual") or {}
        if not str(visual.get("read_by") or "").strip():
            continue
        if api.describe.visual_erros(visual):
            continue
        return {"sha1": sha, "arquivo": final, "item": it, "sheet": folha,
                "dur_s": it.get("duration_s"), "has_audio": _has_audio_do_item(it)}
    return None


def _pendente_reutilizavel(c: Campaign, episode: str, url: str, start: float, dur: float,
                           with_audio: bool = False) -> dict | None:
    """P6 (retry BEC0): mesmo trecho já baixado mas PENDENTE/magro (describe_status=pending ou
    visual reprovado no portão estrito) com arquivo preservado — o retry redescreve a folha
    em vez de morrer no "já existe" do download. Descrito/válido NÃO entra aqui (reuso acima).
    `with_audio=True` exige item com áudio, como no reuso descrito (mudo nunca serve)."""
    for sha, it, final, folha in _candidatos_mesmo_trecho(c, episode, url, start, dur):
        if with_audio and not _has_audio_do_item(it):
            continue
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
                   runner: Callable = subprocess.run, describer: Callable | None = None, describe: bool = True,
                   with_audio: bool = False, refresh: bool = False,
                   transcribe: bool = True, transcriber: Callable | None = None,
                   origin_candidate: dict | None = None,
                   fetched_file: Path | None = None, probe: Callable | None = None) -> dict:
    """
    Baixa asset para o episódio do clipe.
    
    Args:
        c: Campanha
        clip: Referência do clipe (C01, 1, 001, '001 Título')
        url: URL do vídeo fonte (ou página do provedor quando há `origin_candidate`)
        start: Início do trecho em segundos
        dur: Duração do trecho em segundos
        note: Nota sobre o que aparece no trecho (rascunho para visual.description, em inglês)
        dl: Downloader customizado (para testes)
        runner: Função para rodar comandos (para testes)
        describer: Callable injetável `folha -> (bloco visual v2, erro)` (para testes; None = `default_describer`,
            factories.assets.describe — nunca cai na rede em teste)
        describe: False pula a descrição por visão da folha (--no-describe)
        with_audio: True baixa vídeo+áudio (bv*+ba/b); o reuso passa a exigir item com áudio
        refresh: True ignora reuso e a trava de colisão, baixa de novo, copia o arquivo antigo
            p/ `<final>.bak-<timestamp>` ao lado (preservado) e grava o item sob o NOVO sha1
            (o antigo sai do manifesto; `used_in` do antigo é migrado p/ o novo quando presente)
        transcribe: True (com `with_audio` e áudio no arquivo) transcreve as palavras do trecho
            (Whisper word_timestamps) e grava `transcript` no item; False = --no-transcribe.
            Falha vira status="error" no item, sem derrubar o download
        transcriber: injetável `(video, runner) -> {language, model, segments}` (testes;
            None = `default_transcriber` via factory transcribe)
        origin_candidate: dict de proveniência externa (clip.cafe) gravado no topo do item (`origin`)
        fetched_file: arquivo já recortado/baixado pelo chamador (provedor); dispensa `dl`/yt-dlp

    Returns:
        Dict com arquivo, dur_s, sheet, sidecar, sha1, episode, asset_id, descrito, aviso,
        has_audio, refresh, backup (None ou o caminho .bak-<ts> do arquivo substituído),
        transcript (bloco gravado no item: ok/error/skipped, ou None quando não se aplica)
    """
    if not (dur > 0):
        raise SystemExit(f"--dur {dur} inválido: deve ser > 0 s (sem teto de duração; --download-sections recorta o trecho pedido)")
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
    
    # --refresh: baixa de novo ignorando reuso/retry; os itens antigos do trecho são substituídos
    # ao final (no global mudo+áudio podem coexistir pelo prefixo sha12 — refresh deixa 1 só).
    antigos_refresh: list[dict] = []
    if refresh:
        for sha_c, it_c, final_c, folha_c in _candidatos_mesmo_trecho(c, episode, url, start, dur):
            antigos_refresh.append({"sha1": sha_c, "arquivo": final_c, "item": it_c, "sheet": folha_c})

    # Deduplicação: mesmo fonte+trecho já descrito neste episódio -> reutiliza sem baixar nem redescrever.
    achado = None if refresh else _asset_reutilizavel(c, episode, url, start, dur, with_audio)
    if achado:
        # Backfill oportunístico: item com áudio reusado sem transcript + pedido com áudio
        # transcreve o arquivo EXISTENTE (sem novo download) e atualiza o manifesto.
        bloco_reuso = None
        if with_audio and transcribe and achado.get("has_audio"):
            bloco_reuso = _transcript_backfill(c, episode, achado["sha1"], achado["arquivo"], runner, transcriber)
        elif isinstance((achado.get("item") or {}).get("transcript"), dict):
            bloco_reuso = achado["item"]["transcript"]
        register_asset_use(c.root, episode, achado["sha1"], cr.folder.name)
        return {
            "arquivo": achado["arquivo"],
            "dur_s": achado["dur_s"],
            "sheet": achado["sheet"],
            "manifest": episode_manifest_path(c.root, episode),
            "sha1": achado["sha1"],
            "episode": episode,
            "asset_id": f"asset:{achado['sha1'][:12]}",
            "descrito": True,
            "reutilizado": True,
            "has_audio": bool(achado.get("has_audio")),
            "refresh": False,
            "backup": None,
            "aviso": "",
            "transcript": bloco_reuso,
        }

    # P6 (retry BEC0): mesmo trecho já baixado e PENDENTE — redescreve a folha preservada
    # (ou a regenera dela) em vez de baixar de novo e morrer no "já existe". Só com visão
    # ligada: --no-describe mantém o comportamento atual (colisão nomeada). Sem rede de
    # download; a única rede possível é a da descrição, como no fluxo normal.
    if describe and not refresh:
        pend = _pendente_reutilizavel(c, episode, url, start, dur, with_audio)
        if pend:
            folha = pend["sheet"]
            if not folha.is_file():
                folha.parent.mkdir(parents=True, exist_ok=True)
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
                bloco_tr_retry = None
                if with_audio and transcribe and _has_audio_do_item(pend["item"]):
                    bloco_tr_retry = _transcript_faltando(item_retry, pend["arquivo"], runner, transcriber)
                    if bloco_tr_retry:
                        item_retry["transcript"] = bloco_tr_retry
                save_episode_manifest(c.root, episode, man_retry)
                register_asset_use(c.root, episode, pend["sha1"], cr.folder.name)
                _atualiza_projecao(c)
                return {
                    "arquivo": pend["arquivo"],
                    "dur_s": pend.get("dur_s"),
                    "sheet": folha,
                    "manifest": episode_manifest_path(c.root, episode),
                    "sha1": pend["sha1"],
                    "episode": episode,
                    "asset_id": f"asset:{pend['sha1'][:12]}",
                    "descrito": True,
                    "reutilizado": True,
                    "has_audio": _has_audio_do_item(pend["item"]),
                    "refresh": False,
                    "backup": None,
                    "aviso": "",
                    "transcript": bloco_tr_retry or item_retry.get("transcript"),
                }
            item_retry["describe_status"] = "pending"
            item_retry["describe_error"] = falha_retry[:200]
            save_episode_manifest(c.root, episode, man_retry)
            raise SystemExit(
                f"asset já baixado mas SEM descrição por visão (obrigatória): visão não descreveu: "
                f"{falha_retry}; arquivo preservado em {pend['arquivo']}; folha em {folha}; "
                f"item pendente (describe_status=pending, describe_error gravado) "
                f"(asset:{pend['sha1'][:12]}). Retry de novo quando a visão responder.")

    # Destino: raiz global de B-roll quando ativa p/ a campanha (original
    # `<sha12>-<slug>-<id>-<t0>s.<ext>`); senão o legado `assets/<ep>/broll/`
    # (fixtures isoladas — caminho antigo segue legível em todos os casos).
    br = broll_para_campanha(c.root)
    broll_dir = br if br is not None else episode_assets_dir(c.root, episode)
    broll_dir.mkdir(parents=True, exist_ok=True)

    # Baixar com nome provisório (--with-audio: vídeo+áudio, merge mp4 — mesmo formato do episódio).
    # fetched_file (provedor externo, ex.: recorte direto do clip.cafe) dispensa o yt-dlp;
    # a cauda abaixo (nome final -> probe -> folha -> visao -> manifesto) e a mesma.
    if fetched_file is not None:
        ff = Path(fetched_file)
        if not ff.is_file() or ff.stat().st_size <= 0:
            raise SystemExit(f"download-asset: arquivo do provedor invalido ({ff}); nada gravado")
        _prov = (probe or api.manifest.probe)(ff)
        if not _prov.get("duration_s"):
            raise SystemExit(f"download-asset: arquivo do provedor nao abre como video ({ff}); nada gravado")
        from .ytdlp import Result as _FetchedResult
        _site = {"clipcafe": "clip.cafe"}.get(str((origin_candidate or {}).get("provider") or ""),
                                              str((origin_candidate or {}).get("provider") or ""))
        res = _FetchedResult(ff, {
            "id": str((origin_candidate or {}).get("clip_id") or (origin_candidate or {}).get("id") or "x"),
            "title": str((origin_candidate or {}).get("title") or ""),
            "extractor_key": _site,
            "webpage_url": url, "channel": str((origin_candidate or {}).get("source_title") or ""),
        })
    else:
        prov = f"asset-{abs(hash((url, start))) % 10**8}"
        res = (dl or YtDlp()).fetch(Request(url, video_only=not with_audio, section=(start, start + dur)), broll_dir, prov)

    # Nome final: <slug>-<id>-<t0>s.<ext> (no global, prefixado pelo sha12 do conteúdo
    # — o sha1 só existe depois do download, por isso o prefixo entra após o probe hash)
    base_name = asset_file_name(
        slug(res.info.get('title', '')),
        res.info.get('id', 'x'),
        start,
        res.file.suffix
    )
    final_name = f"{sha1_file(res.file)[:12]}-{base_name}" if br is not None else base_name
    final = broll_dir / final_name

    backup_path = None
    if final.exists():
        if not refresh:
            res.file.unlink()
            raise SystemExit(f"já existe: {final} (não sobrescrevo; use --refresh para substituir)")
        if sha1_file(final) == sha1_file(res.file):
            res.file.unlink()                       # conteúdo idêntico: nada a trocar
        else:
            # --refresh: preserva o antigo ao lado e substitui atomicamente (.tmp + os.replace)
            ts_bak = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup_path = final.with_name(f"{final.name}.bak-{ts_bak}")
            shutil.copy2(final, backup_path)
            tmp_sub = final.with_name(f"{final.name}.tmp-refresh")
            shutil.copy2(res.file, tmp_sub)
            os.replace(tmp_sub, final)
            res.file.unlink()
    else:
        res.file.rename(final)
    if refresh:
        # demais arquivos antigos do trecho (ex.: o outro de mudo+áudio no global, nome ≠ final):
        # saem da biblioteca preservados como .bak-<ts> ao lado; o retorno aponta o 1º backup
        ts_bak = datetime.now().strftime("%Y%m%d-%H%M%S")
        vistos_bak: set[Path] = set()
        for antigo in antigos_refresh:
            antigo_p = Path(antigo["arquivo"])
            if antigo_p == final or antigo_p in vistos_bak or not antigo_p.is_file():
                continue
            vistos_bak.add(antigo_p)
            bak = antigo_p.with_name(f"{antigo_p.name}.bak-{ts_bak}")
            shutil.copy2(antigo_p, bak)
            if backup_path is None:
                backup_path = bak
            antigo_p.unlink()

    # Probe e SHA1
    real = api.manifest.probe(final)
    sha1 = sha1_file(final)

    # Folha de quadros: `.metadata/frames/` no global; `_manifest/` no legado.
    frames_dir = broll_subdir("frames", br) if br is not None else episode_manifest_dir(c.root, episode)
    frames_dir.mkdir(parents=True, exist_ok=True)
    frames_file = frames_dir / f"{final.name}.frames.jpg"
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

    has_audio = bool(real.get("has_audio")) if real else False

    # Transcrição de palavras do trecho (--with-audio): Whisper word_timestamps com tempos relativos
    # ao início do arquivo baixado, gravada no item como `transcript` (legendas futuras). Falha vira
    # status="error" no item — nunca derruba o download. Sem áudio no arquivo: status="skipped".
    bloco_transcript = None
    if with_audio and transcribe:
        if has_audio:
            bloco_transcript = _transcript_bloco(final, runner, transcriber)
        else:
            bloco_transcript = {"status": "skipped", "reason": "sem áudio no trecho baixado",
                                "created_at": datetime.now().isoformat(timespec="seconds")}
    if isinstance(bloco_transcript, dict) and bloco_transcript.get("status") == "error":
        print(f"aviso: transcrição do trecho falhou ({bloco_transcript.get('error')}); "
              "download segue ok, item com transcript.status=error")

    # Metadados embutidos no item do manifesto (sem sidecar)
    meta = build_meta(url, res.info, start, dur, real, sha1, note, has_audio=has_audio)
    if visual:
        meta["visual"] = visual                            # bloco já normalizado (visual v2) com read_by = "<modelo> <data>"
    meta = api.schema.normalize_video_meta(meta)

    # Atualizar manifesto do episódio com o novo asset (metadados no próprio item)
    ep_manifest = load_episode_manifest(c.root, episode)
    asset_id = f"asset:{sha1[:12]}"
    used_in_antigo: list = []
    if refresh and antigos_refresh:
        # sha novo: antigos saem do manifesto e o used_in migra (união, ordem dos candidatos);
        # sha igual (conteúdo idêntico): o item é sobrescrito pelo upsert abaixo, então o
        # used_in dele precisa ser preservado aqui em vez de zerado
        for antigo in antigos_refresh:
            if antigo["sha1"] != sha1:
                antigo_item = ep_manifest["items"].pop(antigo["sha1"], None)
            else:
                antigo_item = ep_manifest["items"].get(sha1)
            for uso in (antigo_item or antigo["item"] or {}).get("used_in") or []:
                if uso not in used_in_antigo:
                    used_in_antigo.append(uso)
    ep_manifest["items"][sha1] = {
        "file": final.name,
        "sha1": sha1,
        "duration_s": real.get("duration_s"),
        "width": real.get("width"),
        "height": real.get("height"),
        "frames": frames_file.name,
        "used_in": used_in_antigo,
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
        **({"origin": origin_candidate} if origin_candidate else {}),
        **({"transcript": bloco_transcript} if bloco_transcript else {}),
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
        "manifest": episode_manifest_path(c.root, episode),
        "sha1": sha1,
        "episode": episode,
        "asset_id": asset_id,
        "descrito": bool(visual),
        "reutilizado": False,
        "aviso": aviso,
        "catalogo_atualizado": catalogo_atualizado,
        "has_audio": has_audio,
        "refresh": bool(refresh),
        "backup": str(backup_path) if backup_path is not None else None,
        "transcript": bloco_transcript,
    }
    if describe and not visual:
        # Obrigatório sem bypass: item+folha preservados, mas NÃO é sucesso. Retry rastreável:
        # o backfill re-descreve só os pendentes/magros deste episódio a partir da folha.
        raise SystemExit(
            f"asset baixado mas SEM descrição por visão (obrigatória): {aviso}. "
            f"Arquivo preservado em {final}; folha em {frames_file}; item pendente "
            f"(describe_status=pending) em {episode_manifest_path(c.root, episode)} "
            f"(asset:{sha1[:12]}). Retry: clippia assets-describe-episode "
            f"--campaign <campanha> --episode {episode} "
            f"(ou rode de novo com --no-describe para aceitar o pendente explicitamente).")
    return retorno


def _origin_item_match(it: dict, provider: str, clip_id: str) -> bool:
    o = it.get("origin") if isinstance(it.get("origin"), dict) else {}
    return str(o.get("provider") or "") == str(provider) and str(o.get("clip_id") or "") == str(clip_id)


def _resolve_candidate(ref: str, br_root: Path | None = None):
    """`clipcafe:<id>` -> Candidate do cache `candidate.json` do preview (spike S5).

    Sem endpoint por id no provedor: o cache gravado pela busca é a fonte; ausente,
    erro nomeado pedindo a busca de novo (nunca adivinha mídia). Denylist é
    consultada aqui (última linha vence) antes de qualquer rede/ffmpeg."""
    from ..assets.search.candidates import Candidate
    from ..assets.search import preview as search_preview

    provider, sep, cid = str(ref or "").partition(":")
    provider, cid = provider.strip().lower(), cid.strip()
    if not sep or provider != "clipcafe" or not cid.isdigit():
        raise SystemExit(f"--from invalido: {ref!r} (use clipcafe:<clipID numerico>, ex.: clipcafe:6497404)")
    root = search_preview._root(br_root)
    # Denylist primeiro (bloqueante): excluido sai com motivo, sem gerar preview/download.
    try:
        entry = search_preview._index_entry(root, f"{provider}:{cid}")
    except Exception as e:
        raise SystemExit(f"--from {provider}:{cid}: nao consegui ler a denylist ({root}: {e}); nada baixado") from e
    if entry is not None and entry.get("veredito") == "excluido":
        raise SystemExit(f"--from {provider}:{cid}: candidato na denylist (excluido: "
                         f"{entry.get('motivo') or 'sem motivo'}); rode `clippia asset-search` de novo "
                         "para ver candidatos vivos")
    p = root / f"{provider}-{cid}" / "candidate.json"
    if not p.is_file():
        raise SystemExit(f"--from {ref}: candidato nao esta em cache ({p}); "
                         "rode `clippia asset-search \"<descricao>\"` de novo e baixe o candidato")
    import json as _json
    try:
        d = _json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise SystemExit(f"--from {ref}: candidate.json corrompido ({p}: {e}); rode a busca de novo") from e
    if not isinstance(d, dict) or str(d.get("provider") or "") != provider or str(d.get("id") or "") != cid:
        raise SystemExit(f"--from {ref}: candidate.json diverge da referencia "
                         f"(provider={d.get('provider')!r} id={d.get('id')!r}); rode a busca de novo")
    fields = Candidate.__dataclass_fields__  # type: ignore[attr-defined]
    return Candidate(**{k: d.get(k) for k in fields if k in d})


def download_asset_from_candidate(c: Campaign, clip: str, candidate, *, conceito: str = "", note: str = "",
                                  override_window=None, skip_preview: bool = False,
                                  runner: Callable = subprocess.run, describer_sheet: Callable | None = None,
                                  preview_describer: Callable | None = None, describe: bool = True,
                                  with_audio: bool = False, refresh: bool = False,
                                  transcribe: bool = True, transcriber: Callable | None = None,
                                  br_root: Path | None = None, probe: Callable | None = None) -> dict:
    """Baixa o recorte de um Candidate externo pela cauda oficial de `download_asset`.

    Janela: preview por folha (veredito) por padrão; `override_window=(inicio, fim)` ou
    `skip_preview` com override dispensa o preview (bypass registrado no `origin`).
    Conceito: `--concept` (arg) > query gravada na busca (`candidate.query`) > `note`;
    sem nenhum, erro nomeado — nunca julga sem conceito.
    """
    from ..assets.search import preview as search_preview

    # Denylist na entrada (defesa em profundidade): excluido nem gera preview/download,
    # mesmo se a pasta do preview tiver sobrevivido ao bloqueio. Erro de leitura/leitura
    # do indice NAO e silenciado: vira erro nomeado (nunca baixa candidato duvidoso).
    _root = search_preview._root(br_root)
    try:
        _entry = search_preview._index_entry(_root, candidate.ref)
    except SystemExit:
        raise
    except Exception as e:
        raise SystemExit(f"--from {candidate.ref}: nao consegui ler a denylist ({_root}: {e}); nada baixado") from e
    if _entry is not None and _entry.get("veredito") == "excluido":
        raise SystemExit(f"--from {candidate.ref}: candidato na denylist (excluido: "
                         f"{_entry.get('motivo') or 'sem motivo'}); nada baixado")

    url = candidate.page_url or candidate.media_url or candidate.hls_url
    if not url:
        raise SystemExit(f"--from {candidate.ref}: candidato sem URL de pagina/midia")
    resolved_concept = (conceito or "").strip() or (getattr(candidate, "query", "") or "").strip() or (note or "").strip()
    window_source = "preview"
    verdict_raw = None
    if override_window is not None:
        try:
            a, b = float(override_window[0]), float(override_window[1])
        except Exception:
            raise SystemExit(f"--start/--dur invalidos: {override_window!r} (use inicio e fim em segundos)")
        if b <= a:
            raise SystemExit("--dur invalido com --from: fim deve ser maior que o inicio")
        if a < 0:
            raise SystemExit("--start invalido com --from: nao pode ser negativo")
        cand_dur = getattr(candidate, "duration_s", None)
        if cand_dur is not None:
            try:
                if b > float(cand_dur):
                    raise SystemExit(f"--start/--dur alem do fim do clipe ({cand_dur}s): "
                                     f"janela {a}-{b}s nao cabe; ajuste ou rode o preview")
            except (TypeError, ValueError):
                pass
        start, dur = a, b - a
        window_source = "override"
    elif skip_preview:
        raise SystemExit("--skip-preview sem --start/--dur: sem janela definida nao ha o que recortar "
                         "(passe --start/--dur ou rode o preview)")
    else:
        if not resolved_concept:
            raise SystemExit("--from sem conceito: passe --concept \"<o que aparece>\" "
                             "(ou rode a busca antes, que grava a query no candidate.json)")
        anchor_window = None
        if (getattr(candidate, "scope", "") or "") == "dialog":
            try:
                from ..assets.search.clipcafe import ClipCafeClient as _CC
                _anch = _CC().anchor(str(candidate.id), resolved_concept)
            except Exception:
                _anch = None
            if _anch:
                anchor_window = (_anch["startSec"], _anch["endSec"])
        v = search_preview.preview_candidate(
            candidate, resolved_concept, br_root=br_root, runner=runner, describer=preview_describer,
            anchor_window=anchor_window)
        if v.blocked:
            raise SystemExit(f"preview reprovou {candidate.ref}: {v.motivo}; nada baixado "
                             f"(veredito na denylist; folha em {v.sheet})")
        if v.best_window is None:
            raise SystemExit(f"preview {candidate.ref}: veredito sem janela; nada baixado")
        start, end = v.best_window
        dur = end - start
        verdict_raw = v.raw

    # Reuso por proveniência: mesmo provedor+clip+janela (±0,2 s) já descrito -> sem baixar de novo.
    # (download_asset casa por url/video_id; aqui o url e a pagina do provedor, entao o reuso
    # por origin e checado antes, reutilizando a mesma folha/manifesto.)
    if not refresh:
        from core.cliplayout import parse_clip_ref as _pcr, episode_assets_dir as _ead
        # episodio resolvido pelo mesmo caminho do download_asset (clip.json/yaml)
        cr = _pcr(c.root, clip)
        if cr.folder.is_dir():
            metadados = settings().naming.clipes["metadados"]
            ep = _episode_do_clip(cr.folder, cr.folder / metadados)
            if ep:
                try:
                    itens = load_episode_manifest(c.root, ep).get("items") or {}
                except Exception:
                    itens = {}
                for sha, it in itens.items():
                    if not _origin_item_match(it, candidate.provider, candidate.id):
                        continue
                    req = ((it.get("clip") or {}).get("requested") or {})
                    try:
                        if abs(float(req.get("start_s", -1)) - start) > 0.2 or abs(float(req.get("dur_s", -1)) - dur) > 0.2:
                            continue
                    except (TypeError, ValueError):
                        continue
                    # arquivo em disco? (broll global ou legado)
                    _br = broll_para_campanha(c.root)
                    nome = Path(str(it.get("file") or "")).name
                    cands = ([_br / nome, _br / f"{str(sha)[:12]}-{nome}"] if _br is not None else []) \
                        + [_ead(c.root, ep) / str(it.get("file") or "")]
                    final_ok = next((p for p in cands if p.is_file()), None)
                    if final_ok is None:
                        continue
                    if with_audio and not _has_audio_do_item(it):
                        continue
                    frames_dir = broll_subdir("frames", _br) if _br is not None else episode_manifest_dir(c.root, ep)
                    folha = frames_dir / Path(str(it.get("frames") or f"{it.get('file')}.frames.jpg")).name
                    visual = it.get("visual") or {}
                    descrito_ok = (str(visual.get("read_by") or "").strip()
                                   and not api.describe.visual_erros(visual))
                    if descrito_ok:
                        # Backfill oportunístico de transcript (item com áudio sem transcript).
                        bloco_orig = None
                        if with_audio and transcribe and _has_audio_do_item(it):
                            bloco_orig = _transcript_backfill(c, ep, str(sha), final_ok, runner, transcriber)
                        elif isinstance(it.get("transcript"), dict):
                            bloco_orig = it["transcript"]
                        register_asset_use(c.root, ep, str(sha), cr.folder.name)
                        return {"arquivo": final_ok, "dur_s": it.get("duration_s"), "sheet": folha,
                                "manifest": episode_manifest_path(c.root, ep), "sha1": str(sha),
                                "episode": ep, "asset_id": f"asset:{str(sha)[:12]}",
                                "descrito": True, "reutilizado": True,
                                "has_audio": _has_audio_do_item(it), "refresh": False, "backup": None, "aviso": "",
                                "transcript": bloco_orig}
                    # Pendente por origin (mesma tolerancia ±0,2 s): redescreve a folha
                    # preservada SEM baixar/recortar de novo (espelho do P6 da cauda).
                    if describe:
                        if not folha.is_file():
                            folha.parent.mkdir(parents=True, exist_ok=True)
                            sheet(final_ok, folha, runner, it.get("duration_s"))
                        falha_p = ""
                        bloco_p = None
                        if not folha.is_file():
                            falha_p = f"folha de quadros nao gerada: {folha}"
                        else:
                            try:
                                bloco_p, err_p = (describer_sheet or default_describer)(folha)
                                if err_p or not bloco_p:
                                    raise RuntimeError(err_p or "describer nao devolveu bloco visual")
                                bloco_p = api.schema.normalize_visual(bloco_p)
                                erros_p = api.describe.visual_erros(bloco_p)
                                if erros_p:
                                    raise RuntimeError("visual invalido: " + "; ".join(erros_p))
                            except (Exception, SystemExit) as e:
                                from core.llm_client import mask
                                falha_p = mask(str(e))[:200]
                                bloco_p = None
                        _man = load_episode_manifest(c.root, ep)
                        _item = _man["items"].get(str(sha))
                        if _item is not None:
                            if bloco_p:
                                _item["visual"] = bloco_p
                                _item["describe_status"] = "described"
                                _item["describe_error"] = ""
                                bloco_tr_p = None
                                if with_audio and transcribe and _has_audio_do_item(it):
                                    bloco_tr_p = _transcript_faltando(_item, final_ok, runner, transcriber)
                                    if bloco_tr_p:
                                        _item["transcript"] = bloco_tr_p
                                save_episode_manifest(c.root, ep, _man)
                                register_asset_use(c.root, ep, str(sha), cr.folder.name)
                                _atualiza_projecao(c)
                                return {"arquivo": final_ok, "dur_s": it.get("duration_s"), "sheet": folha,
                                        "manifest": episode_manifest_path(c.root, ep), "sha1": str(sha),
                                        "episode": ep, "asset_id": f"asset:{str(sha)[:12]}",
                                        "descrito": True, "reutilizado": True,
                                        "has_audio": _has_audio_do_item(it), "refresh": False,
                                        "backup": None, "aviso": "",
                                        "transcript": bloco_tr_p or _item.get("transcript")}
                            _item["describe_status"] = "pending"
                            _item["describe_error"] = falha_p[:200]
                            save_episode_manifest(c.root, ep, _man)
                            raise SystemExit(
                                f"asset clipcafe:{candidate.id} ja baixado mas SEM descricao por visao "
                                f"(obrigatoria): {falha_p}; arquivo preservado em {final_ok}; folha em {folha}; "
                                f"item pendente (asset:{str(sha)[:12]}). Retry quando a visao responder "
                                f"(ou --no-describe para aceitar o pendente).")

    origin = {
        "provider": candidate.provider, "clip_id": str(candidate.id), "slug": candidate.slug,
        "title": candidate.title, "source_title": candidate.source_title,
        "imdb": candidate.imdb, "movie_slug": candidate.source_slug,
        "query": candidate.query, "scope": candidate.scope, "sim": candidate.score,
        "scene": candidate.scene, "match_in": candidate.match_in,
        "window_source": window_source, "concept": resolved_concept,
        "preview_verdict": verdict_raw,
    }

    # Validar clipe/episodio ANTES de rede/ffmpeg (mesmo erro do fluxo YouTube):
    from core.cliplayout import parse_clip_ref as _pcr2
    _cr_pre = _pcr2(c.root, clip)
    if not _cr_pre.folder.is_dir():
        raise SystemExit(f"--clip {clip!r}: o clipe nao existe ({_cr_pre.folder}); crie/monte o clipe antes de baixar B-roll")
    _ep_pre = _episode_do_clip(_cr_pre.folder, _cr_pre.folder / settings().naming.clipes["metadados"])
    if not _ep_pre:
        raise SystemExit("nao foi possivel determinar o episodio do clipe (clip.json/clip.yaml sem episode em _fontes/)")

    # Recorte direto da mídia do provedor (mp4 com seek; HLS como fallback) p/ temp sob
    # `.metadata/` do broll (mesmo filesystem; fora da raiz varrida pelo catalogo),
    # depois a cauda oficial faz nome final/probe/folha/visão/manifesto.
    media = candidate.media_url or candidate.hls_url
    if not media:
        raise SystemExit(f"--from {candidate.ref}: candidato sem midia direta (mp4/HLS)")
    import tempfile as _tf
    import uuid as _uuid
    broll_dir = broll_para_campanha(c.root) or episode_assets_dir(c.root, _ep_pre)
    broll_dir.mkdir(parents=True, exist_ok=True)
    _work = broll_subdir("logs", broll_para_campanha(c.root)) if broll_para_campanha(c.root) is not None else None
    if _work is None:
        _work = episode_manifest_dir(c.root, _ep_pre)
    _work.mkdir(parents=True, exist_ok=True)
    # Sweep de tempdirs stale de cortes interrompidos (kill/timeout antigo).
    try:
        for _stale in _work.glob(".tmp-clipcafe-*"):
            if _stale.is_dir():
                import shutil as _sh0
                _sh0.rmtree(_stale, ignore_errors=True)
    except Exception:
        pass
    tmpdir = Path(_tf.mkdtemp(dir=_work, prefix=".tmp-clipcafe-"))
    prov_name = f"asset-{_uuid.uuid4().hex[:8]}"
    prov_file = tmpdir / f"{prov_name}.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:g}", "-i", media,
           "-t", f"{dur:g}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]
    if with_audio:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    else:
        cmd += ["-an"]
    cmd += [str(prov_file)]
    try:
        r = runner(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode != 0 or not prov_file.is_file():
            raise SystemExit(f"--from {candidate.ref}: ffmpeg falhou ao recortar a midia do provedor "
                             f"(exit {r.returncode}): {(getattr(r, 'stderr', '') or '')[-300:]}")
        return download_asset(c, clip, url, start, dur, note, dl=None, runner=runner,
                              describer=describer_sheet, describe=describe,
                              with_audio=with_audio, refresh=refresh,
                              transcribe=transcribe, transcriber=transcriber,
                              origin_candidate=origin, fetched_file=prov_file, probe=probe)
    finally:
        import shutil as _sh
        _sh.rmtree(tmpdir, ignore_errors=True)


def read_json(path: Path) -> dict:
    import json
    return json.loads(path.read_text(encoding="utf-8"))