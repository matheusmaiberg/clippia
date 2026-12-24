"""Probes de mídia únicos: ffprobe (vídeo/duração) e ebur128 (LUFS integrado).

- `probe_video(path, *, with_fps=False, with_start=False, timeout=None, tolerant=False)`
  -> {"w", "h", "dur", "has_audio"} (+ "fps"/"codec"/"orientation" quando disponíveis;
  "start" opt-in via `with_start`). Estrito por default (levanta como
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
        ["ffprobe", "-v", "error", "-show_entries", entries, "-of", "json", str(path)],
        capture_output=True, text=True, check=True, timeout=timeout,
    ).stdout
    return json.loads(out)


def _fps_de(s: dict) -> float | None:
    """`avg_frame_rate`/`r_frame_rate` fracionário ("30000/1001") -> float exato (sem arredondar); "0/0" e inválido -> None.

    Quem arredonda é o chamador: o caminho RF3 (catálogo) arredonda a 3 casas; `with_fps=True`
    devolve o exato (grade do track)."""
    for k in ("avg_frame_rate", "r_frame_rate"):
        v = s.get(k)
        if not isinstance(v, str) or not v.strip():
            continue
        try:
            if "/" in v:
                num, den = v.split("/", 1)
                num, den = float(num), float(den)
                if den == 0 or num == 0:
                    continue
                return num / den
            f = float(v)
            if f > 0:
                return f
        except ValueError:
            continue
    return None


def probe_video(path, *, with_fps: bool = False, with_start: bool = False, timeout=None, tolerant: bool = False) -> dict:
    """Largura, altura e duração do primeiro stream de vídeo (ffprobe).

    Além disso, quando disponíveis: `fps`, `codec` (vídeo), `has_audio` (há stream de áudio;
    False quando o probe abriu e não há) e `orientation` (omitido se quadrado). Retrocompat:
    com `with_fps=True` a chave `fps` vem SEMPRE (exata sem arredondar; 0.0 se o rate é
    inválido) — chamadores como track/reference indexam `d["fps"]` direto; sem `with_fps`
    vale o contrato RF3 (arredondado a 3 casas, omitido se inválido)."""
    try:
        d = _ffprobe_json(path, "stream=codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,start_time:format=duration", timeout=timeout)
        streams = d.get("streams") or []
        s = next((x for x in streams if x.get("codec_type") == "video"), None)
        if s is None:
            s = streams[0]          # payload sem codec_type: o primeiro stream é o vídeo
        w, h = int(s["width"]), int(s["height"])
        out = {"w": w, "h": h, "dur": float(d["format"]["duration"])}
        fps = _fps_de(s)
        if with_fps:
            out["fps"] = fps if fps is not None else 0.0
        elif fps is not None:
            out["fps"] = round(fps, 3)
        if isinstance(s.get("codec_name"), str) and s["codec_name"]:
            out["codec"] = s["codec_name"]
        out["has_audio"] = any(x.get("codec_type") == "audio" for x in streams)
        if w > h:
            out["orientation"] = "horizontal"
        elif h > w:
            out["orientation"] = "vertical"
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
