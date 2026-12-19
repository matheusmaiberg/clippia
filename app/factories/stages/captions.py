"""Legenda automática do YouTube -> transcricao/<ep>.yt.json PROVISÓRIO.

Mesmo schema de palavras do Whisper ({w,s,e} por palavra em segments[]), para
units/swarm poderem trabalhar antes da transcrição nossa. NUNCA grava <ep>.json:
a transcrição oficial continua sendo o Whisper (tempos melhores, hotwords);
precisão fina de corte é o align (wav2vec2) sobre este texto, se necessário.
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

from core.atomicio import write_json, write_text

LANGS_DEFAULT = ("en-orig", "en")
GAP_SEG_S = 0.8
MAX_SEG_S = 20.0


def _video_id(url: str) -> str:
    m = re.search(r"[?&]v=([\w-]{6,})", url) or re.search(r"youtu\.be/([\w-]{6,})", url)
    return m.group(1) if m else "video"


def palavras_de_eventos(events: list[dict]) -> list[dict]:
    """Achata os eventos json3 (sequenciais, sem repetição rolling) em palavras {w,s,e}.

    Segs vazios/nova-linha e o marcador ">>" de troca de locutor são descartados;
    o fim de cada palavra é o início da próxima (a última: fim do último evento).
    """
    flat: list[dict] = []
    fim_ultimo = 0.0
    for ev in events or []:
        t0 = int(ev.get("tStartMs") or 0)
        try:
            ev_end = (t0 + int(ev.get("dDurationMs") or 0)) / 1000.0
        except (TypeError, ValueError):
            ev_end = 0.0
        fim_ultimo = max(fim_ultimo, ev_end)
        for seg in ev.get("segs") or []:
            w = str(seg.get("utf8") or "").strip()
            if w.startswith(">>"):  # marcador de troca de locutor (sozinho ou prefixado)
                w = w[2:].strip()
            if not w:
                continue
            try:
                off = int(seg.get("tOffsetMs") or 0)
            except (TypeError, ValueError):
                off = 0
            flat.append({"w": w, "s": round((t0 + off) / 1000.0, 3), "e": 0.0, "_ev_end": ev_end})
    for a, b in zip(flat, flat[1:]):
        # fim = inicio da proxima palavra, mas nunca alem do fim do proprio evento
        # (senao uma pausa longa viraria uma palavra gigante e apagaria o gap)
        a["e"] = min(b["s"], a.pop("_ev_end") or b["s"])
    if flat:
        flat[-1].pop("_ev_end", None)
    if flat:
        flat[-1]["e"] = round(max(fim_ultimo, flat[-1]["s"] + 0.05), 3)
    for w in flat:
        if w["e"] <= w["s"]:
            w["e"] = round(w["s"] + 0.05, 3)
    return flat


def _seg(words: list[dict]) -> dict:
    return {"start": words[0]["s"], "end": words[-1]["e"],
            "text": " ".join(w["w"] for w in words), "words": words}


def montar_segmentos(words: list[dict], gap_s: float = GAP_SEG_S, max_dur_s: float = MAX_SEG_S) -> list[dict]:
    """Agrupa palavras em falas: quebra por gap >= gap_s ou teto de duração (texto do YT não tem pausas marcadas)."""
    segs: list[dict] = []
    cur: list[dict] = []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] >= gap_s or w["e"] - cur[0]["s"] > max_dur_s):
            segs.append(_seg(cur))
            cur = []
        cur.append(w)
    if cur:
        segs.append(_seg(cur))
    return segs


def converter(doc: dict, video_id: str = "", lang: str = "", fetched_at: str = "") -> dict:
    words = palavras_de_eventos(doc.get("events") or [])
    return {
        "source": "youtube-auto", "video_id": video_id, "lang": lang,
        "language": (lang or "").split("-")[0] or None, "fetched_at": fetched_at or None,
        "duration": words[-1]["e"] if words else None,
        "segments": montar_segmentos(words),
    }


def _baixar(url: str, lang: str, dest_dir: Path, runner) -> Path | None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["yt-dlp", "--write-auto-subs", "--skip-download", "--sub-langs", lang,
           "--sub-format", "json3", "--no-warnings", "--no-progress",
           "-o", str(dest_dir / "captions.%(ext)s"), url]
    r = runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if getattr(r, "returncode", 1) != 0:
        return None
    achados = sorted(dest_dir.glob("captions*.json3"))
    return achados[0] if achados else None


def run(c, ep: str, url: str, force: bool = False, langs: tuple[str, ...] = LANGS_DEFAULT, runner=None) -> dict:
    """Baixa a legenda do episódio e grava <ep>.yt.json + <ep>.yt.txt (provisórios)."""
    runner = runner or subprocess.run
    out = Path(c.transcricao) / f"{ep}.yt.json"
    txt = Path(c.transcricao) / f"{ep}.yt.txt"
    if out.exists() and not force:
        doc0 = json.loads(out.read_text(encoding="utf-8-sig"))
        segs0 = doc0.get("segments") or []
        return {"arquivo": out, "txt": txt, "cache": True,
                "palavras": sum(len(s.get("words") or []) for s in segs0),
                "segmentos": len(segs0), "lang": doc0.get("lang") or "", "video_id": doc0.get("video_id") or ""}
    vid = _video_id(url)
    cache = Path(c.cache_dir) / "captions" / vid
    bruto, lang_usada = None, ""
    for lang in langs:
        bruto = _baixar(url, lang, cache, runner)
        if bruto is not None:
            lang_usada = lang
            break
    if bruto is None:
        raise SystemExit(f"sem legendas automáticas do YouTube para {vid} (tentado: {', '.join(langs)}); "
                         "aguarde alguns minutos e repita, ou use `clippia transcribe` (nossa, via Whisper)")
    doc = json.loads(Path(bruto).read_text(encoding="utf-8-sig"))
    conv = converter(doc, video_id=vid, lang=lang_usada,
                     fetched_at=datetime.now().astimezone().isoformat(timespec="seconds"))
    if not conv["segments"]:
        raise SystemExit(f"legenda do YouTube para {vid} veio vazia; use `clippia transcribe` (nossa, via Whisper)")
    write_json(out, conv)
    write_text(txt, "".join(s["text"] + "\n" for s in conv["segments"]))
    return {"arquivo": out, "txt": txt, "cache": False,
            "palavras": sum(len(s["words"]) for s in conv["segments"]),
            "segmentos": len(conv["segments"]), "lang": lang_usada, "video_id": vid}
