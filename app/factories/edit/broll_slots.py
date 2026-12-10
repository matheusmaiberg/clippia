"""Momentos onde cabe B-roll: pessoas citadas e eventos/objetos filmáveis, em tempo FINAL. Determinístico, sem IA, sem rede.

Função pura `plan(...)`: usada pelo pré-voo (a mensagem de bloqueio lista os slots) e pelo `swarm make` (via `broll_plan.py`, que grava o `broll.md`); não existe comando próprio.
Regras (PRD `docs/prds/broll-momentos-prd.md` §3): o B-roll entra `lead_s` antes da palavra, dura até `max_s`, nunca cobre o gancho, a última
1 s nem a zona de ±`seam_guard_s` de uma emenda; garante que nenhuma lacuna passe de `gap_max_s`; depois completa com pessoas registradas.
"""
from __future__ import annotations

import json
import math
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


def hook_end(recipe: dict | None) -> float:
    h = (recipe or {}).get("hook") or {}
    return float(h.get("start_s", 0)) + float(h.get("duration_s", 0)) + float(h.get("fade_out_ms", 0)) / 1000 if h.get("enabled") else 0.0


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


def select(cands: list[dict], dur: float, p: dict, existing: list[tuple[float, float]] | None = None) -> list[dict]:
    """Cobertura primeiro (nenhuma lacuna > gap_max_s), bônus depois. `existing`: janelas (start, end) de B-rolls já no spec, contam na cobertura."""
    ok = [c for c in cands if c["janela"]]
    cap = max(1, math.floor(dur / p["density_cap_s"]))
    chosen: list[dict] = []
    fixed = list(existing or [])

    def spans():
        return sorted(fixed + [tuple(c["janela"]) for c in chosen if c["janela"]])

    def free(c):
        return all(abs(c["janela"][0] - s0) >= p["max_s"] + p["spacing_s"] for s0, _ in spans())

    while True:
        sp = spans()
        starts, ends = [0.0] + [s for s, _ in sp] + [dur], [0.0] + [e for _, e in sp]
        gaps = [(ends[i], starts[i + 1]) for i in range(len(starts) - 1) if starts[i + 1] - ends[i] > p["gap_max_s"]]
        if not gaps:
            break
        a, b = gaps[0]
        lim = min(b, a + p["gap_max_s"])
        pool = [c for c in ok if a <= c["janela"][0] <= lim and free(c) and c not in chosen]
        if not pool:
            chosen.append(dict(t=None, janela=None, tipo="lacuna", termo=f"sem candidato em {a:.1f}-{lim:.1f}s", consulta="", score=0))
            break
        used = {x.get("key") for x in chosen}
        chosen.append(max(pool, key=lambda c: (c["score"] - (p["repeat_penalty"] if c["key"] in used else 0), -c["t"])))
    for c in sorted(ok, key=lambda c: -c["score"]):
        if len([x for x in chosen if x["janela"]]) + len(fixed) >= cap:
            break
        if c["tipo"] == "pessoa" and c["primeira"] and c not in chosen and free(c):
            chosen.append(c)
    return sorted(chosen, key=lambda c: c["t"] if c["t"] is not None else 1e9)


def plan(words: list[dict], tl, registry: dict, recipe: dict | None = None, spec: dict | None = None,
         lex: dict | None = None, gatilhos=None, sufixo: str = "", convidado: str = "") -> dict:
    """-> {"slots": [...], "descartados": [...]} em tempo final. B-rolls já presentes no `spec` contam na cobertura.

    `gatilhos` (quando fornecido) define o léxico (broll_eventos/stoplist/pessoas) da campanha;
    `sufixo` e `convidado` vêm de `busca.*` da campanha (não fixos no código).
    """
    if gatilhos is not None:
        lex = lex_do_gatilhos(gatilhos)
    p, lex = params(recipe), lex or load_lexico()
    dur = tl.final_dur
    zs = zones(tl, dur, p, hook_end(recipe))
    cs = candidates(played_words(words, tl), registry, zs, dur, p, lex, sufixo=sufixo, convidado=convidado)
    existing = [(float(b["start"]), float(b["end"])) for b in (spec or {}).get("broll") or []]
    slots = select(cs, dur, p, existing)
    keep = {id(c) for c in slots}
    return {"slots": slots, "descartados": [c for c in cs if id(c) not in keep and c["janela"] is None],
            "zonas": [(round(a, 2), round(b, 2)) for a, b in zs]}


def format_slots(res: dict, limit: int = 6) -> str:
    """Texto curto dos slots para a mensagem do pré-voo / log da IA."""
    linhas = []
    for c in res["slots"][:limit]:
        if c["janela"]:
            linhas.append(f"{c['janela'][0]:.2f}-{c['janela'][1]:.2f}s «{c['termo']}» ({c['tipo']}) busca: \"{c['consulta']}\"")
        else:
            linhas.append(f"(sem candidato) {c['termo']}")
    return "; ".join(linhas) or "nenhum slot achado: escolha uma palavra concreta e um silêncio >= 0,25 s fora do gancho e das emendas"
