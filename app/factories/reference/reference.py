"""Referências de estilo (passo 3 do fluxo de edição assistida): baixar 3 a 5 vídeos de criadores, medir o que dá para medir sem LLM,
e juntar tudo num guia de estilo.

  ref-add      baixa (yt-dlp) para content/referencias/<slug>/ e extrai áudio
  ref-analyze  mede: duração, resolução, cortes (mudança de cena), duração média de plano, palavras por minuto (Whisper), pausas,
               loudness (EBU R128) e gera contact sheets (1 sheet por 30 s) para a leitura visual
  ref-style    agrega as análises em docs/planejamento/03_estilo/guia-de-estilo.md (números + espaço para as observações qualitativas)

O que exige olhar (posição/tamanho/animação da legenda, tipo de gráfico, ritmo do motion) NÃO é medido aqui: a skill `/estudo-de-referencia`
manda ler as contact sheets e preencher a seção qualitativa. Nada daqui escreve fora de content/referencias/ e docs/planejamento/03_estilo/.
"""
from __future__ import annotations

import bisect
import json
import math
import re
import shutil
import statistics as st
import subprocess
import tempfile
from pathlib import Path

from core.atomicio import read_json, write_json, write_text
from core.paths import Campaign, PROJECT_ROOT
from core.sheets import FramePick, make_sheet, select_frames, shot_scores, write_sheet_manifest

REF_ROOT = PROJECT_ROOT / "content" / "referencias"
STYLE_DOC = PROJECT_ROOT / "docs" / "planejamento" / "03_estilo" / "guia-de-estilo.md"
SCENE_THR = 0.25        # corte duro (câmera/plano)
SOFT_THR = 0.06         # mudança suave: troca de gráfico, fade, motion em fundo escuro (0.25 não vê nada nesses vídeos)
PAUSE_S = 0.35


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def validate_slug(slug: str) -> str:
    """Slug é o nome de UMA pasta dentro de content/referencias/, nunca um caminho."""
    p = Path(slug)
    if not slug or p.name != slug or p.is_absolute() or p.drive or ".." in p.parts or "/" in slug or "\\" in slug:
        raise SystemExit(f"slug inválido ({slug!r}); use só o nome da pasta em content/referencias/ (sem '/' ou '..')")
    return slug


def add(url: str, slug: str) -> Path:
    d = REF_ROOT / validate_slug(slug)
    d.mkdir(parents=True, exist_ok=True)
    r = _run(["yt-dlp", "-o", str(d / "video.%(ext)s"), "--write-info-json", "--no-progress", "--no-playlist", url])
    if r.returncode != 0:
        raise SystemExit(f"yt-dlp falhou: {r.stderr[-400:]}")
    info = next(d.glob("video.info.json"), None)
    if info:
        info.replace(d / "info.json")
    vid = next(p for p in d.glob("video.*") if p.suffix.lower() in (".mp4", ".webm", ".mkv"))
    r = _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(vid), "-ac", "1", "-ar", "16000", str(d / "audio.wav")])
    if r.returncode != 0:
        raise SystemExit(f"ffmpeg falhou: {r.stderr[-300:]}")
    return d


def probe(video: Path) -> dict:
    from core.media_probe import probe_video
    d = probe_video(video, with_fps=True)
    return {"w": d["w"], "h": d["h"], "fps": round(d["fps"], 2), "dur": round(d["dur"], 2)}


def scene_cuts(video: Path, thr: float = SCENE_THR) -> list[float]:
    r = _run(["ffmpeg", "-hide_banner", "-i", str(video), "-an", "-vf", f"select='gt(scene,{thr})',showinfo", "-f", "null", "-"])
    return [round(float(m), 2) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)]


def loudness(video: Path) -> float | None:
    """LUFS integrado (Summary do ebur128) — core.media_probe.

    CORRECÇÃO nomeada: antes pegava o último `I:` qualquer do stderr
    (podia ser momentâneo); agora lê só o integrado do Summary.
    """
    from core.media_probe import measure_ebur128
    return measure_ebur128(video, timeout=None)["lufs_i"]


