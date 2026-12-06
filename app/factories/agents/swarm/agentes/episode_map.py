"""Agente episode_map v3: o episódio INTEIRO numa chamada (capacidade `episode_map` do roteador) -> mapa + FICHAS de história.

Saída (episode_map/3): chapters, people, brands, tone, candidates (SEMPRE).
`stories` (fichas: narrador, referentes, contexto que falta, ganchos por ID, payoff, riscos) é OPCIONAL — controlado por parâmetro `with_stories` (padrão: False).
O código CONFERE o mapa sem LLM: IDs existentes/dentro da faixa; nome de cada pessoa aparece na unidade `first_uid` (senão corrige ou zera); `narrator` x câmera ativa (`speakers.py`); ganchos faltantes são preenchidos pelo código. O mapa é o contexto FIXO de todas as tarefas seguintes (`brief`).
REQ-EPM-01: Output minimalista por padrão; stories só se pedido.
"""
from __future__ import annotations

import re

from core.contracts import HOOK_MAX_S, STORY_MAX_S

from . import evidence, retention, speakers
from .common import RISK_CODES, Ctx, uid_ok

VERSION = "4"
PROMPTS = ["episode_map", "dur_rule"]
STORY_CAP_S = STORY_MAX_S - 10.0       # ficha acima disto é cortada pelo código (o finder copiava a faixa da ficha e estourava a regra de 120 s entre as pontas)
STORY_TAIL = 2                         # unidades depois do payoff que a ficha cortada ainda leva


def blocked_ranges(ctx: Ctx) -> list[tuple[float, float]]:
    return evidence.exclude_ranges(ctx.c)


def units_text(ctx: Ctx) -> str:
    """Episódio anotado SEM o trecho antes do t_min da campanha e sem as faixas de exclusoes.json (viram uma linha `[faixa excluída]`)."""
    return evidence.annotated_units(ctx.c, ctx.idx, ctx.params.get("t_min", 0.0), blocked_ranges(ctx), ctx.episode)


def cap_story(idx, a: str, b: str, payoff: str | None, cap: float = STORY_CAP_S) -> tuple[str, str, dict | None]:
    """Ficha acima de `cap` s: corta em volta do `payoff_uid` (fim = payoff + STORY_TAIL unidades; início = o primeiro que cabe) ou, sem payoff, os primeiros `cap` s.
    -> (u_start, u_end, info|None). Código puro."""
    i, j = idx.span(a, b)
    dur = lambda x, y: idx.units[y].end - idx.units[x].start               # noqa: E731
    if dur(i, j) <= cap:
        return a, b, None
    if payoff and i <= idx.pos[payoff] <= j:
        e = idx.pos[payoff]
        while e < j and e - idx.pos[payoff] < STORY_TAIL and dur(i, e + 1) <= cap + 15:
            e += 1
        s0 = i
        while s0 < e and dur(s0, e) > cap:
            s0 += 1
        how = "em_volta_do_payoff"
    else:
        s0, e = i, i
        while e < j and dur(i, e + 1) <= cap:
            e += 1
        how = "primeiros_segundos"
    return idx.units[s0].uid, idx.units[e].uid, {"modo": how, "de": [a, b], "dur_antes": round(dur(i, j), 1), "dur_depois": round(dur(s0, e), 1)}


def trim_blocked(idx, a: str, b: str, t_min: float, excl) -> tuple[str, str, dict | None]:
    """Ficha que cruza região bloqueada (antes do t_min / faixa excluída): fica com a MAIOR sequência de unidades livres. Vazia = (a, a, {'vazia': True})."""
    i, j = idx.span(a, b)
    runs, cur = [], []
    for k in range(i, j + 1):
        if evidence.blocked(idx.units[k], t_min, excl):
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append(k)
    if cur:
        runs.append(cur)
    if len(runs) == 1 and runs[0][0] == i and runs[0][-1] == j:
        return a, b, None
    if not runs:
        return a, a, {"vazia": True}
    best = max(runs, key=lambda r: idx.units[r[-1]].end - idx.units[r[0]].start)
    return idx.units[best[0]].uid, idx.units[best[-1]].uid, {"modo": "regiao_bloqueada", "de": [a, b]}


