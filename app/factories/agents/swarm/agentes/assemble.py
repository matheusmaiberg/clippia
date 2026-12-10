"""Agente assemble (sem LLM): momentos da nota (todos, em ordem de nota) -> moments.json no contrato moments/1 que `edit/clip` consome. A F5 o substitui por `moments_md`."""
from __future__ import annotations

from core.contracts import HOOK_MAX_S, HOOK_TOL_S, make_moments_doc, validate_moments_doc

from .common import Ctx

VERSION = "1"
PROMPTS: list[str] = []


def run(ctx: Ctx) -> dict:
    import time
    from core import log as clog
    clog.step("iniciando assemble")
    t0 = time.perf_counter()
    nota = ctx.inputs["nota"]
    moments = []
    for rank, c in enumerate(nota["candidates"], 1):               # todos, na ordem da nota (nulos no fim); o usuário escolhe os ids depois
        m = dict(c["moment"])
        m.update(id=c["id"], rank=rank, score=round((c["nota"] if c.get("nota") is not None else 0.0) / 10, 4))
        m["flags"] = {"nota": c.get("nota"), "motivo": c.get("motivo"), "sem_nota_ia": bool(c.get("sem_nota_ia")), "origem": c.get("origem"),
                      "riscos": [r["code"] for r in c["risks"]], "retencao": (c.get("retention") or {}).get("score"), "gancho": (m.get("flags") or {}).get("gancho")}
        moments.append(m)
    method = {"name": "swarm", "version": "2", "executor": "swarm", "prompt_sha1": None,
              "params": {"t_min": ctx.params["t_min"], "nota_model": nota.get("model")}}
    doc = make_moments_doc(ctx.c.transcript(ctx.episode).stem, ctx.units_key, method, moments)
    # nada some por validação: duração fora de 25-60 s e ID/faixa inválida já são riscos (`duracao_fora`, `nao_renderizavel`) do pool; aqui só avisa
    errs = validate_moments_doc(doc, ctx.idx, min_dur=0.0, max_dur=1e9, hook_max=HOOK_MAX_S + HOOK_TOL_S)
    if errs:
        clog.warn(f"assemble: {len(errs)} aviso(s) de validação (momentos mantidos na lista)", primeiros=errs[:3])
    dt = time.perf_counter() - t0
    clog.step(f"assemble concluído: {len(moments)} moments gerados")
    clog.metric("phase_duration_s", round(dt, 3), phase="assemble", moments=len(moments))
    return {"schema": "assemble/1", "n_moments": len(moments), "ids": [m["id"] for m in moments], "_files": {"moments.json": doc}}
