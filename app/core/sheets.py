"""Sheets cena-aware: seleção de quadros por shot (com relleno uniforme onde não há corte),
ranking por mudança visual, grade rotulada e manifesto `sheet/1`.

`shots_from_cuts`/`select_frames` são puros (sem ffmpeg); `shot_scores`, `make_sheet` e
`write_sheet_manifest` são a parte com I/O. O `shot` de um pick é o índice 0-based do shot
em `shots_from_cuts(duration, cuts)`.
"""
from __future__ import annotations

import bisect
import math
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from core.atomicio import write_json
from core.frame import frame_rgb

SCHEMA = "sheet/1"
_FONT_ARIAL = r"C:\Windows\Fonts\arial.ttf"
_FONT_CANDIDATES = (_FONT_ARIAL,
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")


@dataclass
class FramePick:
    """Um quadro escolhido: instante `t`, índice `shot` que o contém e `score` (None até ranquear)."""

    t: float
    shot: int
    score: float | None = None


def shots_from_cuts(duration: float, cuts: Iterable[float]) -> list[tuple[float, float]]:
    """Shots `(início, fim)` cortando [0, duration] em `cuts` ordenados/deduplicados dentro de (0, duration).

    Cortes fora da faixa caem fora das fronteiras (equivalente a clampar e deduplicar);
    shots de duração <= 0 são removidos. Duração inválida/<= 0 -> lista vazia.
    """
    try:
        dur = float(duration)
    except (TypeError, ValueError):
        return []
    if not math.isfinite(dur) or dur <= 0:
        return []
    bounds = {0.0, dur}
    for c in cuts if cuts is not None else ():
        try:
            v = float(c)
        except (TypeError, ValueError):
            continue
        if 0.0 < v < dur:  # NaN/inf não passam na comparação
            bounds.add(v)
    edges = sorted(bounds)
    return [(a, b) for a, b in zip(edges, edges[1:]) if b - a > 0]


def _shot_at(shots: list[tuple[float, float]], t: float) -> int:
    """Índice do shot que contém `t` (último shot se `t` for o fim)."""
    starts = [a for a, _ in shots]
    return min(len(shots) - 1, max(0, bisect.bisect_right(starts, t) - 1))


def select_frames(
    duration: float,
    cuts: Iterable[float],
    *,
    min_gap_s: float = 1.0,
    fill_every_s: float = 8.0,
    max_frames: int | None = None,
) -> list[FramePick]:
    """Escolhe quadros: meio de cada shot, relleno uniforme em vão longo, teto por subamostragem.

    Picks a menos de `min_gap_s` do último mantido são descartados (fica o primeiro).
    Onde o vão entre picks consecutivos — contando 0 e `duration` como fronteiras, para um
    vídeo sem cortes virar grelha uniforme — passa de `1.5 * fill_every_s`, entram picks a
    cada `fill_every_s` a partir da fronteira esquerda (shot = o que contém o tempo), nunca
    a menos de `min_gap_s` do vizinho nem da âncora da direita (os mids são preservados).
    `max_frames` capa por subamostragem uniforme determinística (inclui primeiro/último).
    Saída sempre ordenada por `t`. Duração <= 0 -> lista vazia.
    """
    try:
        dur = float(duration)
    except (TypeError, ValueError):
        return []
    if not math.isfinite(dur) or dur <= 0:
        return []
    try:
        min_gap = float(min_gap_s)
    except (TypeError, ValueError):
        min_gap = 0.0
    if not math.isfinite(min_gap) or min_gap < 0:
        min_gap = 0.0
    try:
        fill_every = float(fill_every_s)
    except (TypeError, ValueError):
        fill_every = 0.0
    if not math.isfinite(fill_every) or fill_every <= 0:
        fill_every = 0.0  # relleno desligado

    shots = shots_from_cuts(dur, cuts)
    if not shots:
        return []

    base: list[FramePick] = []
    for i, (a, b) in enumerate(shots):
        t = (a + b) / 2.0
        if base and t - base[-1].t < min_gap:
            continue
        base.append(FramePick(t, i))

    picks = list(base)
    if fill_every > 0:
        anchors = [0.0, *(p.t for p in base), dur]
        for left, right in zip(anchors, anchors[1:]):
            if right - left <= 1.5 * fill_every:
                continue
            k = 1
            last = left
            while True:
                t = left + k * fill_every
                if t >= right - 1e-9:
                    break
                if t - last >= min_gap and right - t >= min_gap:
                    picks.append(FramePick(t, _shot_at(shots, t)))
                    last = t
                k += 1
    picks.sort(key=lambda p: p.t)

    if max_frames is not None:
        try:
            cap = int(max_frames)
        except (TypeError, ValueError):
            cap = len(picks)
        if cap <= 0:
            return []
        if len(picks) > cap:
            if cap == 1:
                picks = picks[:1]
            else:
                idx: list[int] = []
                for i in range(cap):
                    j = round(i * (len(picks) - 1) / (cap - 1))
                    if not idx or j != idx[-1]:
                        idx.append(j)
                picks = [picks[j] for j in idx]
    return picks


def shot_scores(video: Path | str, picks: Sequence[FramePick]) -> list[FramePick]:
    """Ranqueia picks por mudança visual: |frame_rgb(t) - frame_rgb(t anterior)| médio (320×180).

    Somente o primeiro pick, se o frame dele for extraído, recebe 0.0; pick sem frame ou
    sem predecessor com frame (ex.: o primeiro falhou) recebe `score=None`, nunca um 0.0
    padrão. Os demais seguem pontuados contra o predecessor imediato.
    Devolve picks novos (não muta a entrada).
    """
    src = Path(video)
    out: list[FramePick] = []
    prev: np.ndarray | None = None
    for i, pick in enumerate(picks):
        cur: np.ndarray | None = None
        try:
            arr = np.asarray(frame_rgb(src, float(pick.t), 320, 180), dtype=np.float32)
            if arr.size:
                cur = arr
        except Exception:
            cur = None
        score: float | None = None
        if cur is not None:
            if i == 0:
                score = 0.0
            elif prev is not None:
                try:
                    score = float(np.mean(np.abs(cur - prev)))
                except Exception:
                    score = None
        out.append(FramePick(float(pick.t), int(pick.shot), score))
        prev = cur
    return out


def _legivel(p) -> bool:
    try:
        return Path(p).is_file() and os.access(p, os.R_OK)
    except (OSError, ValueError):
        return False


def _fontfile(font: str | None = None) -> str | None:
    """Fontfile do drawtext: o explícito se legível, senão o primeiro legível dos candidatos conhecidos.

    Candidatos: arial do Windows e DejaVu/Liberation do Linux (CI) — sem fonte
    legível, None (sem label, nunca falha a folha). Explícito fornecido mas
    ilegível também None (o chamador decidiu a fonte; não trocamos por conta).
    """
    if font is not None:
        return str(font).replace("\\", "/") if _legivel(font) else None
    return next((str(c).replace("\\", "/") for c in _FONT_CANDIDATES if _legivel(c)), None)


def _label_text(t: float, shot: int) -> str:
    """Texto do tile (`hh:mm:ss.mmm #shot`) já escapado para o parser do filtergraph."""
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t - h * 3600) // 60)
    s = t - h * 3600 - m * 60
    raw = f"{h:02d}:{m:02d}:{s:06.3f} #{int(shot)}"
    return raw.replace("\\", "\\\\").replace(":", "\\:")