def _span_ok(idx, a, b) -> bool:
    return uid_ok(idx, a) and uid_ok(idx, b) and idx.pos[a] <= idx.pos[b]


def _inside(idx, u, a, b) -> bool:
    return uid_ok(idx, u) and idx.pos[a] <= idx.pos[u] <= idx.pos[b]


def check(idx):
    def validate(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("chapters"), list) or not d["chapters"]:
            return "campo 'chapters' (lista não vazia) ausente"
        for ch in d["chapters"]:
            if not isinstance(ch, dict) or not _span_ok(idx, ch.get("u_start"), ch.get("u_end")):
                return f"capítulo com u_start/u_end inexistente ou fora de ordem: {str(ch)[:100]}"
        if not isinstance(d.get("stories"), list) or not d["stories"]:
            return "campo 'stories' (lista de fichas, não vazia) ausente"
        return None
    return validate


def code_hook_options(idx, i: int, j: int, n: int = 3) -> list[str]:
    """Ganchos por código: frases curtas (<= HOOK_MAX_S) e fortes dentro da faixa, as mais fortes/curtas primeiro."""
    cand = [(k, u) for k, u in enumerate(idx.units[i:j + 1], i) if 0.8 <= u.dur <= HOOK_MAX_S and len(u.text.split()) >= 3 and retention._strong(u.text)]
    cand.sort(key=lambda x: (-sum(bool(v) for v in retention.heuristic.unit_features(x[1].text).values()), x[1].dur))
    return [u.uid for _, u in cand[:n]]


def _fix_people(idx, people: list[dict]) -> tuple[list[dict], int]:
    """O nome da pessoa tem que aparecer (escrito) na unidade first_uid; senão procura a 1ª unidade com o nome; senão zera. -> (people, corrigidos)."""
    fixed = 0
    for p in people:
        toks = [t.lower() for t in re.findall(r"[A-Za-z']{3,}", p["name"])]
        if not toks:
            continue
        ok = p["first_uid"] and any(t in idx.units[idx.pos[p["first_uid"]]].text.lower() for t in toks)
        if not ok:
            hit = next((u.uid for u in idx.units if any(re.search(r"\b" + re.escape(t) + r"\b", u.text.lower()) for t in toks[-1:])), None)
            p["first_uid_original"] = p["first_uid"]
            p["first_uid"] = hit
            fixed += 1
    return people, fixed


