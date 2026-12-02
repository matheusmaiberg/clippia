"""Features determinísticas por unidade para montar clipes (pensar como clipper): candidatos a GANCHO (hook), a PAYOFF e
fronteiras de HISTÓRIA. Não decide nada sozinho: marca candidatos na entrada do LLM e permite uma heurística-base sem LLM.

hook_score   frase curta e completa, número, palavra forte, nome próprio, exclamação; punição para continuação ('and/so/but...'),
             enrolação e fala maior que HOOK_MAX_S.
payoff_score frase completa que fecha: depois dela vem pausa ou pergunta nova do host; contraste/risada; punição para frase aberta.
stories      começam em pergunta do host (unidade que termina em '?' com >= 5 palavras e não é enrolação).
"""
from __future__ import annotations

import re

from core.contracts import HOOK_MAX_S, UnitIndex
from .heuristic import RE_FILLER, RE_INTENSE, RE_LAUGH, RE_NAME, RE_SPONSOR

RE_CONT = re.compile(r"^(?:and|but|so|because|which|or|then|also|that's why|yeah|like)\b", re.I)
RE_CONTRAST = re.compile(r"\b(?:but|never|ever|turned out|that's why|until|still|actually|wasn't|didn't|nobody)\b", re.I)
RE_OPEN_END = re.compile(r"\b(?:because|and|but|so|the|a|to|of|with)\s*[.…]*$", re.I)
RE_TAG_Q = re.compile(r"(?:you know|right|okay|ok)\s*\?$", re.I)


def words_n(text: str) -> int:
    return len(text.split())


def hook_score(idx: UnitIndex, k: int) -> float:
    u = idx.units[k]
    t, n = u.text.strip(), words_n(u.text)
    if n < 3 or u.dur > HOOK_MAX_S or RE_SPONSOR.search(t):
        return -9.0
    s = 0.0
    s += 1.0 if t.endswith((".", "!", "?")) else -1.0
    s += 1.0 if n <= 12 else 0.0
    s += 0.5 if n <= 8 else 0.0
    s += 0.7 if re.search(r"\d", t) else 0.0
    s += min(len(RE_INTENSE.findall(t)), 2) * 1.0
    s += min(len(RE_NAME.findall(t)), 3) * 0.3
    s += 0.5 if "!" in t else 0.0
    s += 0.4 if t.endswith("?") and not RE_TAG_Q.search(t) else 0.0
    s -= 2.0 if RE_CONT.match(t) else 0.0
    s -= 2.0 if RE_FILLER.search(t) else 0.0
    return s


def payoff_score(idx: UnitIndex, k: int) -> float:
    us = idx.units
    u = us[k]
    t, n = u.text.strip(), words_n(u.text)
    if n < 3 or RE_OPEN_END.search(t) or RE_SPONSOR.search(t):
        return -9.0
    s = 1.0 if t.endswith((".", "!", "?")) else -1.0
    if k + 1 < len(us):
        nxt = us[k + 1]
        s += 0.7 if nxt.start - u.end >= 0.8 else 0.0
        s += 0.7 if nxt.text.strip().endswith("?") and words_n(nxt.text) >= 5 else 0.0
    s += 0.7 if RE_CONTRAST.search(t) else 0.0
    s += 1.0 if RE_LAUGH.search(t) else 0.0
    s += 0.5 if n <= 14 else 0.0
    s -= 2.0 if RE_FILLER.search(t) else 0.0
    return s


def host_question(idx: UnitIndex, k: int) -> bool:
    t = idx.units[k].text.strip()
    return t.endswith("?") and words_n(t) >= 5 and not RE_TAG_Q.search(t) and not RE_FILLER.search(t)


def story_starts(idx: UnitIndex) -> list[int]:
    return [k for k in range(len(idx)) if host_question(idx, k)]


def marks(idx: UnitIndex, t_min: float = 0.0, top_frac: float = 0.06) -> dict[str, str]:
    """uid -> marcas ('H' candidato a gancho, 'P' a payoff, 'Q' início de história). Só unidades a partir de t_min."""
    ks = [k for k in range(len(idx)) if idx.units[k].start >= t_min]
    n = max(int(len(ks) * top_frac), 1)
    top_h = {k for k in sorted(ks, key=lambda k: -hook_score(idx, k))[:n] if hook_score(idx, k) > 1.5}
    top_p = {k for k in sorted(ks, key=lambda k: -payoff_score(idx, k))[:n] if payoff_score(idx, k) > 1.5}
    out: dict[str, str] = {}
    for k in ks:
        m = ("Q" if host_question(idx, k) else "") + ("H" if k in top_h else "") + ("P" if k in top_p else "")
        if m:
            out[idx.units[k].uid] = m
    return out