def make_sheet(
    video: Path | str,
    out: Path | str,
    picks: Sequence[FramePick],
    *,
    cols: int = 4,
    tile_w: int = 320,
    labels: bool = True,
    font: str | None = None,
    runner: Callable[..., Any] = subprocess.run,
) -> bool:
    """Grade de tiles: 1 PNG por pick (`-ss t`, `scale={tile_w}:-2`), label timestamp+shot, `tile`.

    `font` explícito é usado nos labels (com `:` escapado no filtergraph); ilegível/ausente
    degrada para sem labels, nunca falha a folha. `font=None` -> resolução padrão do core.
    Grava `out` atomicamente (temporário ao lado + `os.replace`); qualquer falha -> False
    com limpeza dos temporários, sem tocar num `out` já existente.
    """
    out_p = Path(out)
    vid = Path(video)
    chosen = list(picks)
    if not chosen:
        return False
    try:
        cols_i = max(1, int(cols))
    except (TypeError, ValueError):
        cols_i = 1
    try:
        tile_w_i = max(2, int(tile_w))
    except (TypeError, ValueError):
        tile_w_i = 320
    tmp_out = out_p.with_name(f"{out_p.stem}.tmp{out_p.suffix}") if out_p.suffix else out_p.with_name(out_p.name + ".tmp")
    workdir: Path | None = None
    try:
        out_p.parent.mkdir(parents=True, exist_ok=True)
        workdir = Path(tempfile.mkdtemp(prefix=".sheets-", dir=str(out_p.parent)))
        fonte = _fontfile(font) if labels else None
        # ":" do drive escapado (":\:") como em download.asset: sem escape o parser
        # do filtergraph quebra a opção no meio do caminho.
        fonte_vf = fonte.replace(":", "\\:") if fonte else None
        for i, pick in enumerate(chosen):
            tile = workdir / f"tile_{i:03d}.png"
            vf = f"scale={tile_w_i}:-2"
            if fonte_vf:
                fontsize = max(12, tile_w_i // 16)
                vf += (
                    f",drawtext=fontfile='{fonte_vf}':text='{_label_text(pick.t, pick.shot)}'"
                    f":x=6:y=6:fontsize={fontsize}:fontcolor=yellow:box=1:boxcolor=black@0.6"
                )
            r = runner(
                ["ffmpeg", "-y", "-v", "error", "-ss", f"{float(pick.t):.3f}", "-i", str(vid),
                 "-vf", vf, "-frames:v", "1", str(tile)],
                capture_output=True, text=True, timeout=120,
            )
            if getattr(r, "returncode", 1) != 0 or not tile.is_file() or tile.stat().st_size <= 0:
                return False

        cols_eff = min(cols_i, len(chosen))
        rows_eff = -(-len(chosen) // cols_eff)
        vf_tile = f"tile={cols_eff}x{rows_eff}:nb_frames={len(chosen)}:padding=0:margin=0"
        r = runner(
            ["ffmpeg", "-y", "-v", "error", "-framerate", "1", "-i", str(workdir / "tile_%03d.png"),
             "-vf", vf_tile, "-frames:v", "1", "-f", "image2", str(tmp_out)],
            capture_output=True, text=True, timeout=300,
        )
        if getattr(r, "returncode", 1) != 0 or not tmp_out.is_file() or tmp_out.stat().st_size <= 0:
            return False
        os.replace(tmp_out, out_p)
        return True
    except Exception:
        return False
    finally:
        if workdir is not None:
            shutil.rmtree(workdir, ignore_errors=True)
        try:
            if tmp_out.exists():
                tmp_out.unlink()
        except OSError:
            pass


def write_sheet_manifest(path: Path | str, source_name: str, duration: float, picks: Sequence[FramePick]) -> None:
    """Manifesto `sheet/1` (`source`, `duration_s`, frames `t`/`shot`/`score`) via escrita atômica."""
    dur_s: float | None
    try:
        dur_s = round(float(duration), 3) + 0.0
        if not math.isfinite(dur_s):
            dur_s = None
    except (TypeError, ValueError):
        dur_s = None
    frames = [
        {
            "t": round(float(p.t), 3) + 0.0,
            "shot": int(p.shot),
            "score": round(float(p.score), 4) + 0.0 if p.score is not None and math.isfinite(float(p.score)) else None,
        }
        for p in picks
    ]
    write_json(Path(path), {"schema": SCHEMA, "source": str(source_name), "duration_s": dur_s, "frames": frames}, indent=1)