def transcribe(wav: Path, model: str = "small") -> dict:
    """Whisper com palavras: delega à factory `transcribe` (uma só implementação; carrega o wav em numpy, sem PyAV)."""
    from ..transcribe.transcribe import transcribe_words
    return transcribe_words(wav, model)


def contact_sheets(video: Path, out_dir: Path, window_s: float = 30.0, every_s: float = 2.0, tile_long: int = 640) -> list[str]:
    """UMA sheet por janela de `window_s` s, cena-aware: 1 quadro no meio de cada plano
    (`core.sheets.select_frames` sobre os cortes relativos à janela) + relleno uniforme a
    cada `every_s` onde não há corte — sem corte na janela, o relleno reproduz a grelha
    uniforme. A grade segue a proporção do vídeo (vertical 5 colunas, horizontal 3).
    Tiles rotulados com tempo absoluto + shot global; manifesto `sheet_NN.json`
    (schema sheet/1) ao lado de cada `sheet_NN.jpg`. Falha ao montar uma janela
    levanta `SystemExit` nomeado (apagando o jpg parcial) — nunca some em silêncio."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("sheet_*.jpg", "sheet_*.json"):
        for old in out_dir.glob(pattern):
            old.unlink()
    pr = probe(video)
    portrait = pr["h"] > pr["w"]
    cols = 5 if portrait else 3
    # `tile_long` é o lado maior do tile; no core, o parâmetro é a largura.
    tile_w = max(2, (round(tile_long * pr["w"] / pr["h"]) // 2) * 2) if portrait else tile_long
    cuts = scene_cuts(video)
    global_cuts = sorted({c for c in cuts if 0.0 < c < pr["dur"]})
    made = []
    for k in range(int(pr["dur"] / window_s - 1e-6) + 1):
        t0 = k * window_s
        if t0 + 1.0 > pr["dur"]:                      # sobra de menos de 1 s não vira sheet
            break
        t1 = min(t0 + window_s, pr["dur"])
        rel_cuts = [c - t0 for c in global_cuts if t0 < c < t1]
        picks = select_frames(t1 - t0, rel_cuts, fill_every_s=every_s)
        if not picks:
            continue
        # Remapeia para a linha do vídeo (t absoluto, shot global em
        # `shots_from_cuts(dur, cuts)`), para rótulo e manifesto buscarem na fonte.
        offset = bisect.bisect_right(global_cuts, t0)
        picks_abs = [FramePick(t0 + p.t, offset + p.shot, p.score) for p in picks]
        fp = out_dir / f"sheet_{k + 1:02d}.jpg"
        if not make_sheet(video, fp, picks_abs, cols=cols, tile_w=tile_w, labels=True):
            fp.unlink(missing_ok=True)
            raise SystemExit(f"contact_sheets: make_sheet falhou na janela {k + 1} ({t0:.1f}-{t1:.1f}s); "
                             f"{fp.name} nao foi gerado (segmento fora da leitura de estilo)")
        manifest_path = fp.with_suffix(".json")
        try:
            write_sheet_manifest(manifest_path, video.name, pr["dur"], picks_abs)
        except Exception as exc:
            fp.unlink(missing_ok=True)
            manifest_path.unlink(missing_ok=True)
            raise SystemExit(f"contact_sheets: manifesto invalido em {manifest_path.name} ({exc}); "
                             f"par nao gravado") from exc
        made.append(fp.name)
    return made


def highlights_sheet(video: Path, out_dir: Path, top_k: int = 24, *, per_minute: float | None = None) -> dict:
    """Highlights do episódio: quadros por mudança visual do vídeo inteiro.

    Cortes do vídeo inteiro -> `select_frames(fill_every_s=8.0)` -> `shot_scores` ->
    seleção (desempate por `t`; score None/NaN ranqueia por último), reordenada
    cronologicamente para a grade (`make_sheet` cols=4, tile_w=360, rotulado) em
    `out_dir/highlights.jpg`. Com `per_minute=None` (default), a seleção é o top-K
    global por score dos `top_k` maiores. Com `per_minute` > 0, o vídeo é dividido
    em buckets de `60/per_minute` s e entra o melhor score de cada bucket (`top_k`
    é ignorado) — densidade configurável (1, 2, 4 por minuto) com cobertura do EP.
    O manifesto `highlights.json` (schema sheet/1, reaproveitando
    `write_sheet_manifest` + `selected: bool` por frame via leitura/reescrita
    atômica) lista TODOS os picks: a sheet é a seleção, o manifesto é o índice
    inteiro. Falha ao montar a sheet — ou manifesto relido inválido/fora de
    ordem — levanta `SystemExit` nomeado apagando o par parcial; nunca some em
    silêncio nem deixa metade do par de pé.
    """
    try:
        k = int(top_k)
    except (TypeError, ValueError, OverflowError):
        raise SystemExit(f"highlights_sheet: top_k invalido ({top_k!r}); use um inteiro >= 1") from None
    if k < 1:
        raise SystemExit(f"highlights_sheet: top_k invalido ({top_k!r}); use um inteiro >= 1")
    pm: float | None
    if per_minute is None:
        pm = None
    else:
        try:
            pm = float(per_minute)
        except (TypeError, ValueError, OverflowError):
            raise SystemExit(f"highlights_sheet: per_minute invalido ({per_minute!r}); use None ou um numero > 0") from None
        if not math.isfinite(pm) or pm <= 0:
            raise SystemExit(f"highlights_sheet: per_minute invalido ({per_minute!r}); use None ou um numero > 0")
    out_dir.mkdir(parents=True, exist_ok=True)
    sheet_path = out_dir / "highlights.jpg"
    manifest_path = out_dir / "highlights.json"
    # Limpa o par anterior (como contact_sheets): falha nova nunca deixa manifesto velho de pé.
    sheet_path.unlink(missing_ok=True)
    manifest_path.unlink(missing_ok=True)
    duration = float(probe(video)["dur"])
    picks = select_frames(duration, scene_cuts(video), fill_every_s=8.0)
    if not picks:
        raise SystemExit(f"highlights_sheet: nenhum quadro selecionado em {video.name} ({duration:.1f}s)")
    scored = shot_scores(video, picks)
    if not scored:
        raise SystemExit(f"highlights_sheet: shot_scores nao pontuou nenhum quadro de {video.name}")

    def _rank(i: int) -> tuple[float, float]:
        p = scored[i]
        try:
            s = float(p.score) if p.score is not None else float("-inf")
        except (TypeError, ValueError):
            s = float("-inf")
        if math.isnan(s):
            s = float("-inf")
        return (-s, float(p.t))

    if pm is None:
        selected_idx = set(sorted(range(len(scored)), key=_rank)[:k])
        bucket_s: float | None = None
    else:
        bucket_s = 60.0 / pm
        # Laço sobre os picks (nunca sobre range(n_buckets)): bucket vazio não
        # seleciona nada, então per_minute gigante não explode em memória.
        last_bucket = int(duration // bucket_s)
        best: dict[int, int] = {}
        for i, p in enumerate(scored):
            b = min(int(float(p.t) // bucket_s), last_bucket)
            cur = best.get(b)
            if cur is None or _rank(i) < _rank(cur):
                best[b] = i
        selected_idx = set(best.values())
    selected = [scored[i] for i in sorted(selected_idx, key=lambda i: float(scored[i].t))]
    if not make_sheet(video, sheet_path, selected, cols=4, tile_w=360, labels=True):
        sheet_path.unlink(missing_ok=True)
        raise SystemExit(f"highlights_sheet: make_sheet falhou ({sheet_path.name} nao foi gerado); "
                         f"selecionados nao exibidos (manifesto nao gravado)")
    try:
        write_sheet_manifest(manifest_path, video.name, duration, scored)
        doc = read_json(manifest_path)
        frames = doc.get("frames") if isinstance(doc, dict) else None
        if not isinstance(frames, list) or len(frames) != len(scored) or not all(isinstance(f, dict) for f in frames):
            raise ValueError(f"frames nao conferem com os {len(scored)} picks")
        # O `selected` vai por índice (o core preserva a ordem); confere o alinhamento
        # t/shot frame a frame para um manifesto reordenado nunca ser marcado errado.
        for pick, frame in zip(scored, frames):
            if round(float(frame["t"]), 3) != round(float(pick.t), 3) or int(frame["shot"]) != int(pick.shot):
                raise ValueError(f"frame {frame!r} fora de ordem (esperado t={pick.t}, shot={pick.shot})")
        for i, frame in enumerate(frames):
            frame["selected"] = i in selected_idx
        write_json(manifest_path, doc, indent=1)
    except Exception as exc:
        sheet_path.unlink(missing_ok=True)
        manifest_path.unlink(missing_ok=True)
        raise SystemExit(f"highlights_sheet: manifesto invalido em {manifest_path.name} ({exc}); "
                         f"par nao gravado ('selected' nao aplicado)") from exc
    return {
        "sheet": str(sheet_path),
        "manifest": str(manifest_path),
        "n_picks": len(scored),
        "n_selected": len(selected),
        "duration_s": duration,
        "per_minute": pm,
        "bucket_s": bucket_s,
    }


def episode_video(c, episode: str = "") -> Path:
    """Vídeo fonte do episódio (somente leitura).

    Com mapa de fontes (`core.sources.escolher`, via `documentos/fontes.yaml`),
    o arquivo declarado do episódio é a fonte — 2+ vídeos em `bruto/` é o caso
    normal de campanha com várias lives. Sem mapa: exatamente um vídeo ->
    ele; nenhum ou mais de um -> SystemExit nomeando os candidatos. Nunca
    escolher por ordem alfabética nem escrever em `bruto/` (regra dura).
    """
    from core import sources
    ep = c.episode_id(episode) if hasattr(c, "episode_id") else episode
    try:
        fonte = sources.escolher(c, ep)
    except Exception:  # sem mapa legível (SystemExit de load ou AttributeError em fake): cai para o glob nomeado abaixo
        fonte = None
    if fonte is not None and Path(fonte.arquivo).is_file():
        return Path(fonte.arquivo)
    exts = {".mp4", ".webm", ".mkv"}
    cands = sorted(p for p in Path(c.bruto).iterdir() if p.is_file() and p.suffix.lower() in exts) \
        if Path(c.bruto).is_dir() else []
    if fonte is not None:
        raise SystemExit(f"highlights: fonte declarada de {ep!r} ausente em disco: {fonte.arquivo}")
    if not cands:
        raise SystemExit(f"highlights: nenhum vídeo em {c.bruto} (bruto/ do episódio); baixe com `clippia download-episode` antes")
    if len(cands) > 1:
        nomes = ", ".join(p.name for p in cands)
        raise SystemExit(f"highlights: {len(cands)} vídeos em {c.bruto} ({nomes}) e sem fontes.yaml ligando episódio→arquivo; não escolho por conta própria")
    return cands[0]


def cmd_highlights(a) -> dict:
    """`clippia highlights`: highlights sheet do episódio (fase automática do workflow).

    Resolve o vídeo em `bruto/` (somente leitura), chama `highlights_sheet` com
    precedência CLI (--per-minute/--top-k) > settings/engines.yaml > defaults, e
    grava o par em `transcricao/audio/`: `highlights-<ep>.jpg/.json` quando a
    campanha tem 2+ lives, senão `highlights.jpg/.json`. Retorna os caminhos e
    as contagens (para --json e para o handoff).
    """
    from core import sources
    from core.settings import load as _load_settings
    c = Campaign.find(a.campaign)
    ep = c.episode_id(getattr(a, "episode", "") or "")
    eng = _load_settings().engines
    pm = a.per_minute if getattr(a, "per_minute", None) is not None else eng.sheets_per_minute
    if pm is not None:
        try:
            pm = float(pm)
        except (TypeError, ValueError, OverflowError):
            raise SystemExit(f"highlights: per_minute invalido ({pm!r}); use um numero > 0") from None
        if not math.isfinite(pm) or pm <= 0:
            raise SystemExit(f"highlights: per_minute invalido ({pm!r}); use um numero > 0")
    top_k = a.top_k if getattr(a, "top_k", None) is not None else eng.sheets_top_k
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
        raise SystemExit(f"highlights: top_k invalido ({top_k!r}); use um inteiro >= 1")
    video = episode_video(c, ep)
    n_lives = len(sources.load(c))
    stem = f"highlights-{ep}" if n_lives > 1 else "highlights"
    out_dir = c.transcricao / "audio"
    with tempfile.TemporaryDirectory(prefix=f"highlights-{ep}-") as tmp:
        got = highlights_sheet(video, Path(tmp), top_k=top_k, per_minute=pm)
        out_dir.mkdir(parents=True, exist_ok=True)
        jpg = out_dir / f"{stem}.jpg"
        js = out_dir / f"{stem}.json"
        shutil.copy2(Path(tmp) / "highlights.jpg", jpg)
        shutil.copy2(Path(tmp) / "highlights.json", js)
    print(f"highlights ({ep}): {got['n_selected']} selecionados de {got['n_picks']} picks "
          f"({got['duration_s']:.1f}s) -> {jpg}")
    return {"episodio": ep, "sheet": str(jpg), "manifest": str(js),
            "n_picks": got["n_picks"], "n_selected": got["n_selected"],
            "duration_s": got["duration_s"], "per_minute": pm, "top_k": top_k}


def analyze(d: Path, model: str = "small") -> dict:
    vid = next(p for p in d.glob("video.*") if p.suffix.lower() in (".mp4", ".webm", ".mkv"))
    pr = probe(vid)
    cuts = scene_cuts(vid)
    changes = scene_cuts(vid, SOFT_THR)
    edges = [0.0] + changes + [pr["dur"]]
    shots = [round(b - a, 2) for a, b in zip(edges, edges[1:]) if b - a > 0.05]
    tr = transcribe(d / "audio.wav", model)
    ws = tr["words"]
    span = (ws[-1]["e"] - ws[0]["s"]) if len(ws) > 1 else 0
    pauses = [round(b["s"] - a["e"], 2) for a, b in zip(ws, ws[1:]) if b["s"] - a["e"] >= PAUSE_S]
    first3 = " ".join(w["w"] for w in ws if w["s"] < 3.0)
    res = {
        "schema": "refstudy/1", "slug": d.name, **pr, "cuts": cuts, "n_cuts": len(cuts),
        "cuts_per_min": round(len(cuts) / pr["dur"] * 60, 1), "changes": changes, "n_changes": len(changes), "changes_per_min": round(len(changes) / pr["dur"] * 60, 1), "shot_mean_s": round(st.mean(shots), 2), "shot_median_s": round(st.median(shots), 2),
        "words": len(ws), "wpm": round(len(ws) / span * 60) if span else None, "speech_start_s": ws[0]["s"] if ws else None,
        "pauses_ge_350ms": len(pauses), "language": tr["language"], "lufs": loudness(vid), "hook_first_3s": first3,
        "sheets": contact_sheets(vid, d / "frames"), "scene_threshold": SCENE_THR, "soft_threshold": SOFT_THR,
    }
    write_json(d / "transcricao.json", tr, indent=1)
    write_text(d / "transcricao.txt", "\n".join(f"[{s['s']:5.1f}-{s['e']:5.1f}] {s['text']}" for s in tr["segments"]))
    write_json(d / "analise.json", res, indent=1)
    write_text(d / "analise.md", to_md(res, d))
    return res


def to_md(r: dict, d: Path) -> str:
    return f"""# {r['slug']}

