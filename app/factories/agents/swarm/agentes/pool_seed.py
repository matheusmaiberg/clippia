"""Pool determinístico de sementes (0 requisição).

Reusa `moments/heuristic.find_moments` **sem o teto de janela 25–60 s** (min_dur=15, max_dur=150,
top=30) para gerar sementes brutas, aplica o conserto do `pregate.Gate.process` (mesma validação do
moment_finder: pronome sem dono, abertura do host/CTA, patrocínio, logo, anuncio_inteiro — só descarta
falha objetiva: faixa excluída/antes do t_min ou anúncio inteiro) e pontua cada semente com
`retention.retention` (código puro) + `heat` do heatmap do YouTube.

Saída `seed/1`: janelas não sobrepostas com `ch_id` (capítulo do YouTube ao qual pertencem), `score`,
`heat` e `retention`. Não faz requisição de LLM, não toca segredo, não usa rede.

Aceite (T2.1): ≥ 22 sementes não sobrepostas no Benavidez; cobertura ≥ 85 % dos capítulos com fala;
tempo < 5 s.
"""
from __future__ import annotations

import time
from datetime import datetime

from core.contracts import DUR_MIN, DUR_MAX, make_moment, make_moments_doc
from core.schemas import SCHEMA_SEED, check_schema

from factories.moments import heuristic
from factories.moments.windows import pick_non_overlapping

from . import evidence, fit, pregate, retention
from .common import Ctx, played

VERSION = "1"
SCHEMA = "seed/1"

TOP = 30          # sementes brutas da heurística (mais que as 25 do finder para ter margem)
MIN_DUR = 15.0    # abaixo de 25 s ainda vale como semente (será ajustada nas fases seguintes)
MAX_DUR = 150.0   # acima de 60 s também vale (será cortada nas fases seguintes)


def _chapter_id(caps: list[dict], k: int) -> str:
    return f"c{k + 1:02d}"


def _chapter_of(caps: list[dict], idx, u_start: str, u_end: str) -> str | None:
    """ID do capítulo que contém (ou é sobreposto por) a janela; None se não houver capítulo."""
    try:
        i, j = idx.span(u_start, u_end)
    except (KeyError, ValueError):
        return None
    for k, ch in enumerate(caps):
        cs, ce = ch.get("u_start"), ch.get("u_end")
        if cs is None or ce is None:
            continue
        try:
            ci, cj = idx.span(cs, ce)
        except (KeyError, ValueError):
            continue
        if i <= cj and j >= ci:   # sobrepõe o capítulo
            return _chapter_id(caps, k)
    return None


def run(ctx: Ctx) -> dict:
    import time as _t
    from core import log as clog

    clog.step("iniciando pool_seed")
    t0 = _t.perf_counter()

    idx = ctx.idx
    c = ctx.c
    t_min = float(ctx.params.get("t_min", 0.0))
    excl = evidence.exclude_ranges(c)
    mp = ctx.inputs.get("episode_map") or {}
    caps = mp.get("chapters") or []
    stories = mp.get("stories") or []
    names = fit.names_from_map(mp)
    words = ctx.words()
    rcfg = {**retention.DEFAULT_CFG, **ctx.params.get("retention", {})}

    # 1. Sementes brutas da heurística (sem o teto 25-60 s).
    brutos = heuristic.find_moments(
        idx, min_dur=MIN_DUR, max_dur=MAX_DUR, t_min=t_min, exclude=excl, top=TOP,
        subjects=[])

    # 2. Aplica o conserto do pregate a cada semente bruta.
    gate = pregate.Gate(ctx, stories, names)
    sementes: list[dict] = []
    descartes_pregate: list[dict] = []
    for m in brutos:
        m2, pinfo = gate.process(m, words)
        if m2 is None:
            descartes_pregate.append({"u_start": m.get("u_start"), "u_end": m.get("u_end"),
                                      "hook": (m.get("hook") or "")[:70],
                                      "estado": pinfo.get("estado"), "motivo": pinfo.get("motivo")})
            continue
        # 3. Pontuação por código puro.
        ret = retention.retention(idx, m2, words, rcfg)
        hm = evidence.heat_levels(c)
        hmax = max((v for _, _, v in hm), default=1.0) or 1.0
        dur = m2.get("dur") or round(m2["end"] - m2["start"], 1)
        heat = round(evidence.heat_of(hm, m2["start"], m2["end"]) / hmax, 3) if hm else None
        ch_id = _chapter_of(caps, idx, m2["u_start"], m2["u_end"])
        sementes.append({
            "u_start": m2["u_start"], "u_end": m2["u_end"],
            "start": m2["start"], "end": m2["end"], "dur": dur,
            "score": round(float(m2.get("score", 0.0)), 4),
            "heat": heat,
            "retention": ret["score"],
            "ch_id": ch_id,
            "hook": m2.get("hook", ""),
            "reason": m2.get("reason", ""),
            "category": m2.get("category", "outro"),
            "pregate": pinfo,
        })

    # 4. Remove sobreposições (guloso por score de retenção).
    scored = []
    span_para_k = {}
    for k, s in enumerate(sementes):
        try:
            i, j = idx.span(s["u_start"], s["u_end"])
        except (KeyError, ValueError):
            continue
        scored.append((s["retention"], i, j))
        span_para_k[(i, j)] = k
    chosen = pick_non_overlapping(scored, TOP)
    escolhidas = [sementes[span_para_k[(i, j)]] for _, i, j in chosen]

    # 5. Monta o documento seed/1 com IDs sequenciais e ch_id.
    out_seeds = []
    for rank, s in enumerate(escolhidas, 1):
        out_seeds.append({
            "id": f"s{rank:03d}",
            "ch_id": s["ch_id"],
            "u_start": s["u_start"], "u_end": s["u_end"],
            "start": s["start"], "end": s["end"], "dur": s["dur"],
            "score": s["score"], "heat": s["heat"],
            "retention": {"score": s["retention"]},
            "hook": s["hook"], "reason": s["reason"], "category": s["category"],
        })

    doc = make_moments_doc(ctx.episode, "", {"name": "pool_seed", "version": VERSION,
                                               "executor": "codigo", "params": {
                                                   "top": TOP, "min_dur": MIN_DUR,
                                                   "max_dur": MAX_DUR, "t_min": t_min}},
                           out_seeds)
    doc["schema"] = SCHEMA
    check_schema(doc, SCHEMA, "seed/1")

    dt = _t.perf_counter() - t0
    clog.step(f"pool_seed concluído: {len(out_seeds)} sementes não sobrepostas")
    clog.metric("phase_duration_s", round(dt, 3), phase="pool_seed",
                seeds=len(out_seeds), descartes_pregate=len(descartes_pregate))
    return {"schema": SCHEMA, "version": VERSION, "created": doc.get("created"),
            "method": doc["method"], "seeds": out_seeds,
            "metrics": {"brutos": len(brutos), "apos_pregate": len(sementes),
                        "nao_sobrepostas": len(out_seeds), "descartes_pregate": descartes_pregate,
                        "wall_s": round(dt, 3)}}
