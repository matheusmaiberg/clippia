"""Enquadramento determinístico: detecta trocas de plano (ffmpeg scene) e identifica qual câmera é cada plano
comparando um frame miniatura com frames de referência da campanha (cameras/cameras.json). Sem LLM, sem OpenCV.

cameras.json: {"briggs": {"cx": 960, "ref": "briggs.jpg"}, "zach": {"cx": 750, "ref": "zach.jpg"}}  (refs na mesma pasta)
Plano que não se parece com nenhuma referência (distância alta ou empate) cai no cx padrão e é marcado como incerto.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np

from core.atomicio import read_json

TW, TH = 64, 36


def thumb(src: Path, t: float) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1",
                        "-vf", f"scale={TW}:{TH},format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
    if len(r.stdout) != TW * TH:
        raise RuntimeError(f"frame de {src.name} em {t:.2f}s não extraído")
    return np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32).reshape(TH, TW)


class Refs(dict):
    """{camera_id: (cx, frame)} + como comparar. `color`: miniatura 32x18 em cor (tolera pequenos deslocamentos/zoom digital; campanha com `"match": "color"` no cameras.json);
    `speakers`: {camera_id: falante}: duas câmeras do MESMO falante não contam como empate."""
    color = False
    max_dist = 40.0
    min_ratio = 0.85
    speakers: dict = {}


def thumb_color(src: Path, t: float) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1",
                        "-vf", "scale=32:18:flags=area,format=rgb24", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
    if len(r.stdout) != 32 * 18 * 3:
        raise RuntimeError(f"frame de {src.name} em {t:.2f}s não extraído")
    return np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32).reshape(18, 32, 3)


def thumb_for(src: Path, t: float, refs: "Refs") -> np.ndarray:
    return thumb_color(src, t) if refs.color else thumb(src, t)


def load_refs(cam_dir: Path) -> "Refs":
    cfg = read_json(cam_dir / "cameras.json")
    refs = Refs()
    refs.color = all(c.get("match") == "color" for c in cfg.values()) and bool(cfg)
    refs.speakers = {cid: c.get("speaker", cid) for cid, c in cfg.items()}
    if refs.color:
        refs.max_dist, refs.min_ratio = 45.0, 0.92
    for cid, c in cfg.items():
        if refs.color:
            r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(cam_dir / c["ref"]), "-frames:v", "1",
                                "-vf", "scale=32:18:flags=area,format=rgb24", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
            arr = np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32).reshape(18, 32, 3)
        else:
            r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(cam_dir / c["ref"]), "-frames:v", "1",
                                "-vf", f"scale={TW}:{TH},format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
            arr = np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32).reshape(TH, TW)
        refs[cid] = (float(c["cx"]), arr)
    return refs


def classify(img: np.ndarray, refs: dict[str, tuple[float, np.ndarray]], max_dist: float | None = None, min_ratio: float | None = None):
    """(camera_id | None, cx | None). None se distante demais ou ambíguo (2º melhor < 15% pior que o melhor; empate entre câmeras do mesmo falante não vale)."""
    max_dist = max_dist if max_dist is not None else getattr(refs, "max_dist", 40.0)
    min_ratio = min_ratio if min_ratio is not None else getattr(refs, "min_ratio", 0.85)
    d = sorted((float(np.sqrt(np.mean((img - ref) ** 2))), cid) for cid, (_, ref) in refs.items())
    best, second = d[0], (d[1] if len(d) > 1 else (1e9, ""))
    spk = getattr(refs, "speakers", {}) or {}
    same = bool(spk) and spk.get(best[1], best[1]) == spk.get(second[1], second[1]) and best[1] != second[1] and spk.get(best[1]) is not None
    if best[0] > max_dist or (not same and best[0] / max(second[0], 1e-6) > min_ratio):
        return None, None
    return best[1], refs[best[1]][0]


def scene_cuts(src: Path, t0: float, t1: float, thr: float = 0.25) -> list[float]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(src),
                        "-vf", f"scale=320:-1,select='gt(scene,{thr})',showinfo", "-an", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=300)
    return [t0 + float(m) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)]


def snap_edges(bounds: list[float], words: list[dict], min_shot: float = 1.2) -> list[float]:
    """bounds = [início, corte1, ..., fim]. Se a 1ª (ou a última) tomada dura < min_shot e nenhuma palavra começa (termina) dentro
    dela, é a sobra de OUTRA cena (ex.: fim de um anúncio patrocinado antes da pergunta): o trecho passa a começar (terminar) no corte."""
    b = list(bounds)
    if len(b) > 2 and b[1] - b[0] < min_shot and not any(b[0] <= w["s"] < b[1] - 0.05 for w in words):
        b = b[1:]
    if len(b) > 2 and b[-1] - b[-2] < min_shot and not any(b[-2] + 0.05 < w["e"] <= b[-1] for w in words):
        b = b[:-1]
    return b


def trim_ad_edges(bounds: list[float], kinds: list[str | None], words: list[dict], pad: float = 0.08) -> tuple[float, float, list[str]]:
    """bounds=[início, cortes..., fim], kinds[i] = tipo da tomada i ('ad' = cartela/leitura de patrocinador). Tomada de anúncio no começo ou no
    fim é cortada (alinhando à 1ª/última palavra inteira que sobra); no meio do trecho é ERRO. Devolve (início, fim, avisos)."""
    warns: list[str] = []
    i0, i1 = 0, len(kinds) - 1
    if "ad" in kinds[1:-1]:
        raise SystemExit("tomada de anúncio no MEIO do trecho: escolha outro trecho (patrocinador no quadro)")
    start, end = bounds[0], bounds[-1]
    if kinds[0] == "ad" and len(kinds) > 1:
        cut = bounds[1]
        lost = [w["w"].strip() for w in words if w["s"] < cut - 0.02 and w["e"] > start]
        nxt = next((w for w in words if w["s"] >= cut - 0.05), None)
        start = max(cut, (nxt["s"] - pad) if nxt else cut)
        warns.append(f"anúncio no começo ({bounds[0]:.2f}-{cut:.2f}s) cortado; perdeu: «{' '.join(lost)}»")
    if kinds[-1] == "ad" and len(kinds) > 1:
        cut = bounds[-2]
        prv = [w for w in words if w["e"] <= cut + 0.05]
        end = min(cut, (prv[-1]["e"] + pad) if prv else cut)
        warns.append(f"anúncio no fim ({cut:.2f}-{bounds[-1]:.2f}s) cortado")
    return start, end, warns


def plan(src: Path, segments: list[tuple[float, float]], cam_dir: Path, default_cx: float,
         words: list[dict] | None = None) -> tuple[list[list[float]], list[str], list[tuple[float, float]]]:
    """-> ([[de, ate, cx], ...], avisos, trechos ajustados). Planos iguais e adjacentes são fundidos; sobras de tomada nas pontas são aparadas."""
    if not (cam_dir / "cameras.json").exists():
        return [], [f"sem {cam_dir / 'cameras.json'}: usando cx padrão {default_cx:g} em todo o clipe"], list(segments)
    refs = load_refs(cam_dir)
    cfg = read_json(cam_dir / "cameras.json")
    out: list[list[float]] = []
    warns: list[str] = []
    new_segs: list[tuple[float, float]] = []
    for s0, s1 in segments:
        bounds = [s0] + [t for t in scene_cuts(src, s0, s1) if s0 + 0.4 < t < s1 - 0.4] + [s1]
        inside = [w for w in (words or []) if s0 - 0.05 <= w["s"] and w["e"] <= s1 + 0.1]
        kinds = [cfg.get(classify(thumb_for(src, (a + b) / 2, refs), refs)[0] or "", {}).get("kind") for a, b in zip(bounds, bounds[1:])]
        if "ad" in kinds:
            a0, a1, aw = trim_ad_edges(bounds, kinds, inside)
            warns += aw
            keep = [t for t in bounds[1:-1] if a0 < t < a1]
            bounds = [a0] + keep + [a1]
        snapped = snap_edges(bounds, inside)
        if snapped != bounds:
            warns.append(f"trecho {s0:.2f}-{s1:.2f}s: sobra de outra tomada nas pontas aparada -> {snapped[0]:.2f}-{snapped[-1]:.2f}s")
        bounds = snapped
        new_segs.append((round(bounds[0], 3), round(bounds[-1], 3)))
        for a, b in zip(bounds, bounds[1:]):
            cid, cx = classify(thumb_for(src, (a + b) / 2, refs), refs)
            if cx is None:
                warns.append(f"plano {a:.1f}-{b:.1f}s não reconhecido: cx padrão")
                cx = default_cx
            if out and out[-1][2] == cx and abs(out[-1][1] - a) < 1e-6:
                out[-1][1] = b
            else:
                out.append([a, b, cx])
    return out, warns, new_segs
