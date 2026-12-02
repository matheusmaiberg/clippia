"""Fases narrativas do clipe: hook -> setup -> tension -> [twist] -> payoff (twist é opcional).

Modelo puro (sem IA, sem ffmpeg). Duas fontes alimentam o mesmo formato:
  - `parts` do swarm (moments/2), via `phases_from_parts`;
  - `phases` escrito à mão no clip.json: [{"role": "hook", "start": 0.0, "end": 3.2}, ...] em SEGUNDOS DO CLIPE FINAL.
"""
from __future__ import annotations

PHASES = ("hook", "setup", "tension", "twist", "payoff")
OPTIONAL = frozenset({"twist"})
_TOL_S = 0.25      # folga de arredondamento entre o fim de uma fase e o início da próxima


def role_order_errors(roles: list[str]) -> list[str]:
    """Ordem dos papéis (sem tempo): válidos, 1º hook, último payoff, ordem não decrescente, no máximo 1 twist."""
    errs: list[str] = []
    if any(r not in PHASES for r in roles):
        errs.append(f"role fora de {PHASES}")
        return errs
    if len(roles) < 2 or roles[0] != "hook" or roles[-1] != "payoff":
        errs.append("precisa de >= 2 fases, a primeira 'hook' e a última 'payoff'")
    ranks = [PHASES.index(r) for r in roles]
    if any(b < a for a, b in zip(ranks, ranks[1:])):
        errs.append("fases fora da ordem hook -> setup -> tension -> twist -> payoff")
    if roles.count("twist") > 1:
        errs.append("no máximo 1 twist")
    return errs


def validate_phases(phases: list[dict], final_dur: float) -> list[str]:
    """Erros de um `phases` do clip.json (tempos no clipe final). Lista vazia = válido."""
    if not phases:
        return ["phases vazio"]
    errs = role_order_errors([p.get("role") for p in phases])
    prev_end = 0.0
    for p in phases:
        try:
            a, b = float(p["start"]), float(p["end"])
        except (KeyError, TypeError, ValueError):
            errs.append(f"fase {p.get('role')}: start/end ausentes ou inválidos")
            continue
        if b <= a:
            errs.append(f"fase {p.get('role')}: end <= start")
        if a < prev_end - _TOL_S:
            errs.append(f"fase {p.get('role')} começa em {a:.1f}s antes de a anterior acabar ({prev_end:.1f}s)")
        if a < -_TOL_S or b > final_dur + _TOL_S:
            errs.append(f"fase {p.get('role')} ({a:.1f}-{b:.1f}s) fora do clipe (0-{final_dur:.1f}s)")
        prev_end = max(prev_end, b)
    return errs


def phases_from_parts(parts: list[dict], seg_ranges: list[tuple[float, float]]) -> list[dict]:
    """Fases a partir de `parts` do swarm. `seg_ranges[i]` = (início, fim) no CLIPE FINAL da parte i, na mesma ordem de `parts`."""
    return [{"role": p["role"], "start": round(a, 3), "end": round(b, 3)} for p, (a, b) in zip(parts, seg_ranges)]
