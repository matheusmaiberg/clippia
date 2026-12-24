"""transcript.json (segmentos de ~25 s) -> unidades com ID (frases curtas) a partir das palavras.

Os segmentos do Whisper são grossos demais para servir de ID de corte; as palavras têm tempo próprio.
Quebra: fim de frase (.?!), pausa >= gap, ou unidade passando de max_dur. Unidades com poucas palavras
são coladas à seguinte enquanto couberem em max_dur.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core.atomicio import read_json
from core.contracts import SCHEMA_UNITS
from core.hashing import sha1_file
from core.stage import stage

DEFAULTS = {"max_dur": 12.0, "gap": 0.7, "min_words": 4}
SENT_END = (".", "?", "!")


def split_spans(words: list[dict], max_dur: float, gap: float, min_words: int) -> list[tuple[int, int]]:
    n = len(words)
    spans: list[tuple[int, int]] = []
    a = 0
    for k, w in enumerate(words):
        last = k == n - 1
        brk = last or w["w"].strip().endswith(SENT_END)
        if not brk:
            nxt = words[k + 1]
            brk = nxt["s"] - w["e"] >= gap or nxt["e"] - words[a]["s"] > max_dur
        if brk:
            spans.append((a, k))
            a = k + 1
    merged: list[tuple[int, int]] = []
    k = 0
    while k < len(spans):
        a, b = spans[k]
        while b - a + 1 < min_words and k + 1 < len(spans) and words[spans[k + 1][1]]["e"] - words[a]["s"] <= max_dur:
            k += 1
            b = spans[k][1]
        merged.append((a, b))
        k += 1
    return merged


def build_units(transcript: dict, max_dur: float, gap: float, min_words: int) -> list[dict]:
    words = [w for s in transcript["segments"] for w in s["words"]]
    out = []
    for n, (a, b) in enumerate(split_spans(words, max_dur, gap, min_words)):
        out.append({"uid": f"u{n:04d}", "w0": a, "w1": b,
                    "start": round(words[a]["s"], 3), "end": round(max(words[b]["e"], words[a]["s"]), 3),
                    "text": " ".join(w["w"].strip() for w in words[a:b + 1])})
    return out


@stage("units", version="2")
def units_stage(inputs: dict[str, Path], params: dict[str, Any]) -> dict:
    p = {**DEFAULTS, **params}
    tr = read_json(inputs["transcript"])
    return {"schema": SCHEMA_UNITS, "source_sha1": sha1_file(inputs["transcript"]),
            "transcript_source": p.get("transcript_source"), "params": p,
            "duration": tr.get("duration"), "units": build_units(tr, **{k: p[k] for k in DEFAULTS})}
