"""T1.2: re-transcrição só das lacunas de fala perdida, sem tocar no resto do episódio.

Fluxo:
  1. `transcript_health` acha as lacunas `fala_perdida` (o Whisper pulou fala real).
  2. Cada lacuna vira uma janela ± `PAD_S`, alargada até cobrir qualquer segmento que a sobreponha
     (nunca corta um segmento ao meio); janelas vizinhas são fundidas.
  3. A janela é re-transcrita com `vad_filter=False`, `condition_on_previous_text=False`,
     `beam_size=5` e o MESMO `initial_prompt` (`--hotwords`); os segmentos antigos que tocam a janela
     saem e os novos entram no lugar, em ordem cronológica (ids renumerados como no `merge_blocks`).
  4. Sem `--apply` grava só `<ep>.repair.preview.json` e mostra o diff; com `--apply` guarda
     `<ep>.v1.json` e reescreve `<ep>.json/.srt/.txt` de forma atômica. O `units` é regenerado sozinho
     porque o estágio é preso ao sha1 da transcrição.
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

from core.atomicio import read_json

SCHEMA = "transcript_repair/1"
VERSION = "1"
PAD_S = 5.0
BEAM_SIZE = 5


def _overlap(sg: dict, a: float, b: float) -> bool:
    return float(sg.get("end", 0)) > a and float(sg.get("start", 0)) < b


def _merge_windows(wins: list[list[float]]) -> list[list[float]]:
    wins.sort()
    out: list[list[float]] = []
    for a, b in wins:
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def plan(doc: dict, health: dict, total: float | None = None, pad: float = PAD_S) -> list[dict]:
    """Lacunas de fala perdida -> janelas de reparo (com padding, sem cortar segmento, sem sobreposição)."""
    total = float(total or doc.get("duration") or 0.0)
    wins = [[max(0.0, float(g["start"]) - pad), min(total, float(g["end"]) + pad) if total else float(g["end"]) + pad]
            for g in health.get("gaps") or [] if g.get("tipo") == "fala_perdida"]
    wins = _merge_windows(wins)
    segs = doc.get("segments") or []
    changed = True
    while changed and wins:
        changed = False
        for w in wins:
            for sg in segs:
                if _overlap(sg, w[0], w[1]):
                    a, b = max(0.0, float(sg["start"])), float(sg["end"])
                    if total:
                        b = min(total, b)
                    if a < w[0] - 1e-6 or b > w[1] + 1e-6:
                        w[0], w[1] = min(w[0], a), max(w[1], b)
                        changed = True
        wins = _merge_windows(wins)
    return [{"start": round(a, 3), "end": round(b, 3), "dur": round(b - a, 3)} for a, b in wins]


def merge(doc: dict, windows: list[dict], new_segments: list[dict]) -> dict:
    """Tira os segmentos que tocam as janelas e insere os novos, em ordem (ids renumerados)."""
    kept = [dict(sg) for sg in (doc.get("segments") or [])
            if not any(_overlap(sg, w["start"], w["end"]) for w in windows)]
    novos = []
    for sg in new_segments:
        start, end = float(sg.get("start", 0)), float(sg.get("end", 0))
        if end <= start:
            continue
        words = [dict(w) for w in (sg.get("words") or [])
                 if float(w.get("e", 0)) > start and float(w.get("s", 0)) < end]
        text = str(sg.get("text") or "").strip()
        if not words and not text:
            continue
        novos.append({"start": start, "end": end, "text": text, "words": words})
    segs = sorted(kept + novos, key=lambda s: (float(s["start"]), float(s["end"])))
    for i, sg in enumerate(segs):
        sg["id"] = i
    return {**doc, "segments": segs}


def _text(segs: list[dict]) -> str:
    return " ".join(str(sg.get("text") or "").strip() for sg in segs if str(sg.get("text") or "").strip())


def _words(segs: list[dict]) -> int:
    return sum(len(sg.get("words") or []) for sg in segs)


def _units(doc: dict) -> list[dict]:
    """Unidades do documento atual (mesmas regras do estágio `units`), para contar repetições."""
    from factories.stages.units import DEFAULTS, build_units
    try:
        return build_units(doc, **DEFAULTS)
    except (KeyError, IndexError, TypeError):
        return []


def _chapters(c, name: str) -> list[dict] | None:
    """Capítulos do episódio; `--name` fora das fontes não derruba o reparo."""
    try:
        from core import chapters
        return chapters.load(c, name)
    except (SystemExit, ValueError, OSError):
        return None


def transcribe_windows(wav: Path, windows: list[dict], *, model: str = "medium.en", threads: int = 4,
                       language: str = "en", hotwords: str = "") -> list[dict]:
    """Re-transcreve cada janela (sem VAD, sem contexto anterior). Devolve segmentos com tempo absoluto."""
    from . import transcribe as T
    from faster_whisper import WhisperModel

    audio = T.load_wav(wav)
    wm = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
    kw = dict(language=language, beam_size=BEAM_SIZE, word_timestamps=True, vad_filter=False,
              condition_on_previous_text=False, initial_prompt=hotwords or None)
    out: list[dict] = []
    for w in windows:
        a, b = float(w["start"]), float(w["end"])
        segs, _info = wm.transcribe(audio[int(a * T.SR):int(b * T.SR)], **kw)
        for sg in segs:
            d = T.seg_to_dict(sg, a)
            d["start"], d["end"] = max(d["start"], a), min(d["end"], b)
            d["words"] = [x for x in d["words"] if x["e"] > a and x["s"] < b]
            if d["words"] or d["text"]:
                out.append(d)
    return out


def run(c, wav: Path, out: Path, name: str, *, model: str = "medium.en", threads: int = 4, hotwords: str = "",
        language: str = "en", apply: bool = False, transcribe_fn=None, pad: float = PAD_S) -> dict:
    """Prepara (e só com `apply=True` grava) o reparo das lacunas de fala perdida. 0 requisição de LLM."""
    from core import transcript_health as th
    from . import transcribe as T

    src = Path(out) / f"{name}.json"
    if not src.exists():
        raise SystemExit(f"transcrição não encontrada: {src} (rode `clippia transcribe` antes)")
    doc = read_json(src)
    wav = Path(wav)
    caps = _chapters(c, name)
    health = th.compute(doc, wav if wav.exists() else None, caps, _units(doc))
    windows = plan(doc, health, doc.get("duration") or 0.0, pad=pad)
    if not windows:
        return {"windows": 0, "preview": "", "apply": bool(apply), "mensagem": "nenhuma lacuna de fala perdida"}

    fn = transcribe_fn or transcribe_windows
    t0 = time.time()
    novos = fn(wav, windows, model=model, threads=threads, language=language, hotwords=hotwords)
    merged = merge(doc, windows, novos)
    after = th.compute(merged, wav if wav.exists() else None, caps, _units(merged))

    # Recuperação por lacuna ORIGINAL (sem o padding): palavras novas dentro dela / duração.
    gaps = []
    for g in health.get("gaps") or []:
        if g.get("tipo") != "fala_perdida":
            continue
        a, b = float(g["start"]), float(g["end"])
        segs_g = [s for s in novos if _overlap(s, a, b)]
        n = _words(segs_g)
        gaps.append({"start": g["start"], "end": g["end"], "dur": g["dur"], "words": n,
                     "words_s": round(n / (b - a), 2) if b > a else 0.0,
                     "text": _text(segs_g)[:400]})
    recuperado_s = sum(g["dur"] for g in gaps if g["words_s"] >= 2.3)
    fp_s = sum(g["dur"] for g in gaps)

    per_window = []
    for w in windows:
        antigos = [s for s in doc.get("segments") or [] if _overlap(s, w["start"], w["end"])]
        recentes = [s for s in novos if _overlap(s, w["start"], w["end"])]
        per_window.append({"start": w["start"], "end": w["end"], "dur": w["dur"],
                           "old_text": _text(antigos)[:600], "new_text": _text(recentes)[:600],
                           "old_words": _words(antigos), "new_words": _words(recentes)})

    preview = {"schema": SCHEMA, "version": VERSION, "source": str(src), "wav": str(wav),
               "params": {"model": model, "threads": threads, "language": language,
                          "beam_size": BEAM_SIZE, "vad_filter": False, "condition_on_previous_text": False,
                          "initial_prompt": hotwords or None, "pad_s": pad},
               "windows": per_window, "gaps": gaps,
               "before": {"status": health.get("status"), "fala_perdida_s": health.get("fala_perdida_s"),
                          "repeticoes": len(health.get("repeticoes") or [])},
               "after": {"status": after.get("status"), "fala_perdida_s": after.get("fala_perdida_s"),
                         "repeticoes": len(after.get("repeticoes") or [])},
               "recuperado_s": round(recuperado_s, 1), "fala_perdida_s": round(fp_s, 1),
               "recuperado_ratio": round(recuperado_s / fp_s, 3) if fp_s else 0.0,
               "elapsed_s": round(time.time() - t0, 1),
               "novos_segmentos": novos}
    preview_path = Path(out) / f"{name}.repair.preview.json"
    T.write_atomic(preview_path, json.dumps(preview, ensure_ascii=False, indent=1))

    backup = ""
    if apply:
        b = Path(out) / f"{name}.v1.json"
        if b.exists():
            b = Path(out) / f"{name}.v1-{datetime.now():%Y%m%d-%H%M%S}.json"
        T.write_atomic(b, json.dumps(doc, ensure_ascii=False))
        T.write_outputs(Path(out), name, merged["segments"], float(merged.get("duration") or 0.0))
        backup = str(b)

    return {"windows": len(windows), "preview": str(preview_path), "apply": bool(apply), "backup": backup,
            "antes": preview["before"], "depois": preview["after"],
            "recuperado_s": preview["recuperado_s"], "fala_perdida_s": preview["fala_perdida_s"],
            "recuperado_ratio": preview["recuperado_ratio"], "elapsed_s": round(time.time() - t0, 1),
            "gaps": gaps, "per_window": per_window}