def run(ctx: Ctx) -> dict:
    """REQ-EPM-01: Output minimalista por padrão.
    with_stories = ctx.params.get("with_stories", False) controla se inclui `stories` completo.
    """
    import time
    from core import log as clog
    clog.step("iniciando episode_map")
    t0 = time.perf_counter()
    t_min = ctx.params["t_min"]
    with_stories = ctx.params.get("with_stories", False)
    excl = blocked_ranges(ctx)
    res = ctx.ask("episode_map", "episode_map", f"# Entrada: {len(ctx.idx)} unidades\n\n{evidence.LEGENDA}\n\n" + units_text(ctx) + "\n", check(ctx.idx), T_MIN=f"{t_min:g}", task="episode_map")
    d, idx = res.data, ctx.idx
    stats = {"fichas_cortadas_110s": 0, "fichas_aparadas_regiao_bloqueada": 0, "fichas_invalidas": 0, "ganchos_invalidos": 0, "ganchos_por_codigo": 0, "payoff_invalido": 0, "risco_codigo_desconhecido": 0}
    stories = []
    # Processa stories apenas se pedido; mas sempre extrai candidates
    raw_stories = d.get("stories") or []
    for x in raw_stories:
        if not (isinstance(x, dict) and _span_ok(idx, x.get("u_start"), x.get("u_end"))):
            stats["fichas_invalidas"] += 1
            continue
        a, b = x["u_start"], x["u_end"]
        a, b, tinfo = trim_blocked(idx, a, b, t_min, excl)
        if tinfo and tinfo.get("vazia"):
            stats["fichas_invalidas"] += 1
            continue
        stats["fichas_aparadas_regiao_bloqueada"] += bool(tinfo)
        pay0 = x.get("payoff_uid") if _inside(idx, x.get("payoff_uid"), a, b) else None
        a, b, cinfo = cap_story(idx, a, b, pay0)
        stats["fichas_cortadas_110s"] += bool(cinfo)
        hooks = []
        for u in x.get("hook_options") or []:
            if _inside(idx, u, a, b) and u not in hooks:
                hooks.append(u)
            else:
                stats["ganchos_invalidos"] += 1
        src = "ia"
        if not hooks:
            hooks, src = code_hook_options(idx, *idx.span(a, b)), "codigo"
            stats["ganchos_por_codigo"] += 1
        pay = x.get("payoff_uid")
        if not _inside(idx, pay, a, b):
            pay = None
            stats["payoff_invalido"] += 1
        risks = []
        for r in x.get("risks") or []:
            if isinstance(r, dict):
                code = r.get("code") if r.get("code") in RISK_CODES else "outro"
                stats["risco_codigo_desconhecido"] += code != r.get("code")
                risks.append({"code": code, "detail": str(r.get("detail", ""))[:240]})
        refs = [{"pronoun": str(r.get("pronoun", ""))[:8], "refers_to": str(r.get("refers_to", "?"))[:60], "at_uid": r.get("at_uid") if uid_ok(idx, r.get("at_uid")) else None}
                for r in x.get("referents") or [] if isinstance(r, dict)]
        if with_stories:
            stories.append({"id": f"s{len(stories) + 1:02d}", "u_start": a, "u_end": b, "ajuste_codigo": [i for i in (tinfo, cinfo) if i] or None, "kind": str(x.get("kind", "outro")), "why": str(x.get("why", ""))[:300],
                            "narrator": str(x.get("narrator", ""))[:60], "referents": refs, "context_missing": str(x.get("context_missing", ""))[:300],
                            "hook_options": hooks[:3], "hook_words": x.get("hook_words") if isinstance(x.get("hook_words"), list) else None,
                            "hook_source": src, "payoff_uid": pay, "risks": risks})
    # conferência do narrador x câmera (código; 0 requisição) - só se tem stories
    aliases = dict(ctx.params.get("speaker_aliases") or {})
    track = {}
    if with_stories and stories:
        samples = {s["id"]: speakers.sample_uids(idx, s["u_start"], s["u_end"]) for s in stories}
        track = speakers.speaker_track(ctx.c, idx, ctx.units_key, [u for v in samples.values() for u in v], episode=ctx.episode) if ctx.params.get("check_speakers", True) else {}
        stats.update(narradores_inconsistentes=0, narradores_nao_verificados=0)
        for s in stories:
            s["narrator_check"] = speakers.check_narrator(idx, track, samples[s["id"]], s["narrator"], aliases)
            st = s["narrator_check"]["status"]
            stats["narradores_inconsistentes"] += st == "inconsistente"
            stats["narradores_nao_verificados"] += st == "nao_verificado"
    people = [{"name": str(p["name"]), "role": str(p.get("role", "other")), "first_uid": p.get("first_uid") if uid_ok(idx, p.get("first_uid")) else None,
               "notes": str(p.get("notes", ""))[:300]} for p in d.get("people") or [] if isinstance(p, dict) and p.get("name")]
    people, stats["pessoas_first_uid_corrigido"] = _fix_people(idx, people)
    brands = [{"name": str(b["name"]), "first_uid": b.get("first_uid") if uid_ok(idx, b.get("first_uid")) else None}
              for b in d.get("brands") or [] if isinstance(b, dict) and b.get("name")]
    # candidates: se tem stories, deriva delas; senão usa candidates do LLM (d.get("candidates"))
    if stories:
        cands = [{"u_start": s["u_start"], "u_end": s["u_end"], "why": s["why"], "kind": s["kind"]} for s in stories]
    else:
        cands = [{"u_start": c.get("u_start"), "u_end": c.get("u_end"), "why": c.get("why", ""), "kind": c.get("kind", "outro")}
                 for c in d.get("candidates") or [] if isinstance(c, dict) and _span_ok(idx, c.get("u_start"), c.get("u_end"))]
    dt = time.perf_counter() - t0
    clog.step(f"episode_map concluído: {len(stories)} histórias, {len(cands)} candidatos (with_stories={with_stories})")
    clog.metric("phase_duration_s", round(dt, 3), phase="episode_map", stories=len(stories), candidates=len(cands))
    out = {"schema": "episode_map/3", "chapters": d["chapters"], "people": people, "brands": brands, "tone": str(d.get("tone", "")),
           "candidates": cands, "descartes": stats, "camera_checada": bool(track)}
    if with_stories:
        out["stories"] = stories
    return out


