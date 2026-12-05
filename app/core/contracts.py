"""Contratos entre estágios. Regra central: método de descoberta devolve IDs de unidade, nunca segundos.

units/1    {schema, source_sha1, params, units:[{uid,w0,w1,start,end,text}]}
moments/1  {schema, episode, units_sha1, method{name,version,executor,prompt_sha1,params},
            created, moments:[{id,rank,u_start,u_end,start,end,score,hook,reason,category,flags}]}
Momento MONTADO (clipper): `parts` = partes na ordem de reprodução [{role: hook|setup|tension|payoff, u_start, u_end, drop?}],
mais `overlay` (2 linhas de texto na tela), `title`, `sense_check`. O 1º é o gancho falado (<= 3,5 s, pode vir do futuro da história:
cold open) e o último é o payoff; nenhuma unidade se repete; setup e payoff são da mesma história (<= 120 s entre as pontas).
Os segundos de um momento são CALCULADOS aqui a partir das unidades.
"""
from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import datetime
from typing import Any

SCHEMA_UNITS = "units/1"
SCHEMA_MOMENTS = "moments/1"
DUR_MIN, DUR_MAX = 25.0, 60.0          # janela de duração tocada dos clipes; 60 s tem PRIORIDADE (retenção alta perto de 1 min)


def dur_pref(dur: float, lo: float = DUR_MIN, hi: float = DUR_MAX) -> float:
    """0 em lo, 1 em hi: quanto mais perto de 1 minuto, maior o peso (usado pela heurística e pelo ranking do swarm)."""
    return min(max((dur - lo) / (hi - lo), 0.0), 1.0)


# Taxonomia fechada da mineração por frase (R3) + valores legados ainda aceitos para não
# invalidar runs antigos. `moments find --method phrases` só emite os BEATS.
BEATS = ("pull_raro", "preco_upgrade", "fail_morte", "historia_pessoal", "reacao_chat",
         "vitoria", "tutorial", "conflito", "outro")
CATEGORIES = BEATS + ("historia", "frase", "humor", "reacao")


def norm(text: str) -> str:
    """Minúsculas, sem pontuação, espaços únicos: comparação de 'hook literal'."""
    return " ".join(re.sub(r"[^\w\s']", " ", text.lower()).split())


@dataclass(frozen=True, slots=True)
class Unit:
    uid: str
    w0: int
    w1: int
    start: float
    end: float
    text: str

    @property
    def dur(self) -> float:
        return self.end - self.start


class UnitIndex:
    """Acesso O(1) por uid e O(log n) por tempo."""

    def __init__(self, units: list[Unit]):
        self.units = units
        self.pos = {u.uid: i for i, u in enumerate(units)}
        self._starts = [u.start for u in units]
        self._ends = [u.end for u in units]

    @classmethod
    def from_doc(cls, doc: dict[str, Any]) -> "UnitIndex":
        if doc.get("schema") != SCHEMA_UNITS:
            raise ValueError(f"schema inesperado: {doc.get('schema')!r}")
        return cls([Unit(**u) for u in doc["units"]])

    def __len__(self) -> int:
        return len(self.units)

    def span(self, u_start: str, u_end: str) -> tuple[int, int]:
        i, j = self.pos[u_start], self.pos[u_end]
        if j < i:
            raise ValueError(f"u_end {u_end} antes de u_start {u_start}")
        return i, j

    def text(self, i: int, j: int) -> str:
        return " ".join(u.text for u in self.units[i:j + 1])

    def first_starting_at_or_after(self, t: float) -> int:
        return min(bisect_left(self._starts, t - 1e-6), len(self.units) - 1)

    def last_ending_at_or_before(self, t: float) -> int:
        return max(bisect_right(self._ends, t + 1e-6) - 1, 0)


from .phases import PHASES as ROLES, role_order_errors   # hook/setup/tension/[twist]/payoff; a definição mora em core/phases.py
HOOK_MAX_S = 3.5          # o gancho falado tem que caber nos ~3 s que seguram o scroll
HOOK_TOL_S = 0.6          # tolerância do swarm: gancho de 3,5 a 4,1 s NÃO é reprovado, vira aviso (flags.hook_aviso) para o crítico/usuário; acima disso, erro
STORY_MAX_S = 120.0       # setup e payoff precisam ser da MESMA história (até ~2 min entre as pontas)


def part_indices(idx: UnitIndex, part: dict) -> list[int]:
    """Índices das unidades realmente tocadas de uma parte (intervalo menos `drop`)."""
    i, j = idx.span(part["u_start"], part["u_end"])
    drop = {idx.pos[u] for u in part.get("drop", [])}
    return [k for k in range(i, j + 1) if k not in drop]


def parts_duration(idx: UnitIndex, parts: list[dict]) -> float:
    """Duração tocada: soma, por grupo de unidades consecutivas, de (fim da última - início da primeira)."""
    total = 0.0
    for p in parts:
        ks = part_indices(idx, p)
        a = 0
        for n in range(1, len(ks) + 1):
            if n == len(ks) or ks[n] != ks[n - 1] + 1:
                total += idx.units[ks[n - 1]].end - idx.units[ks[a]].start
                a = n
    return total


