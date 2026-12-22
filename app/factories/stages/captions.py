"""Transcrição de PLATAFORMA -> transcricao/<ep>.yt.json (YouTube) / <ep>.tw.json (Twitch) PROVISÓRIO.

Mesmo schema de palavras do Whisper ({w,s,e} por palavra em segments[]), para
units/swarm trabalharem na velocidade da plataforma. NUNCA grava <ep>.json:
o Whisper é só o RESERVA, quando a plataforma não entrega legenda (ex.: VOD da
Twitch sem captions — sondado em 2026-12-19: vários VODs sem legenda alguma);
precisão fina de corte é o align (wav2vec2) sobre este texto, se necessário.
Ordem de uso nos consumidores: plataforma (.yt/.drive/.tw) -> oficial (.json).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from core.atomicio import write_json, write_text

LANGS_DEFAULT = ("en-orig", "en")
_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def _env_sem_proxy() -> dict[str, str]:
    """Env do subprocesso yt-dlp sem proxy: via proxy do ambiente o player API
    do YouTube responde 403 e o yt-dlp não acha formato nem legendas."""
    return {k: v for k, v in os.environ.items() if k not in _PROXY_VARS}


def _js_runtime_args() -> list[str]:
    # yt-dlp atual só habilita deno por padrão; sem JS runtime os formatos somem.
    return ["--js-runtimes", "node"] if shutil.which("node") else []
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


_RE_CUE = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{3})\s+-->\s+(\d+):(\d{2}):(\d{2})[,.](\d{3})")
_TAG_RE = re.compile(r"<[^>]+>")


def _ts(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def palavras_de_srt(texto: str) -> list[dict]:
    """Legenda SRT/VTT (Twitch) -> palavras {w,s,e}: tempos por bloco, palavras distribuídas na duração do bloco."""
    words: list[dict] = []
    for m in _RE_CUE.finditer(texto or ""):
        ini, fim = _ts(*m.group(1, 2, 3, 4)), _ts(*m.group(5, 6, 7, 8))
        linhas = []
        for ln in texto[m.end():].splitlines()[1:]:
            if not ln.strip():
                break
            linhas.append(_TAG_RE.sub(" ", ln))
        toks = " ".join(linhas).split()
        if not toks or fim <= ini:
            continue
        step = (fim - ini) / len(toks)
        for k, tok in enumerate(toks):
            words.append({"w": tok, "s": round(ini + k * step, 3), "e": round(ini + (k + 1) * step, 3)})
    return words


def converter_srt(texto: str, video_id: str = "", lang: str = "", fetched_at: str = "", source: str = "twitch-srt") -> dict:
    words = palavras_de_srt(texto)
    return {
        "source": source, "video_id": video_id, "lang": lang,
        "language": (lang or "").split("-")[0] or None, "fetched_at": fetched_at or None,
        "duration": words[-1]["e"] if words else None,
        "segments": montar_segmentos(words),
    }


def _baixar_twitch(url: str, lang: str, dest_dir: Path, runner) -> Path | None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["yt-dlp", "--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", lang,
           "--sub-format", "srt", "--no-warnings", "--no-progress",
           "-o", str(dest_dir / "captions.%(ext)s")] + _js_runtime_args() + [url]
    r = runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
               env=_env_sem_proxy())
    if getattr(r, "returncode", 1) != 0:
        return None
    achados = sorted(dest_dir.glob("captions*.srt"))
    return achados[0] if achados else None


def _baixar(url: str, lang: str, dest_dir: Path, runner) -> Path | None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["yt-dlp", "--write-auto-subs", "--skip-download", "--sub-langs", lang,
           "--sub-format", "json3", "--no-warnings", "--no-progress",
           "-o", str(dest_dir / "captions.%(ext)s")] + _js_runtime_args() + [url]
    r = runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
               env=_env_sem_proxy())
    if getattr(r, "returncode", 1) != 0:
        return None
    achados = sorted(dest_dir.glob("captions*.json3"))
    return achados[0] if achados else None


def _plataforma(url: str) -> str:
    return "twitch" if "twitch.tv" in (url or "") else "youtube"


def run(c, ep: str, url: str, force: bool = False, langs: tuple[str, ...] = LANGS_DEFAULT, runner=None) -> dict:
    """Baixa a legenda de PLATAFORMA do episódio e grava <ep>.<suf>.json + .txt (provisórios).

    YouTube: <ep>.yt.json (json3). Twitch: <ep>.tw.json (SRT do yt-dlp; VOD sem captions
    falha claro apontando o Whisper como reserva)."""
    runner = runner or subprocess.run
    plat = _plataforma(url)
    suf = "tw" if plat == "twitch" else "yt"
    out = Path(c.transcricao) / f"{ep}.{suf}.json"
    txt = Path(c.transcricao) / f"{ep}.{suf}.txt"
    if out.exists() and not force:
        doc0 = json.loads(out.read_text(encoding="utf-8-sig"))
        segs0 = doc0.get("segments") or []
        return {"arquivo": out, "txt": txt, "cache": True,
                "palavras": sum(len(s.get("words") or []) for s in segs0),
                "segmentos": len(segs0), "lang": doc0.get("lang") or "", "video_id": doc0.get("video_id") or "",
                "plataforma": plat}
    if plat == "twitch":
        m = re.search(r"/videos/(\d+)", url or "")
        vid = m.group(1) if m else _video_id(url)
        cache = Path(c.cache_dir) / "captions" / vid
        bruto = _baixar_twitch(url, "en.*", cache, runner)
        if bruto is None:
            raise SystemExit(f"sem legendas na Twitch para o VOD {vid} (VOD sem captions); "
                             "use `clippia transcribe` (Whisper) como reserva")
        conv = converter_srt(Path(bruto).read_text(encoding="utf-8-sig"), video_id=vid, lang="en",
                             fetched_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        lang_usada = "en"
        if not conv["segments"]:
            raise SystemExit(f"legenda da Twitch para {vid} veio vazia; use `clippia transcribe` (Whisper) como reserva")
    else:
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
                             "aguarde alguns minutos e repita, ou use `clippia transcribe` (Whisper) como reserva")
        doc = json.loads(Path(bruto).read_text(encoding="utf-8-sig"))
        conv = converter(doc, video_id=vid, lang=lang_usada,
                         fetched_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        if not conv["segments"]:
            raise SystemExit(f"legenda do YouTube para {vid} veio vazia; use `clippia transcribe` (Whisper) como reserva")
    write_json(out, conv)
    write_text(txt, "".join(s["text"] + "\n" for s in conv["segments"]))
    return {"arquivo": out, "txt": txt, "cache": False,
            "palavras": sum(len(s["words"]) for s in conv["segments"]),
            "segmentos": len(conv["segments"]), "lang": lang_usada, "video_id": vid, "plataforma": plat}
