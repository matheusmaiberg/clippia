"""Tokens minúsculos sem pontuação e sem possessivo final ('s) — regra única.

Fiel a `factories/edit/people.tok` (a mesma de `effects/core/triggers._tok`):
"FOREMAN'S" casa com 'foreman'. Listas STOP NÃO moram aqui: seguem nos seus
consumidores (seo/mining/broll_reuse/preflight).
"""
from __future__ import annotations

import re


def tok(s) -> list[str]:
    out = []
    for p in str(s).split():
        t = re.sub(r"'s$", "", re.sub(r"[^\w']", "", p.lower()))
        if t:
            out.append(t)
    return out
