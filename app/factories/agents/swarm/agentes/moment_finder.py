"""Agente moment_finder v2: descoberta de momentos com VOTAÇÃO entre N modelos free distintos (os N primeiros do roteador), cada um com
cadeia de fallback própria, rodando em PARALELO (threads; o orçamento é thread-safe e respeita ~20 req/min). Cada voto passa pela MESMA validação do
método C (`moments.llm.ingest`: IDs, duração DUR_MIN-DUR_MAX do core/contracts, patrocínio, t_min), mas o GANCHO é por ID: a IA diz `hook_uid`
e o código recorta a frase e aplica o limite (`hook.fit_hook`): nada de "gancho não literal"; gancho de 3,6 s vira aviso, não descarte.
Depois os candidatos são agrupados por sobreposição de unidades tocadas (consenso = nº de modelos que concordam) e cada cluster ganha a NOTA DE
RETENÇÃO calculada por código (`retention.py`); o bônus de duração perto de DUR_MAX só vale se a nota >= params.retention.min_score.

Saída (finder/2): voters[], clusters[] ordenados por rank_eff (cada cluster traz `moment` moments/1 validado, `retention`, `dur`), metrics{}.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from core.contracts import HOOK_MAX_S, HOOK_TOL_S, part_indices
from core.llm_budget import BudgetExceeded
from core.llm_client import LLMError

from factories.moments import llm as mllm

from . import episode_map, evidence, fewshot, fit, hook, pregate, retention
from .common import Ctx, played

HEAT_WEIGHT = 0.4          # peso (em votos) do heatmap do YouTube; só vale quando o vídeo tem heatmap

VERSION = "4"
PROMPTS = ["moment_finder", "dur_rule"]
OVERLAP_MIN = 0.5          # fração das unidades tocadas (do menor) em comum para dois votos serem o mesmo candidato


def check(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("moments"), list) or not d["moments"]:
        return "campo 'moments' (lista não vazia) ausente"
    return None


def cluster(votes: list[dict], idx) -> list[dict]:
    """votes: [{voter, rank, moment}] -> clusters por sobreposição de unidades tocadas. Representante provisório = melhor rank (empate: voter mais prioritário)."""
    votes = sorted(votes, key=lambda v: (v["voter"] < 0, v["rank"], v["voter"]))      # voto do motor heurístico (voter -1) nunca é o representante se um modelo votou
    cl: list[dict] = []
    for v in votes:
        s = set(played(idx, v["moment"]))
        for c in cl:
            inter = len(s & c["set"])
            if inter / max(min(len(s), len(c["set"])), 1) >= OVERLAP_MIN:
                c["members"].append(v)
                break
        else:
            cl.append({"set": s, "members": [v]})
    return cl


def story_alts(idx, stories: list[dict], raw: dict) -> list[str]:
    """Opções de gancho das fichas cuja faixa cruza as unidades que o momento toca (IDs, na ordem das fichas)."""
    parts = raw.get("parts")
    if not parts:
        return []
    try:
        ks = [k for p in parts for k in part_indices(idx, p)]
    except (KeyError, ValueError, TypeError):
        return []
    lo, hi = (min(ks), max(ks)) if ks else (0, -1)
    out: list[str] = []
    for s in stories:
        if idx.pos[s["u_start"]] <= hi and idx.pos[s["u_end"]] >= lo:
            out += [u for u in s["hook_options"] if u not in out]
    return out


def prepare(idx, raw_moments, stories: list[dict], words=None, params: dict | None = None, names: list[str] | None = None) -> tuple[list[dict], dict]:
    """Gancho por ID + AJUSTE DE DURAÇÃO (fit.py, sem requisição): recorta/ajusta cada momento cru antes da validação. -> (momentos crus ajustados, contagem por ação)."""
    out, acts = [], {}
    params = params or {}
    for r in raw_moments:
        if not isinstance(r, dict):
            out.append(r)
            continue
        fixed, info = hook.fit_hook(idx, r, story_alts(idx, stories, r) if r.get("parts") else [])
        acts[info["acao"]] = acts.get(info["acao"], 0) + 1
        if fixed is None:
            continue
        fixed = dict(fixed)
        fixed["_flags"] = {"gancho": info}
        if words is not None and params.get("fit_enabled", True) and fixed.get("parts"):
            fm, finfo = fit.fit_parts(idx, fixed, words, params.get("fit"), params.get("retention"), names, params.get("t_min", 0.0))
            acts["fit_" + finfo["estado"]] = acts.get("fit_" + finfo["estado"], 0) + 1
            if fm is None:
                out.append(fixed)                               # segue como veio: o ingest conta o descarte por duração
                continue
            if finfo["estado"] == "ajustado":
                fixed = dict(fm, _flags={"gancho": info, "fit": {k: v for k, v in finfo.items() if k != "estado"}})
        out.append(fixed)
    return out, acts


def finder_input(ctx: Ctx, t_min: float, excl: list[tuple[float, float]]) -> str:
    """Entrada do finder: unidades SEM o trecho antes do t_min e SEM as faixas de exclusoes.json (viram uma linha `[faixa excluída]`), few-shot da campanha (se houver)."""
    aidx = evidence.allowed_index(ctx.idx, t_min, excl)
    txt = mllm.build_input(aidx, [], t_min, ctx.idx.units[-1].end, fewshot.examples(ctx.c, ctx.idx) or None)
    if t_min <= 0:
        txt = txt.replace("## Cortes do usuário no início (exemplos de gosto; não escolha nada abaixo de 0 s)\n\n", "")
    ex = [u for u in ctx.idx.units if evidence.blocked(u, t_min, excl) == "faixa_excluida"]
    out, prev_pos = [], None
    pos_in_all = {u.uid: k for k, u in enumerate(ctx.idx.units)}
    for ln in txt.split("\n"):
        if ln.startswith("[u") and "|" in ln:
            uid = ln[1:ln.index(" |")]
            k = pos_in_all.get(uid)
            if prev_pos is not None and k is not None and k > prev_pos + 1:
                gap = [u for u in ex if prev_pos < pos_in_all[u.uid] < k]
                if gap:
                    out.append(evidence.exclusion_note(gap[0].start, gap[-1].end))
            prev_pos = k
        out.append(ln)
    return "\n".join(out)


def run(ctx: Ctx) -> dict:
    import time
    from core import log as clog
    clog.step("iniciando moment_finder")
    t0 = time.perf_counter()
    n = int(ctx.params.get("voters", 3))
    ranked = ctx.ranked("moments_discover")
    voters = ranked[:n]                                              # os N primeiros modelos DISTINTOS do roteador
    if len(voters) < n:
        raise SystemExit(f"só {len(voters)} modelos free servem moments_discover; o swarm precisa de {n} para votar")
    t_min, top = ctx.params["t_min"], int(ctx.params.get("per_voter_top", 12))
    mp = ctx.inputs["episode_map"]
    stories = mp.get("stories") or []
    excl = evidence.exclude_ranges(ctx.c)
    user = episode_map.brief(mp) + "\n" + finder_input(ctx, t_min, excl)
    rest = [m for m in ranked if m not in voters]                    # fallback de cada voto nunca cai em outro votante

    def vote(vi: int):
        t0 = time.perf_counter()
        rot = rest[vi % len(rest):] + rest[:vi % len(rest)] if rest else []          # fallbacks em paralelo não colidem no mesmo modelo
        try:
            res = ctx.ask("moments_discover", "moment_finder", user, check, models=[voters[vi]] + rot, T_MIN=f"{t_min:g}", task=f"voto{vi + 1}")
            return vi, res, None, time.perf_counter() - t0
        except BudgetExceeded:
            raise
        except LLMError as e:
            return vi, None, e, time.perf_counter() - t0

    ex = ThreadPoolExecutor(max_workers=n)
    try:
        results = sorted((f.result() for f in [ex.submit(vote, vi) for vi in range(n)]), key=lambda r: r[0])
    finally:
        ex.shutdown(wait=False)
    info, votes, used = [], [], set()
    for vi, res, err, dt in results:
        m = voters[vi]
        if err is not None:
            info.append({"voter": vi, "model_pedido": m, "model": None, "erro": str(err)[:300], "validos": 0, "wall_s": round(dt, 1)})
            continue
        if res.model in used:                                        # dois votos caindo no mesmo modelo de fallback não são dois votos
            info.append({"voter": vi, "model_pedido": m, "model": res.model, "erro": "fallback caiu em modelo que já votou", "validos": 0, "wall_s": round(dt, 1)})
            continue
        used.add(res.model)
        raws, acts = prepare(ctx.idx, res.data["moments"], stories, ctx.words(), ctx.params, fit.names_from_map(mp))
        moments, stats = mllm.ingest(ctx.idx, raws, t_min=t_min, top=top, hook_max=HOOK_MAX_S + HOOK_TOL_S)
        keep = []
        for mo in moments:                                           # nada que toque antes do t_min ou numa faixa excluída chega ao crítico (os LLMs recebem o episódio filtrado, mas conferimos)
            why = evidence.touches_blocked(ctx.idx, played(ctx.idx, mo), t_min, excl)
            if why:
                stats[why] = stats.get(why, 0) + 1
            else:
                keep.append(mo)
        moments = keep
        stats["recebidos"] = len(res.data["moments"])
        stats["hook_longo"] = stats.get("hook_longo", 0) + len(res.data["moments"]) - len(raws)          # descartados pelo fit (gancho > limite + tolerância)
        info.append({"voter": vi, "model_pedido": m, "model": res.model, "recebidos": stats["recebidos"], "validos": len(moments), "wall_s": round(dt, 1),
                     "gancho": acts, "descartes": {k: v for k, v in stats.items() if k not in ("erros", "recebidos") and v}, "erros": stats["erros"][:6]})
        votes += [{"voter": vi, "rank": mo["rank"], "moment": mo, "model": res.model} for mo in moments]
    heur = evidence.heuristic_moments(ctx.c, ctx.idx, t_min)          # 4º votante, determinístico (0 requisição), peso separado
    votes += [{"voter": -1, "rank": mo["rank"], "moment": mo, "model": "heuristic/1"} for mo in heur]
    rcfg = {**retention.DEFAULT_CFG, **ctx.params.get("retention", {})}
    words = ctx.words()
    mp_c = mp["candidates"]
    out = []
    hm = evidence.heat_levels(ctx.c)                                 # heatmap real do YouTube (vazio se o vídeo não tem)
    hmax = max((v for _, _, v in hm), default=1.0) or 1.0
    gate = pregate.Gate(ctx, stories, fit.names_from_map(mp))
    pg_desc: list[dict] = []
    for c in cluster(votes, ctx.idx):
        for v in c["members"]:                                       # nota de retenção de cada versão do candidato (código puro)
            v["ret"] = retention.retention(ctx.idx, v["moment"], words, rcfg)
        models_in = [v for v in c["members"] if v["voter"] >= 0]
        order = sorted(models_in, key=lambda v: (-v["ret"]["score"], v["rank"])) if models_in else [c["members"][0]]          # versão com maior retenção entre as dos modelos primeiro
        rep_v, pg, last = None, None, None
        for cand_v in order:                                         # PRÉ-PORTÃO: conserta (abertura de host, pronome, gancho...) e só descarta falha objetiva; tenta a próxima versão se uma falhar
            m2, pinfo = gate.process(cand_v["moment"], words)
            if m2 is not None:
                rep_v = cand_v if m2 is cand_v["moment"] else dict(cand_v, moment=m2, ret=retention.retention(ctx.idx, m2, words, rcfg))
                pg = pinfo
                break
            last = pinfo
        if rep_v is None:
            pg_desc.append({"u_start": order[0]["moment"]["u_start"], "u_end": order[0]["moment"]["u_end"], "hook": order[0]["moment"]["hook"][:70], **(last or {})})
            continue
        rep = rep_v["moment"]
        voters_in = sorted({v["voter"] for v in c["members"] if v["voter"] >= 0})
        hv = [v for v in c["members"] if v["voter"] < 0]
        i, j = ctx.idx.span(rep["u_start"], rep["u_end"])
        in_map = any(not (j < ctx.idx.pos[x["u_start"]] or i > ctx.idx.pos[x["u_end"]]) for x in mp_c)
        norm_score = sum(v["moment"]["score"] for v in c["members"]) / len(c["members"])
        dur = rep.get("dur") or round(rep["end"] - rep["start"], 1)
        bonus, applied = retention.duration_bonus(dur, rep_v["ret"], rcfg)
        heat = round(evidence.heat_of(hm, rep["start"], rep["end"]) / hmax, 3) if hm else None
        # Encontra referents do episode_map que cobrem este cluster (match por sobreposição de unidades)
        referents = []
        for story in stories:
            s_start, s_end = story.get("u_start"), story.get("u_end")
            if s_start is None or s_end is None:
                continue
            try:
                s_start_pos = ctx.idx.pos[s_start]
                s_end_pos = ctx.idx.pos[s_end]
            except (KeyError, AttributeError):
                continue
            overlap_start = max(i, s_start_pos)
            overlap_end = min(j, s_end_pos)
            if overlap_start <= overlap_end:
                for r in story.get("referents") or []:
                    pid = r.get("refers_to")
                    if pid:
                        referents.append(str(pid))
        referents = list(set(referents))  # únicos
        
        out.append({"votes": len(voters_in), "voters": [info[k]["model"] for k in voters_in], "score": round(norm_score, 4), "in_map": in_map, "dur": dur,
                    "retention": {**rep_v["ret"], "dur_bonus": bonus, "dur_bonus_aplicado": applied, "min_score": rcfg["min_score"]},
                    "heat": heat, "rank_eff": round(len(voters_in) + bonus + (HEAT_WEIGHT * heat if heat is not None else 0.0), 3),
                    "heuristic": {"rank": hv[0]["rank"], "score": hv[0]["moment"]["score"]} if hv else None, "pregate": pg,
                    "members": [{"model": v["model"], "rank": v["rank"], "u_start": v["moment"]["u_start"], "u_end": v["moment"]["u_end"],
                                 "hook": v["moment"]["hook"], "retention": v["ret"]["score"]} for v in c["members"]], "moment": rep, "referents": referents})
    out.sort(key=lambda x: (-x["rank_eff"], -x["retention"]["score"], x["heuristic"] is None, -x["score"]))
    for k, c in enumerate(out, 1):
        c["id"] = f"k{k:03d}"
    rec = sum(i.get("recebidos", 0) for i in info)
    val = sum(i["validos"] for i in info)
    desc: dict[str, int] = {}
    for i in info:
        for k, v in i.get("descartes", {}).items():
            desc[k] = desc.get(k, 0) + v
    pg_sum = {"limpos": sum(1 for c in out if c["pregate"]["estado"] == "limpo"), "consertados": sum(1 for c in out if c["pregate"]["estado"] == "consertado"),
              "anotados": sum(1 for c in out if c["pregate"]["estado"] == "anotado"), "descartados": pg_desc, "stats": gate.stats,
              "acoes": [{"cluster": c["id"], **a} for c in out for a in c["pregate"].get("acoes", [])]}
    metrics = {"votos_recebidos": rec, "votos_validos": val, "pct_validos": round(val / rec, 3) if rec else 0.0, "descartes": desc,
               "dur_candidatos": sorted(round(c["dur"]) for c in out), "n_entre_50_60": sum(50 <= c["dur"] <= 60 for c in out)}
    dt = time.perf_counter() - t0
    clog.step(f"moment_finder concluído: {len(out)} clusters, {val} votos válidos")
    clog.metric("phase_duration_s", round(dt, 3), phase="moment_finder", clusters=len(out), valid_votes=val)
    return {"schema": "finder/2", "voters": info, "n_voters_ok": sum(1 for i in info if i["validos"]), "n_raw": len(votes) - len(heur), "metrics": metrics,
            "heuristic": {"n": len(heur), "exclui": evidence.exclude_ranges(ctx.c)}, "pregate": pg_sum, "clusters": out}
