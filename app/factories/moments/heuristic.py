"""Método B (baseline): heurística de texto sobre unidades. Existe para ser BATIDO por outros métodos.

Pontua cada unidade (exclamação, números, marcadores de história, palavras fortes, risada, nomes próprios,
enrolação) e cada janela pela densidade (pontos por 30 s) mais bônus/penalidades de borda. Janela com
patrocinador é descartada. Pesos ficam em WEIGHTS e vão para o registro do experimento.
"""
from __future__ import annotations

import re
from itertools import accumulate
from typing import Sequence

from core.contracts import UnitIndex, dur_pref, make_moment
from .windows import Range, iter_windows, pick_non_overlapping

VERSION = "1"
WEIGHTS = {"excl": 1.2, "digit": 0.5, "story": 1.0, "intense": 0.8, "laugh": 1.0, "name": 0.15,
           "filler": -0.6, "after_question": 1.0, "continuation_start": -1.5, "sentence_end": 0.5,
           "open_end": -0.5, "dur_bonus": 1.5}                 # dur_bonus: 0 em 25 s, +1.5 em 60 s (prioridade para perto de 1 min)

RE_STORY = re.compile(r"\b(?:he|she|they|i|we)\s+(?:hit|knocked|punched|jumped|dropped|slapped|called|told|said|woke|passed|fell|grabbed|threw|kicked)\b"
                      r"|\bone day\b|\band then\b|\bi remember\b|\bthe next\b", re.I)
RE_INTENSE = re.compile(r"\b(?:crazy|insane|wild|nuts|unreal|never|hardest|worst|killed|dead|blood|scared|afraid|shocked|"
                        r"knocked out|out cold|unconscious|lawsuit|fired|arrested|jail|prison|gun|knife|millions?|billions?)\b", re.I)
RE_LAUGH = re.compile(r"\b(?:ha ?ha+|lol|laughs?|laughing|hilarious|funny)\b", re.I)
RE_FILLER = re.compile(r"\byou know\b|\bwhat i'm saying\b|\bi mean\b|\bkind of\b|\bsort of\b", re.I)
RE_SPONSOR = re.compile(r"promo code|sign up|sportsbook|parlay|\bbet(?:ting)?\b|\bodds\b|presented by|use code|fathead|doublecoverage\d+|"
                        r"(?:using|use) (?:our|the) code|% off|support us|\bmerch\b|signing up", re.I)
RE_CONT = re.compile(r"^(?:and|but|so|because|which|or|then|also)\b", re.I)
RE_NAME = re.compile(r"(?<![.?!]\s)(?<!^)\b[A-Z][a-z]{2,}\b")


def unit_features(text: str) -> dict[str, float]:
    return {
        "excl": text.count("!"), "digit": min(len(re.findall(r"\d+", text)), 3),
        "story": len(RE_STORY.findall(text)), "intense": min(len(RE_INTENSE.findall(text)), 3),
        "laugh": len(RE_LAUGH.findall(text)), "name": min(len(RE_NAME.findall(text)), 4),
        "filler": min(len(RE_FILLER.findall(text)), 3), "sponsor": len(RE_SPONSOR.findall(text)),
    }


def find_moments(idx: UnitIndex, *, min_dur: float = 25.0, max_dur: float = 60.0, t_min: float = 0.0,
                 exclude: Sequence[Range] = (), top: int = 10) -> list[dict]:
    us, W = idx.units, WEIGHTS
    feats = [unit_features(u.text) for u in us]
    uscore = [sum(W[k] * v for k, v in f.items() if k in W) for f in feats]
    pre = [0.0] + list(accumulate(uscore))
    pre_sp = [0] + list(accumulate(int(f["sponsor"] > 0) for f in feats))

    scored: list[tuple[float, int, int]] = []
    for i, j in iter_windows(idx, min_dur, max_dur, t_min, exclude):
        if pre_sp[j + 1] - pre_sp[i]:
            continue
        dur = us[j].end - us[i].start
        s = (pre[j + 1] - pre[i]) / dur * 30
        if i > 0 and us[i - 1].text.rstrip().endswith("?"):
            s += W["after_question"]
        if RE_CONT.match(us[i].text):
            s += W["continuation_start"]
        s += W["sentence_end"] if us[j].text.rstrip().endswith((".", "?", "!")) else W["open_end"]
        s += W["dur_bonus"] * dur_pref(dur)
        scored.append((s, i, j))

    out = []
    for rank, (sc, i, j) in enumerate(pick_non_overlapping(scored, top), start=1):
        agg: dict[str, float] = {}
        for f in feats[i:j + 1]:
            for k, v in f.items():
                if v and k != "sponsor":
                    agg[k] = agg.get(k, 0) + v
        best = max(range(i, j + 1), key=lambda k: uscore[k])
        hook = us[best].text if len(us[best].text) <= 160 else us[best].text[:160].rsplit(" ", 1)[0]
        cat = "humor" if agg.get("laugh") else "historia" if agg.get("story", 0) >= 2 else "frase" if agg.get("excl") else "outro"
        reason = ", ".join(f"{k}×{int(v)}" for k, v in sorted(agg.items(), key=lambda kv: -abs(W.get(kv[0], 0) * kv[1]))[:4])
        out.append(make_moment(idx, f"m{rank:03d}", rank, us[i].uid, us[j].uid, sc, hook, reason, cat))
    return out
