"""Capítulos do episódio como ESTRUTURA barata (sem LLM): YouTube -> episode_map -> janelas de 120 s.

Fonte 1: `.clippia/yt_raw.json` (dump do yt-dlp; UTF-16 com BOM) — os capítulos que o canal publicou.
Fonte 2: `episode_map` do run mais recente (capítulos em IDs de unidade; convertidos para segundos aqui).
Fonte 3: janelas fixas de 120 s até a duração conhecida (último recurso; nunca inventa além do áudio).

Devolve `[{title, start, end}]` em ordem, sem sobreposição. Quem consome decide o que fazer com capítulo
curto/vazio; este módulo só entrega a estrutura.
"""
from __future__ import annotations

import json
from pathlib import Path

from .atomicio import read_json, read_phase
from .paths import Campaign

WINDOW_S = 120.0


def _read_json_any(path: Path):
    raw = Path(path).read_bytes()
    for enc in ("utf-16", "utf-8-sig", "utf-8"):
        try:
            return json.loads(raw.decode(enc))
        except (UnicodeError, ValueError):
            continue
    return None


def _norm(items: list[dict]) -> list[dict]:
    out = []
    for it in items:
        try:
            start, end = float(it["start"]), float(it["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if end > start:
            out.append({"title": str(it.get("title") or ""), "start": start, "end": end})
    out.sort(key=lambda x: x["start"])
    for k, it in enumerate(out):
        if k + 1 < len(out):
            it["end"] = min(it["end"], out[k + 1]["start"])
        if not it["title"]:
            it["title"] = f"{int(it['start'] // 60)}:{int(it['start'] % 60):02d}–{int(it['end'] // 60)}:{int(it['end'] % 60):02d}"
    return out


META_KEYS = ("id", "title", "channel", "channel_id", "uploader", "duration",
             "upload_date", "view_count", "webpage_url", "chapters", "heatmap")


def slim_meta(info: dict) -> dict:
    """Recorte do info.json do yt-dlp no formato de transcricao/yt_meta.json (o que os leitores consomem)."""
    out = {k: info.get(k) for k in META_KEYS if info.get(k) is not None}
    out["chapters"] = [{"title": ch.get("title"), "start_time": ch.get("start_time"),
                        "end_time": ch.get("end_time")}
                       for ch in info.get("chapters") or []
                       if isinstance(ch, dict) and ch.get("start_time") is not None and ch.get("end_time") is not None]
    out["heatmap"] = info.get("heatmap") or []
    return out


def write_meta(c: Campaign, info: dict) -> Path:
    """Grava transcricao/yt_meta.json (capítulos/duração do YouTube) para os leitores atuais."""
    from .atomicio import write_json
    p = Path(c.transcricao) / "yt_meta.json"
    write_json(p, slim_meta(info), indent=1)
    return p


def youtube(c: Campaign) -> list[dict]:
    """Capítulos publicados no YouTube: `.clippia/yt_raw.json` (UTF-16) ou `transcricao/yt_meta.json`."""
    p = Path(c.interno) / "yt_raw.json"
    if p.exists():
        doc = _read_json_any(p) or {}
        chs = doc.get("chapters") or []
        got = _norm([{"title": ch.get("title"), "start": ch.get("start_time"), "end": ch.get("end_time")}
                     for ch in chs if ch.get("start_time") is not None and ch.get("end_time") is not None])
        if got:
            return got
    p = Path(c.transcricao) / "yt_meta.json"
    if p.exists():
        doc = read_json(p)
        chs = doc.get("chapters") or []
        got = _norm([{"title": ch.get("title"), "start": ch.get("start_time"), "end": ch.get("end_time")}
                     for ch in chs if ch.get("start_time") is not None and ch.get("end_time") is not None])
        if got:
            return got
    return []


def from_episode_map(c: Campaign, episode: str = "") -> list[dict]:
    """Capítulos do episode_map do run mais recente que tiver um (IDs de unidade -> segundos)."""
    runs = sorted(Path(c.runs).glob("*_swarm")) if Path(c.runs).exists() else []
    for run in reversed(runs):
        ph = read_phase(run, "episode_map")
        if not ph:
            continue
        data = ph.get("data") or {}
        chs = data.get("chapters") or []
        if not chs:
            continue
        from .units_index import units_for
        try:
            _ures, idx = units_for(c, episode)
        except (SystemExit, FileNotFoundError, RuntimeError):
            continue
        items = []
        for ch in chs:
            a, b = ch.get("u_start"), ch.get("u_end")
            if a in idx.pos and b in idx.pos:
                items.append({"title": ch.get("title"), "start": idx.units[idx.pos[a]].start,
                              "end": idx.units[idx.pos[b]].end})
        if items:
            return _norm(items)
    return []


def duration(c: Campaign, episode: str = "") -> float:
    """Duração conhecida do episódio: unidades (se existirem) ou `yt_meta.json`."""
    try:
        from .units_index import units_for
        _ures, idx = units_for(c, episode)
        if len(idx):
            return float(idx.units[-1].end)
    except (SystemExit, FileNotFoundError, ValueError, RuntimeError):
        pass
    p = Path(c.transcricao) / "yt_meta.json"
    if p.exists():
        try:
            return float(read_json(p).get("duration") or 0.0)
        except ValueError:
            return 0.0
    return 0.0


def fixed_windows(total_s: float, size: float = WINDOW_S) -> list[dict]:
    """Último recurso: janelas fixas de `size` segundos."""
    out, t = [], 0.0
    while total_s > 0 and t < total_s - 1e-6:
        out.append({"title": f"{int(t // 60)}:{int(t % 60):02d}–{int(min(t + size, total_s) // 60)}:{int(min(t + size, total_s) % 60):02d}",
                    "start": t, "end": min(t + size, total_s)})
        t += size
    return out


def load(c: Campaign, episode: str = "") -> list[dict]:
    """YouTube -> episode_map -> janelas fixas de 120 s. Sem duração conhecida = []."""
    return youtube(c) or from_episode_map(c, episode) or fixed_windows(duration(c, episode))