- {r['w']}x{r['h']} · {r['fps']} fps · {r['dur']} s · idioma {r['language']} · {r['lufs']} LUFS
- **Cortes duros** (cena > {r['scene_threshold']}): {r['n_cuts']} ({r['cuts_per_min']}/min)
- **Mudanças visuais** (cena > {r['soft_threshold']}: cortes + troca de gráfico/fade): {r['n_changes']} ({r['changes_per_min']}/min) · intervalo médio {r['shot_mean_s']} s · mediana {r['shot_median_s']} s
- **Fala:** {r['words']} palavras · {r['wpm']} palavras/min · começa em {r['speech_start_s']} s · {r['pauses_ge_350ms']} pausas >= 350 ms
- **Gancho (3 s):** «{r['hook_first_3s']}»
- Contact sheets (1 sheet por 30 s, cena-aware: 1 quadro por plano com relleno uniforme a cada 2 s; tempo absoluto + shot em cada quadro, com manifesto `sheet_NN.json` ao lado): {', '.join(f'`frames/{s}`' for s in r['sheets'])}

> Limiar suave pode contar movimento dentro de um gráfico. Ler as sheets antes de concluir qualquer coisa sobre estilo.
"""


def style_guide(slugs: list[str] | None = None) -> Path:
    dirs = [REF_ROOT / validate_slug(s) for s in slugs] if slugs else sorted(p for p in REF_ROOT.iterdir() if (p / "analise.json").exists())
    rs = [read_json(d / "analise.json") for d in dirs if (d / "analise.json").exists()]
    if not rs:
        raise SystemExit("nenhuma referência analisada (rode ref-analyze)")
    med = lambda k: round(st.median([r[k] for r in rs if r.get(k) is not None]), 1)           # noqa: E731
    rows = "\n".join(f"| {r['slug']} | {r['dur']:.0f} | {r['cuts_per_min']} | {r['changes_per_min']} | {r['shot_median_s']} | {r['wpm']} | {r['pauses_ge_350ms']} | {r['lufs']} | {r['hook_first_3s'][:60]} |" for r in rs)
    old = STYLE_DOC.read_text(encoding="utf-8") if STYLE_DOC.exists() else ""
    qual = old.split("<!-- QUALITATIVO -->", 1)[1] if "<!-- QUALITATIVO -->" in old else """
