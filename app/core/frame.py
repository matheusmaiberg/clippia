"""Frames via ffmpeg: `frame_rgb` (frame pequeno em RGB) e `scene_cuts` (detecção de trocas de plano).

Moram no core (sem importar factories) para factories como `vision` usarem sem depender de `factories.edit.camera`.
Corpos idênticos aos que estavam em `factories/edit/camera.py`, que hoje re-exporta estes nomes.
"""
import re
import subprocess
from pathlib import Path

import numpy as np


def frame_rgb(src: Path, t: float, w: int = 320, h: int = 180) -> np.ndarray:
    """Frame pequeno em RGB (w x h) para detectar pele/rosto. Imagem estática não leva -ss."""
    pre = [] if Path(src).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else ["-ss", f"{t:.3f}"]
    r = subprocess.run(["ffmpeg", "-v", "error", *pre, "-i", str(src), "-frames:v", "1",
                        "-vf", f"scale={w}:{h}:flags=area,format=rgb24", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=60)
    if len(r.stdout) != w * h * 3:
        raise RuntimeError(f"frame de {Path(src).name} em {t:.2f}s não extraído")
    return np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32).reshape(h, w, 3)


def scene_cuts(src: Path, t0: float, t1: float, thr: float = 0.25) -> list[float]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(src),
                        "-vf", f"scale=320:-1,select='gt(scene,{thr})',showinfo", "-an", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=300)
    return [t0 + float(m) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)]
