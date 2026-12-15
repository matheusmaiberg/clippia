"""Probes de mídia únicos: ffprobe (vídeo/duração) e ebur128 (LUFS integrado).

- `probe_video(path, *, with_fps=False, with_start=False, timeout=None, tolerant=False)`
  -> {"w", "h", "dur"} (+fps/start opt-in). Estrito por default (levanta como
  `render.probe_video`); `tolerant=True` -> {} em qualquer falha (manifest).
- `probe_duration(path, *, timeout=None)` -> float.
- `measure_ebur128(mp4, *, timeout=120)` -> {"lufs_i", "tp"}: parser ÚNICO da
  cauda Summary (comportamento de `render.verify_loudness`: lê o INTEGRADO,
  nunca um LUFS momentâneo solto no stderr). Exceções do subprocesso propagam;
  quem chama decide a política (tolerância/alvo ficam nos chamadores).
"""
from __future__ import annotations

import json
import re
import subprocess


def _ffprobe_json(path, entries: str, *, timeout=None) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", entries, "-of", "json", str(path)],
        capture_output=True, text=True, check=True, timeout=timeout,
    ).stdout
    return json.loads(out)


def probe_video(path, *, with_fps: bool = False, with_start: bool = False, timeout=None, tolerant: bool = False) -> dict:
    """Largura, altura e duração do primeiro stream de vídeo (ffprobe)."""
    try:
        d = _ffprobe_json(path, "stream=width,height,r_frame_rate,start_time:format=duration", timeout=timeout)
        s = d["streams"][0]
        out = {"w": int(s["width"]), "h": int(s["height"]), "dur": float(d["format"]["duration"])}
        if with_fps:
            num, den = s["r_frame_rate"].split("/")
            out["fps"] = float(num) / float(den) if float(den) else 0.0
        if with_start:
            out["start"] = float(s.get("start_time") or 0.0)
        return out
    except Exception:
        if tolerant:
            return {}
        raise


def probe_duration(path, *, timeout=None) -> float:
    """Duração (s) de qualquer mídia, vídeo ou só áudio (ffprobe)."""
    return float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True, timeout=timeout,
    ).stdout.strip())


def parse_ebur128_summary(stderr: str) -> dict:
    """LUFS integrado + true peak da cauda Summary do ebur128 (parser único).

    Sem Summary ou sem `I:` nela: {"lufs_i": None, "tp": None} — LUFS
    momentâneo fora do Summary NUNCA é lido como integrado.
    """
    tail = stderr[stderr.rfind("Summary:"):] if "Summary:" in stderr else ""
    mi = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    mp = re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail)
    return {
        "lufs_i": float(mi.group(1)) if mi else None,
        "tp": float(mp.group(1)) if mp else None,
    }


def measure_ebur128(mp4, *, timeout=120) -> dict:
    """Mede o MP4 (ffmpeg ebur128=peak=true) -> {"lufs_i", "tp"} integrados."""
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, timeout=timeout,
    )
    return parse_ebur128_summary(r.stderr or "")