## Observações qualitativas (preenchidas pela skill `/estudo-de-referencia`, lendo as contact sheets)
- **Legenda:** posição, tamanho, fonte, animação (palavra a palavra? destaque?), cor
- **Motion/gráficos:** tipo (cartões, pastas, contadores...), paleta, duração de cada gráfico, como entram/saem
- **Ritmo:** quando corta, quando muda de gráfico, o que acontece nos primeiros 3 s
- **Áudio:** música/sfx, volume relativo
- **O que copiar / o que NÃO copiar**
"""
    md = f"""# Guia de estilo (gerado de {len(rs)} referência(s) em `content/referencias/`)

Medianas: **{med('cuts_per_min')} cortes duros/min** · **{med('changes_per_min')} mudanças visuais/min** · plano mediano **{med('shot_median_s')} s** · **{med('wpm')} palavras/min** · **{med('lufs')} LUFS**.

| referência | s | cortes duros/min | mudanças/min | intervalo med. (s) | palavras/min | pausas >= 350 ms | LUFS | gancho (3 s) |
|---|---|---|---|---|---|---|---|---|
{rows}

Números vêm de `app/run.py ref-analyze` (determinístico). A seção abaixo NÃO é regerada: é onde a leitura visual fica.
<!-- QUALITATIVO -->{qual}"""
    write_text(STYLE_DOC, md)
    return STYLE_DOC