def _story_line(s: dict) -> str:
    nc = s.get("narrator_check") or {}
    if nc.get("status") == "inconsistente":
        narr = f"{s['narrator']} «CONFERIR: {nc['motivo']}; quem narra de fato parece ser {nc['dominant']}»"
    elif nc.get("status") == "ok":
        narr = f"{s['narrator']} (câmera confirma)"
    else:
        narr = f"{s['narrator']} (não verificado)"
    refs = "; ".join(f"{r['pronoun']}={r['refers_to']}" for r in s["referents"]) or "-"
    risks = "; ".join(f"{r['code']}: {r['detail']}" for r in s["risks"] if r["code"] != "imagem_negativa") or "nenhum"
    info = "; ".join(r["detail"] for r in s["risks"] if r["code"] == "imagem_negativa")
    risks += f" | nota informativa (não influencia a escolha): {info}" if info else ""
    return (f"- {s['id']} {s['u_start']}–{s['u_end']} ({s['kind']}): {s['why']} | narrador: {narr} | pronomes: {refs} | contexto que falta: {s['context_missing'] or '-'} | "
            f"ganchos: {', '.join(s['hook_options']) or '-'} | payoff: {s['payoff_uid'] or '-'} | riscos: {risks}")


def brief(data: dict) -> str:
    """Contexto fixo do mapa para TODOS os agentes seguintes (texto; sem segundos)."""
    L = ["## Mapa do episódio (feito por outro agente e conferido pelo código; pode errar)", f"Tom: {data.get('tone', '')}", "", "Capítulos:"]
    L += [f"- {c['u_start']}–{c['u_end']} «{c.get('title', '')}» ({c.get('tone', '')}): {c.get('summary', '')}" for c in data["chapters"]]
    L += ["", "Pessoas:"] + [f"- {p['name']} ({p['role']}): {p['notes']}" for p in data["people"]]
    if data["brands"]:
        L += ["", "Marcas/patrocinadores (nunca em texto de tela; trechos de patrocínio não servem): " + ", ".join(b["name"] for b in data["brands"])]
    if data.get("stories"):
        L += ["", "Fichas de história (narrador, a quem cada pronome se refere, contexto que falta para o espectador frio, ganchos e payoff por ID, riscos):"]
        L += [_story_line(s) for s in data["stories"]]
    else:
        L += ["", "Candidatos amplos:"] + [f"- {c['u_start']}–{c['u_end']} ({c['kind']}): {c['why']}" for c in data["candidates"]]
    return "\n".join(L) + "\n"
