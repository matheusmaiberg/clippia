"""Agente assemble (sem LLM): candidatos aprovados no portão -> moments.json no contrato moments/1 que `edit/clip` já consome."""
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
    crit, ap = ctx.inputs["critic"], ctx.approvals["critic"]
    want = ap.get("ids")
    sel = [c for c in crit["candidates"] if (c["id"] in want if want else c["verdict"] in ("aprovado", "ajustar"))]
    moments = []
    for rank, c in enumerate(sel, 1):
        m = dict(c["moment"])
        m.update(id=f"m{rank:03d}", rank=rank, score=round(c["votes"] / max(crit["n_voters"], 1), 4))
        m["flags"] = {"swarm_cluster": c["id"], "votes": c["votes"], "n_voters": crit["n_voters"], "verdict": c["verdict"],
                      "riscos": [r["code"] for r in c["risks"]], "ajuste": c["adjust"],
                      "retencao": (c.get("retention") or {}).get("score"), "gancho": (m.get("flags") or {}).get("gancho")}
        moments.append(m)
    method = {"name": "swarm", "version": "1", "executor": "swarm", "prompt_sha1": None,
              "params": {"t_min": ctx.params["t_min"], "voters": crit["n_voters"], "critic": crit["critic_model"], "arbiter": crit["arbiter_model"],
                         "aprovados_por_ids": want or None}}
    doc = make_moments_doc(ctx.c.transcript(ctx.episode).stem, ctx.units_key, method, moments)
    errs = validate_moments_doc(doc, ctx.idx, hook_max=HOOK_MAX_S + HOOK_TOL_S)
    if errs:
        raise SystemExit("moments.json do swarm inválido:\n  " + "\n  ".join(errs))
    dt = time.perf_counter() - t0
    clog.step(f"assemble concluído: {len(moments)} moments gerados")
    clog.metric("phase_duration_s", round(dt, 3), phase="assemble", moments=len(moments))
    return {"schema": "assemble/1", "n_moments": len(moments), "ids": [m["id"] for m in moments], "_files": {"moments.json": doc}}
