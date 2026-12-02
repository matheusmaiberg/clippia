"""Recorte em meio-tom de um quadro do PRÓPRIO episódio (photo-collage). O vídeo de origem só é LIDO (ffmpeg extrai 1 quadro para um temporário).

Mesmo método do nível avançado (pontos de tinta sobre papel, contraste esticado), reescrito aqui porque a motion nunca importa a edit.
Determinístico: mesmo quadro + mesmo crop = mesmos bytes. Nada gerado por IA: é só o quadro filmado, reticulado.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

VERSION = "1"
SRC_ASPECT = 16 / 9                       # quadro do podcast (1920x1080)
DEFAULT_CROP = (0.30, 0.04, 0.72, 0.96)
PAPER, INK = (233, 224, 201), (22, 19, 15)


def auto_crop(face_box, aspect: float, src_aspect: float = SRC_ASPECT) -> tuple[float, float, float, float]:
    """face_box normalizado [x0,y0,x1,y1] (cameras.json) -> crop normalizado com o rosto + ombros, na proporção `aspect` (largura/altura em pixels) da moldura."""
    x0, y0, x1, y1 = face_box
    fh = y1 - y0
    ch = min(1.0, fh * 1.9)
    cw = min(1.0, ch * aspect / src_aspect)
    ch = cw * src_aspect / aspect
    cx = (x0 + x1) / 2
    top = max(0.0, min(1.0 - ch, y0 - 0.22 * fh))
    left = max(0.0, min(1.0 - cw, cx - cw / 2))
    return (round(left, 4), round(top, 4), round(left + cw, 4), round(top + ch, 4))


def crop_findings(crop, logo_boxes) -> list[str]:
    """Problemas do crop: fora de [0,1], invertido, pequeno demais, ou encostando numa caixa de logo (marca do canal/patrocinador no canto do quadro)."""
    if not (isinstance(crop, (list, tuple)) and len(crop) == 4 and all(isinstance(v, (int, float)) for v in crop)):
        return ["crop deve ser [x0, y0, x1, y1] normalizado (0-1)"]
    x0, y0, x1, y1 = crop
    errs = []
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        errs.append(f"crop {list(crop)} fora de 0-1 ou invertido")
    elif (x1 - x0) < 0.08 or (y1 - y0) < 0.12:
        errs.append(f"crop {list(crop)} pequeno demais (vira borrão em meio-tom)")
    for b in logo_boxes or []:
        if x0 < b[2] and x1 > b[0] and y0 < b[3] and y1 > b[1]:
            errs.append(f"crop {list(crop)} encosta na caixa de logo {list(b)}")
    return errs


def bake(video: Path, t_src: float, crop, out: Path, dots_across: int = 96, out_w: int = 960) -> Path:
    import numpy as np
    from PIL import Image, ImageDraw
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".frame.png")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t_src:.3f}", "-i", str(video), "-frames:v", "1", str(tmp)], check=True)
    im = Image.open(tmp).convert("L")
    W, H = im.size
    x0, y0, x1, y1 = crop
    im = im.crop((int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)))
    g = np.asarray(im, dtype=np.float32) / 255.0
    lo, hi = np.percentile(g, 3), np.percentile(g, 97)          # contraste esticado: rosto escuro sob luz de estúdio fica legível
    g = np.clip((g - lo) / max(hi - lo, 1e-3), 0, 1) ** 0.8
    h, w = g.shape
    step = max(3, int(round(w / dots_across)))
    scale = out_w / w
    canvas = Image.new("RGB", (out_w, int(round(h * scale))), PAPER)
    dr = ImageDraw.Draw(canvas)
    for yy in range(0, h - step + 1, step):
        for xx in range(0, w - step + 1, step):
            v = 1.0 - float(g[yy:yy + step, xx:xx + step].mean())
            rad = (step * scale / 2) * (v ** 0.85) * 1.18
            if rad > 0.7:
                cx, cy = (xx + step / 2) * scale, (yy + step / 2) * scale
                dr.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=INK)
    canvas.save(out)
    tmp.unlink(missing_ok=True)
    return out
