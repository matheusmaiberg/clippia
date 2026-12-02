"""Nota de RETENÇÃO calculada por código (0 requisição), função pura sobre dados que já estão em disco (unidades + palavras alinhadas ~20 ms).

Componentes (cada um 0-1; nota = média ponderada, pesos em swarm.json -> params.retention.weights):
  pace          palavras/min de articulação do trecho tocado (fala mole/arrastada pontua menos; faixa pace_lo..pace_hi)
  pauses        maior silêncio e fração de silêncio entre palavras consecutivas tocadas
  fillers       muletas por 100 palavras ("you know", "I mean", "kind of"...)
  hook_density  fração das frases tocadas com força de gancho (exclamação, número, palavra forte, risada, pergunta, negação/superlativo)
  hook_size     tamanho do gancho falado (<= 3 s ideal; 3,5 s limite; acima disso a nota cai)
  payoff        a história FECHA: há parte payoff, termina em frase completa, dura 2-8 s e tem frase de fecho forte
O bônus de duração perto de 60 s (peso em votos; NEUTRO = 0 por padrão, só liga com `peso_60s` na campanha.json) SÓ vale se a nota >= `min_score` (swarm.json): esticar com enrolação mata a retenção.
Medidas, não opinião: sem LLM, sem rede, determinístico.
"""
from __future__ import annotations

import re

from core.contracts import DUR_MAX, DUR_MIN, dur_pref, part_indices

from factories.moments import heuristic

DEFAULT_CFG = {"min_score": 0.55, "dur_weight": 0.0, "pace_lo": 190, "pace_hi": 290,      # wpm de ARTICULAÇÃO (soma da duração das unidades; este podcast fala a ~210-330)
              
               "weights": {"pace": 0.15, "pauses": 0.20, "fillers": 0.15, "hook_density": 0.15, "hook_size": 0.15, "payoff": 0.20}}
FILLERS = re.compile(r"\b(?:you know(?: what i mean)?|i mean|kind of|sort of|basically|literally|you see|like,|right\?|man,|dude,|or whatever|and stuff|and everything)", re.I)
STRONG = re.compile(r"\b(?:never|first time|only|best|worst|greatest|biggest|nobody|everybody|always|didn't|couldn't|wouldn't|can't|won't|killed|knocked|died|saved)\b", re.I)
PAUSE_MIN_S = 0.35


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _strong(text: str) -> bool:
    f = heuristic.unit_features(text)
    return bool(f["excl"] or f["intense"] or f["laugh"] or f["digit"] or text.rstrip().endswith("?") or STRONG.search(text))


def retention(idx, moment: dict, words: list[dict] | None = None, cfg: dict | None = None, hook_s: float | None = None) -> dict:
    """-> {score, components{...}, detail{...}}. `moment` no formato moments/1 (com `parts`) ou contíguo (u_start/u_end)."""
    cfg = {**DEFAULT_CFG, **(cfg or {})}
    parts = moment.get("parts") or [{"role": "clip", "u_start": moment["u_start"], "u_end": moment["u_end"]}]
    ks = [k for p in parts for k in part_indices(idx, p)]
    us = [idx.units[k] for k in ks]
    n_words = sum(len(u.text.split()) for u in us)
    speech = sum(u.end - u.start for u in us) or 1e-6
    wpm = n_words / speech * 60
    # pausas: só entre palavras consecutivas NA ORIGEM e ambas tocadas (o jump cut já tirou o resto)
    gaps: list[float] = []
    if words:
        played_w = {w for u in us for w in range(u.w0, u.w1 + 1)}
        for w in sorted(played_w):
            if w + 1 in played_w and w + 1 < len(words):
                gaps.append(max(words[w + 1]["s"] - words[w]["e"], 0.0))
    else:
        gaps = [max(idx.units[k + 1].start - idx.units[k].end, 0.0) for k in ks if k + 1 in set(ks)]
    longest = max(gaps, default=0.0)
    pause_frac = sum(g for g in gaps if g >= PAUSE_MIN_S) / speech
    fill_n = sum(len(FILLERS.findall(u.text)) for u in us)
    fill_rate = fill_n / max(n_words, 1) * 100
    dens = sum(_strong(u.text) for u in us) / max(len(us), 1)
    hp = parts[0] if parts[0].get("role") == "hook" else None
    if hook_s is None:
        hk = part_indices(idx, hp) if hp else []
        hook_s = (idx.units[hk[-1]].end - idx.units[hk[0]].start) if hk else 0.0
    last = parts[-1] if parts[-1].get("role") == "payoff" else None
    pk = part_indices(idx, last) if last else []
    pay = 0.0
    if pk:
        ptxt = " ".join(idx.units[k].text for k in pk)
        pdur = idx.units[pk[-1]].end - idx.units[pk[0]].start
        pay = 0.4 + (0.2 if ptxt.rstrip()[-1:] in ".!?\"'" else 0.0) + (0.2 if 2.0 <= pdur <= 8.0 else 0.0) + (0.2 if _strong(ptxt) else 0.0)
    comp = {"pace": _clamp((wpm - cfg["pace_lo"]) / (cfg["pace_hi"] - cfg["pace_lo"])), "pauses": 0.5 * (1 - _clamp((longest - 0.7) / 1.3)) + 0.5 * (1 - _clamp(pause_frac / 0.15)),
            "fillers": 1 - _clamp(fill_rate / 6), "hook_density": _clamp(dens / 0.5),
            "hook_size": 1.0 if hook_s <= 3.0 else _clamp(1.0 - (hook_s - 3.0) / 1.5) if hook_s else 0.0, "payoff": pay}
    w = cfg["weights"]
    score = sum(w[k] * comp[k] for k in w) / sum(w.values())
    return {"score": round(score, 3), "components": {k: round(v, 3) for k, v in comp.items()},
            "detail": {"wpm": round(wpm, 1), "maior_pausa_s": round(longest, 2), "pausa_frac": round(pause_frac, 3), "muletas_100": round(fill_rate, 2),
                       "frases_fortes": round(dens, 2), "hook_s": round(hook_s, 2), "palavras": n_words}}


def duration_bonus(dur: float, ret: dict, cfg: dict | None = None) -> tuple[float, bool]:
    """(bônus em votos, aplicado?): dur_weight * dur_pref(dur) SÓ se a nota de retenção >= min_score."""
    cfg = {**DEFAULT_CFG, **(cfg or {})}
    ok = ret["score"] >= cfg["min_score"]
    return (round(cfg["dur_weight"] * dur_pref(dur, DUR_MIN, DUR_MAX), 3) if ok else 0.0), ok
