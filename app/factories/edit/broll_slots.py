"""Momentos onde cabe B-roll: pessoas citadas e eventos/objetos filmáveis, em tempo FINAL. Determinístico, sem IA, sem rede.

Só primitivos (`params/hook_end/zones/fit/candidates/played_words`) + léxico. O planejamento
(uma semântica só, PRD-2) mora em `broll_planner.planejar`: este módulo não decide mais onde o B-roll entra.
"""
from __future__ import annotations

import json
from pathlib import Path

from .people import tok

LEXICO = Path(__file__).with_name("broll_lexico.json")
DEFAULTS = dict(max_s=2.0, min_s=1.2, lead_s=0.2, gap_max_s=15.0, spacing_s=4.0, density_cap_s=7.0, seam_guard_s=0.35, tail_guard_s=1.0,
                repeat_penalty=20.0, context_s=8.0)


def load_lexico(path: Path = LEXICO) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    return {"eventos": {k: (int(v[0]), v[1]) for k, v in d["eventos"].items()}, "stop": set(d["stop_capitalizadas"]), "convidado": set(d["convidado"])}


def lex_do_gatilhos(gatilhos) -> dict:
    """Constrói o léxico compatível a partir dos gatilhos da campanha (sem dado embutido).

    `gatilhos`: objeto com atributos broll_eventos, stoplist, busca_aliases (ou dict equivalente).
    """
    eventos = {str(f): (3, str(f)) for f in (getattr(gatilhos, "broll_eventos", None) or [])}
    stop = set(getattr(gatilhos, "stoplist", set()) or [])
    convidado = set()
    for pe in getattr(gatilhos, "pessoas", None) or []:
        convidado.add(str(pe.get("nome", "")))
        convidado.update(str(x) for x in (pe.get("alias") or []))
    return {"eventos": eventos, "stop": stop, "convidado": convidado}


def params(recipe: dict | None) -> dict:
    p = dict(DEFAULTS)
    rb = (recipe or {}).get("broll") or {}
    p.update({k: v for k, v in rb.items() if k in DEFAULTS})
    if "cada_s" in rb:                                   # cadência da receita (fala entre B-rolls) = lacuna máxima
        p["gap_max_s"] = float(rb["cada_s"])
    return p


def hook_guard_end(recipe: dict | None) -> float:
    """Fim da janela de guarda do hook de ABERTURA (s), para bloquear B-roll.

    Hook persistente/headline (overlay que fica o clipe todo) NÃO é janela de abertura:
    `persist`/`persistent` verdadeiro, ou `duration_s` sentinela (>= 600s, ex. 9999)
    => retorna 0.0. Hooks curtos reais (ex. 2.8s) continuam guardados."""
    h = (recipe or {}).get("hook") or {}
    if not h.get("enabled"):
        return 0.0
    if h.get("persist") or h.get("persistent"):
        return 0.0
    dur = float(h.get("duration_s", 0))
    if dur >= 600:  # sentinela de headline persistente (receitas usam 9999)
        return 0.0
    return float(h.get("start_s", 0)) + dur + float(h.get("fade_out_ms", 0)) / 1000


def hook_end(recipe: dict | None) -> float:
    """Compat: guarda do hook de abertura (não o fim visual de headline persistente)."""
    return hook_guard_end(recipe)


def played_words(words: list[dict], tl) -> list[dict]:
    """Palavras que tocam no clipe, com tempo FINAL (`t`) e token normalizado (`k`)."""
    out = []
    for a, b in tl.segments:
        for w in words:
            if w["s"] >= a - 0.02 and w["e"] <= b + 0.1:
                t = tl.to_final(w["s"])
                tk = tok(w["w"])
                if t is not None:
                    out.append({**w, "t": t, "k": tk[0] if tk else ""})
    return out


def zones(tl, dur: float, p: dict, hook_s: float) -> list[tuple[float, float]]:
    z = [(0.0, hook_s), (dur - p["tail_guard_s"], dur)]
    acc = 0.0
    for a, b in tl.segments[:-1]:
        acc += (b - a) / tl.speed
        z.append((acc - p["seam_guard_s"], acc + p["seam_guard_s"]))
    return [x for x in z if x[1] > x[0]]


def _frame(t: float, fps: int = 30) -> float:
    return round(round(t * fps) / fps, 4)


def fit(t_word: float, zs: list[tuple[float, float]], dur: float, p: dict) -> tuple[float, float] | None:
    s = _frame(max(0.0, t_word - p["lead_s"]))
    e = min(round(s + p["max_s"], 4), dur)
    for a, b in zs:
        if a < e and s < b:
            if s >= a:                                   # começa dentro da zona: empurra para o fim se a palavra ainda está entrando
                if b <= t_word + 0.15:
                    s = _frame(b)
                    e = min(round(s + p["max_s"], 4), dur)
                    continue
                return None
            e = a
    return (s, round(e, 4)) if e - s >= p["min_s"] else None


def candidates(pw: list[dict], registry: dict, zs, dur: float, p: dict, lex: dict, sufixo: str = "", convidado: str = "") -> list[dict]:
    toks = [w["k"] for w in pw]
    phrases = sorted(((tok(n), pid, n, "pessoa") for pid, pr in registry.items() for n in pr.get("nomes", [])), key=lambda x: -len(x[0]))
    phrases += sorted(((tok(n), n, n, "evento") for n in lex["eventos"]), key=lambda x: -len(x[0]))
    convidado_toks = set(tok(convidado)) if convidado else set(lex.get("convidado", set()))
    out, seen, last_person, k = [], set(), None, 0
    while k < len(pw):
        hit = next(((pt, key, n, kind) for pt, key, n, kind in phrases if pt and toks[k:k + len(pt)] == pt
                    and (len(pt) > 1 or kind != "pessoa" or pw[k]["w"].strip()[:1].isupper())), None)   # apelido de 1 palavra só casa se veio Capitalizado
        if hit is None:                                  # nome próprio fora do registro: 2+ palavras Capitalizadas
            j = k
            while j < len(pw) and pw[j]["w"].strip()[:1].isupper() and pw[j]["k"] not in lex["stop"]:
                j += 1
            if j - k >= 2 and not set(toks[k:j]) <= convidado_toks:
                name = " ".join(w["w"].strip(" ,.?") for w in pw[k:j])
                hit = (toks[k:j], "?" + name, name, "pessoa?")
        if not hit:
            k += 1
            continue
        pt, key, name, kind = hit
        first = key not in seen
        seen.add(key)
        if kind == "pessoa":
            last_person = (pw[k]["t"], name)
        if kind == "evento":
            tier, q = lex["eventos"][name]
            subj = last_person[1].title() if last_person and pw[k]["t"] - last_person[0] <= p["context_s"] else (convidado or "").title()
            query = f"{subj} {q}".strip()
        else:
            tier = (4 if len(pt) > 1 else 3) if kind == "pessoa" else 3
            query = f"{name.title()} {sufixo}".strip()
        out.append(dict(key=key, t=round(pw[k]["t"], 2), janela=fit(pw[k]["t"], zs, dur, p), tipo=kind.rstrip("?"), registrado=kind != "pessoa?",
                        termo=name, consulta=query, score=tier * 10 + (5 if first else 0) + round(5 * pw[k].get("p", 1), 1), primeira=first))
        k += len(pt)
    return out
