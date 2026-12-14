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


def refs_faltantes(cam_dir: Path) -> list[str]:
    """Refs de `cameras.json` que não existem em `cam_dir` (só exists(), sem ffmpeg).

    Lista vazia quando não há cameras.json ou todos os refs existem. Nome ausente/ilegível
    conta como faltante (all-or-nothing: com qualquer ref faltando, `plan` degrada)."""
    cfg_path = cam_dir / "cameras.json"
    if not cfg_path.exists():
        return []
    try:
        cfg = read_json(cfg_path)
    except Exception:
        return ["cameras.json (ilegível)"]
    if not isinstance(cfg, dict):
        return ["cameras.json (ilegível)"]
    out: list[str] = []
    for cid, c in cfg.items():
        ref = (c or {}).get("ref") if isinstance(c, dict) else None
        if not ref or not (cam_dir / str(ref)).exists():
            out.append(str(ref) if ref else f"{cid}.ref")
    return out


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
            if len(r.stdout) != 32 * 18 * 3:
                raise RuntimeError(f"referência de câmera {c['ref']!r}: ffmpeg não extraiu o frame (buffer vazio ou incompleto)")
            arr = np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32).reshape(18, 32, 3)
        else:
            r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(cam_dir / c["ref"]), "-frames:v", "1",
                                "-vf", f"scale={TW}:{TH},format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
            if len(r.stdout) != TW * TH:
                raise RuntimeError(f"referência de câmera {c['ref']!r}: ffmpeg não extraiu o frame (buffer vazio ou incompleto)")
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


def frame_rgb(src: Path, t: float, w: int = 320, h: int = 180) -> np.ndarray:
    """Frame pequeno em RGB (w x h) para detectar pele/rosto. Imagem estática não leva -ss."""
    pre = [] if Path(src).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else ["-ss", f"{t:.3f}"]
    r = subprocess.run(["ffmpeg", "-v", "error", *pre, "-i", str(src), "-frames:v", "1",
                        "-vf", f"scale={w}:{h}:flags=area,format=rgb24", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=60)
    if len(r.stdout) != w * h * 3:
        raise RuntimeError(f"frame de {Path(src).name} em {t:.2f}s não extraído")
    return np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32).reshape(h, w, 3)