def make_moment(idx: UnitIndex, mid: str, rank: int, u_start: str, u_end: str, score: float,
                hook: str, reason: str, category: str = "outro", flags: dict | None = None,
                parts: list[dict] | None = None, overlay: list[str] | None = None, title: str = "",
                sense_check: str = "") -> dict:
    """Momento contíguo (sem `parts`) ou montado (com `parts`: lista na ORDEM DE REPRODUÇÃO, cada parte com role
    hook|setup|tension|payoff, u_start, u_end e `drop` opcional). Com `parts`, u_start/u_end são os limites da HISTÓRIA
    (a menor e a maior unidade tocada) e start/end o intervalo dela em segundos; `dur` é a duração realmente tocada."""
    if parts:
        ks = [k for p in parts for k in part_indices(idx, p)]
        u_start, u_end = idx.units[min(ks)].uid, idx.units[max(ks)].uid
    i, j = idx.span(u_start, u_end)
    m = {
        "id": mid, "rank": rank, "u_start": u_start, "u_end": u_end,
        "start": round(idx.units[i].start, 3), "end": round(idx.units[j].end, 3),
        "score": round(float(score), 4), "hook": hook, "reason": reason,
        "category": category if category in CATEGORIES else "outro", "flags": flags or {},
    }
    if parts:
        m["parts"] = [{k: v for k, v in p.items() if k in ("role", "u_start", "u_end", "drop")} for p in parts]
        m["dur"] = round(parts_duration(idx, parts), 3)
        m["sense_check"] = sense_check
    if overlay:
        m["overlay"] = overlay
    if title:
        m["title"] = title
    return m


def make_moments_doc(episode: str, units_sha1: str, method: dict, moments: list[dict]) -> dict:
    return {"schema": SCHEMA_MOMENTS, "episode": episode, "units_sha1": units_sha1,
            "method": method, "created": datetime.now().isoformat(timespec="seconds"),
            "moments": moments}


def validate_moment(m: dict, idx: UnitIndex, min_dur: float, max_dur: float, hook_max: float = HOOK_MAX_S) -> list[str]:
    """Erros de um momento; lista vazia = válido. Checa IDs, ordem, duração e hook literal."""
    errs: list[str] = []
    parts = m.get("parts")
    try:
        if parts:
            ks_all = [k for p in parts for k in part_indices(idx, p)]
            i, j = (min(ks_all), max(ks_all)) if ks_all else (0, -1)
            if "u_start" in m and "u_end" in m:                       # os limites declarados da história têm que conter as partes
                si, sj = idx.span(m["u_start"], m["u_end"])
                if si > i or sj < j:
                    errs.append("partes fora dos limites da história (u_start/u_end)")
                i, j = si, sj
        else:
            i, j = idx.span(m["u_start"], m["u_end"])
    except (KeyError, ValueError) as e:
        return [f"ids inválidos: {e}"]
    if not parts:
        dur = idx.units[j].end - idx.units[i].start
        if not (min_dur <= dur <= max_dur):
            errs.append(f"duração {dur:.1f}s fora de [{min_dur},{max_dur}]")
        hook = norm(m.get("hook", ""))
        if not hook:
            errs.append("hook vazio")
        elif hook not in norm(idx.text(i, j)):
            errs.append("hook não é trecho literal das unidades")
        return errs
    # --- momento montado
    errs += [f"parts: {e}" for e in role_order_errors([p.get("role") for p in parts])]
    seen: set[int] = set()
    for p in parts:
        for k in part_indices(idx, p):
            if k in seen:
                errs.append(f"unidade {idx.units[k].uid} aparece em mais de uma parte")
            seen.add(k)
    body = [part_indices(idx, p) for p in parts[1:] if p.get("role") != "hook" and part_indices(idx, p)]
    for a_, b_ in zip(body, body[1:]):
        if b_[0] < a_[-1]:
            errs.append("partes setup/tension/payoff fora da ordem da origem (resposta sob outra pergunta?)")
            break
    story_dur = idx.units[j].end - idx.units[i].start
    if story_dur > STORY_MAX_S:
        errs.append(f"história de {story_dur:.0f}s (> {STORY_MAX_S:.0f}s): provavelmente junta assuntos diferentes")
    dur = parts_duration(idx, parts)
    if not (min_dur <= dur <= max_dur):
        errs.append(f"duração tocada {dur:.1f}s fora de [{min_dur},{max_dur}]")
    if parts[0].get("role") == "hook":
        hk = parts_duration(idx, parts[:1])
        if hk > hook_max:
            errs.append(f"hook falado de {hk:.1f}s (> {hook_max:g}s)")
        htxt = " ".join(idx.units[k].text for k in part_indices(idx, parts[0]))
        hook = norm(m.get("hook", ""))
        if not hook:
            errs.append("hook vazio")
        elif hook not in norm(htxt):
            errs.append("hook não é trecho literal da parte 'hook'")
    return errs


def validate_moments_doc(doc: dict, idx: UnitIndex, min_dur: float = DUR_MIN, max_dur: float = DUR_MAX, hook_max: float = HOOK_MAX_S) -> list[str]:
    errs: list[str] = []
    if doc.get("schema") != SCHEMA_MOMENTS:
        errs.append(f"schema {doc.get('schema')!r}")
    seen: set[str] = set()
    for m in doc.get("moments", []):
        if m.get("id") in seen:
            errs.append(f"{m.get('id')}: id duplicado")
        seen.add(m.get("id"))
        errs += [f"{m.get('id')}: {e}" for e in validate_moment(m, idx, min_dur, max_dur, hook_max)]
    return errs