def skin_mask(rgb: np.ndarray) -> np.ndarray:
    """Pele em YCbCr (regra clássica). Determinístico e sem modelo; gameplay quente pode dar falso positivo."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
    return (y > 60) & (cb > 77) & (cb < 135) & (cr > 133) & (cr < 180) & (r > g) & (r > b)


def _largest_blob(mask: np.ndarray) -> tuple[list[tuple[int, int]], int]:
    """Maior componente conexo (8-vizinhos) de `mask`. BFS em numpy puro (sem scipy/OpenCV)."""
    h, w = mask.shape
    seen = np.zeros((h, w), dtype=bool)
    best: list[tuple[int, int]] = []
    for sy, sx in zip(*np.where(mask)):
        sy, sx = int(sy), int(sx)
        if seen[sy, sx]:
            continue
        stack = [(sy, sx)]
        seen[sy, sx] = True
        pts: list[tuple[int, int]] = []
        while stack:
            cy, cx = stack.pop()
            pts.append((cy, cx))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        if len(pts) > len(best):
            best = pts
    return best, len(best)


def face_box(src: Path, t: float, roi: tuple[float, float, float, float], source_w: float,
             source_h: float | None = None, min_frac: float = 0.004) -> tuple[float, float] | None:
    """Centro (cx, cy) em px da ORIGEM do maior bloco de pele dentro da ROI normalizada (x0, y0, x1, y1).
    Devolve None quando não há pele suficiente — não arrisca uma posição errada."""
    w, h = 320, 180
    rgb = frame_rgb(src, t, w, h)
    mask = skin_mask(rgb)
    x0, y0 = max(0, int(roi[0] * w)), max(0, int(roi[1] * h))
    x1, y1 = min(w, int(roi[2] * w)), min(h, int(roi[3] * h))
    pts, area = _largest_blob(mask[y0:y1, x0:x1])
    if not pts or area < min_frac * w * h:
        return None
    cx = float(np.mean([p[1] for p in pts]) + x0) * (float(source_w) / w)
    sy = (float(source_h) / h) if source_h else (float(source_w) / w)   # fonte 16:9: mesma escala nos dois eixos
    cy = float(np.mean([p[0] for p in pts]) + y0) * sy
    return cx, cy


def face_cx(src: Path, t: float, roi: tuple[float, float, float, float], source_w: float,
            min_frac: float = 0.004) -> float | None:
    """Centro x (px da ORIGEM) do maior bloco de pele na ROI; None se não houver pele suficiente."""
    fb = face_box(src, t, roi, source_w, float(source_w) * 9.0 / 16.0, min_frac)
    return fb[0] if fb else None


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
         words: list[dict] | None = None, *, roi: tuple[float, float, float, float] | None = None,
         source_w: float | None = None, face_offset_x: float = 0.0,
         track_y: bool = False, source_h: float | None = None, default_y: float | None = None,
         face_offset_y: float = 0.0, face_detect=None, tracking: bool = False) -> tuple[list[list[float]], list[str], list[tuple[float, float]]]:
    """-> ([[de, ate, cx] ou [de, ate, cx, cy], ...], avisos, trechos ajustados). Planos iguais e adjacentes são fundidos; sobras de tomada nas pontas são aparadas.

    `roi` (normalizada, x0 y0 x1 y1) liga a detecção de rosto por tomada: o cx vem do maior bloco de pele
    dentro da ROI + `face_offset_x`. Com `track_y`, o cy do rosto também entra (fallback `default_y`) e a
    janela vira `[de, ate, cx, cy]`; as que não acham rosto caem no cx/cy padrão com AVISO. Sem `roi`, vale
    o caminho antigo (refs de `cameras.json` + `scene_cuts`, só cx).

    `face_detect` (opcional) substitui a máscara de pele por um detector local injetado — assinatura
    `(src, t, roi, source_w, source_h) -> (cx, cy) | None`, igual a `face_box`. A factory `vision`
    fornece o MediaPipe; sem ele o comportamento permanece o de antes.

    `tracking` (receita com `tracking.enabled`): sem `cameras.json` e sem `roi` não há aviso "sem cameras.json"."""
    has_cfg = (cam_dir / "cameras.json").exists()
    if not has_cfg and roi is None:
        if tracking:                                                     # receita com tracking.enabled: o rosto é seguido no render; sem aviso falso
            return [], [], list(segments)
        return [], [f"sem {cam_dir / 'cameras.json'}: usando cx padrão {default_cx:g} em todo o clipe"], list(segments)
    if roi is not None and not source_w:
        roi = None
    refs = None
    if roi is None and has_cfg:
        # Degrade all-or-nothing AQUI (não em load_refs): cameras.json existe mas qualquer
        # ref falta/falha -> sem classificação por subconjunto, sem estourar; quem chamou
        # propaga `camera_refs_faltantes` para o spec/pré-voo/swarm como AVISO estrutural.
        falt = refs_faltantes(cam_dir)
        try:
            if not falt:
                refs = load_refs(cam_dir)
        except Exception as e:                                    # ilegível (ffmpeg buffer vazio etc.): degrada igual
            falt = falt or [str((read_json(cam_dir / "cameras.json") or {}).get(cid, {}).get("ref") or cid)
                            for cid in (read_json(cam_dir / "cameras.json") or {})]
            falt = falt or ["cameras.json (ilegível)"]
            refs = None
            warn = (f"[camera_refs_faltantes] referências de câmera ilegíveis (arquivos: {', '.join(falt)}): "
                    f"usando cx padrão {default_cx:g} em todo o clipe; render exige os refs ou --no-camera gravado no spec")
            return [], [warn], list(segments)
        if falt:
            warn = (f"[camera_refs_faltantes] referências de câmera ausentes (arquivos: {', '.join(falt)}): "
                    f"usando cx padrão {default_cx:g} em todo o clipe; render exige os refs ou --no-camera gravado no spec")
            return [], [warn], list(segments)
    cfg = read_json(cam_dir / "cameras.json") if has_cfg else {}
    out: list[list[float]] = []
    warns: list[str] = []
    new_segs: list[tuple[float, float]] = []
    for s0, s1 in segments:
        bounds = [s0] + [t for t in scene_cuts(src, s0, s1) if s0 + 0.4 < t < s1 - 0.4] + [s1]
        inside = [w for w in (words or []) if s0 - 0.05 <= w["s"] and w["e"] <= s1 + 0.1]
        if refs is not None:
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
            cy = None
            if roi is not None:
                mid = (a + b) / 2
                if track_y:
                    fb = (face_detect(src, mid, roi, float(source_w or 0), source_h) if face_detect else
                          face_box(src, mid, roi, float(source_w or 0), source_h))
                    if fb is not None:
                        cx = round(fb[0] + face_offset_x)
                        cy = round(fb[1] + face_offset_y)
                    else:
                        warns.append(f"plano {a:.1f}-{b:.1f}s sem rosto na ROI: posição padrão")
                        cx = default_cx
                        cy = round(float(default_y if default_y is not None else 0.0))
                else:
                    fx = ((face_detect(src, mid, roi, float(source_w or 0), source_h) or (None,))[0]
                          if face_detect else face_cx(src, mid, roi, float(source_w or 0)))
                    cx = round(fx + face_offset_x) if fx is not None else None
                    if cx is None:
                        warns.append(f"plano {a:.1f}-{b:.1f}s sem rosto na ROI: cx padrão")
                        cx = default_cx
            else:
                cid, cx = classify(thumb_for(src, (a + b) / 2, refs), refs)
                if cx is None:
                    warns.append(f"plano {a:.1f}-{b:.1f}s não reconhecido: cx padrão")
                    cx = default_cx
            if (out and out[-1][2] == cx and abs(out[-1][1] - a) < 1e-6
                    and (not track_y or len(out[-1]) < 4 or out[-1][3] == cy)):
                out[-1][1] = b
            else:
                out.append([a, b, cx] + ([cy] if track_y else []))
    return out, warns, new_segs
