"""Agente critic v3: debate em 2 rodadas sobre os candidatos do moment_finder (até `top_candidates`, em lotes de `critic_batch`).
DECISÃO DO USUÁRIO (2026-12-01): a SELEÇÃO não filtra por risco. Risco de compliance/conteúdo (imagem negativa, referente ambíguo, pronome, marca, patrocínio curto...) vira ANOTAÇÃO
no critic.gate.md (unidade + correção sugerida), nunca veto: o crítico e o árbitro só `rejeitado` por falha OBJETIVA (duração fora de DUR_MIN-DUR_MAX, âncora/ID inválido);
o código converte qualquer `rejeitado` sem falha objetiva em `ajustar` (guarda `verdict_do_arbitro`). O ajuste do árbitro é ESTRUTURADO (`ajuste`: trocar_gancho_por,
cortar_inicio, cortar_fim; só IDs) e a fase `fit` o aplica; nada de reescrever fala.

Rodada 1: crítico frio (modelo diferente do árbitro) revisa TODOS numa chamada. Rodada 2: ÁRBITRO = modelo mais forte do roteador (capacidade
`swarm_arbiter`, nemotron-3-ultra-550b) decide cada um. O código mede duração, retenção e gancho (a IA não julga segundos) e detecta riscos sozinho
(marca/IA/japonês na tela via compliance; pronome sem referente/referente ambíguo/patrocínio via regras do pré-voo sobre o roteiro tocado).
REGRA DURA: risco detectado pelo código NUNCA sai da lista nem pelo árbitro; ele só pode agravar o veredito (aprovado -> ajustar -> rejeitado).
Saída (critic/2) com riscos nos códigos do pré-voo.
"""
from __future__ import annotations

from core import compliance

from core.contracts import DUR_MAX, DUR_MIN

from . import episode_map, evidence, fit as fit_mod, pregate
from .common import RISK_CODES, Ctx, played, script_lines

VERSION = "3"
PROMPTS = ["critic", "arbiter", "dur_rule"]
VERDICTS = {"aprovado", "ajustar", "rejeitado"}
SEVERITY = {"aprovado": 0, "ajustar": 1, "rejeitado": 2}
PREFLIGHT_CODES = ("pronome_sem_referente", "referente_ambiguo", "patrocinio")


def _risks(raw) -> list[dict]:
    out = []
    for r in raw if isinstance(raw, list) else []:
        if isinstance(r, dict):
            code = r.get("code") if r.get("code") in RISK_CODES else "outro"
            out.append({"code": code, "detail": str(r.get("detail", ""))[:300]})
    return out


def preflight_risks(idx, m: dict) -> list[dict]:
    """Mesmas regras do pré-voo (`edit/preflight.findings`) sobre o roteiro tocado: pronome sem dono, referente ambíguo, patrocínio. Falha = sem achado (nunca inventa)."""
    try:
        from factories.edit import people, preflight
        t, script = 0.0, []
        for k in played(idx, m):
            u = idx.units[k]
            script.append({"t": round(t, 1), "speaker": "?", "text": u.text, "words": []})
            t += u.dur
        fs = preflight.findings(script, list(m.get("overlay") or []), people.load_registry())
        seen, out = set(), []
        for f in fs:
            if f["codigo"] in PREFLIGHT_CODES and f["nivel"] == "ERRO" and f["codigo"] not in seen:
                seen.add(f["codigo"])
                out.append({"code": f["codigo"], "detail": f["msg"], "source": "codigo"})
        return out
    except Exception:
        return []


def code_risks(m: dict, idx=None) -> list[dict]:
    """Riscos que o código detecta sozinho: IA/japonês/marca escrita na tela (compliance) + pronome/referente/patrocínio no roteiro (pré-voo)."""
    f = {"overlay": " / ".join(m.get("overlay") or []), "title": m.get("title", "")}
    out = [{"code": x["codigo"], "detail": x["msg"], "source": "codigo"} for x in compliance.text_findings(f, {"overlay"})]
    return out + (preflight_risks(idx, m) if idx is not None else [])


def merge_risks(arbiter: list[dict], code: list[dict]) -> tuple[list[dict], list[str]]:
    """Regra dura: os riscos de código entram SEMPRE (e prevalecem sobre a versão do árbitro). -> (lista final, códigos que o árbitro omitiu)."""
    mine = {r["code"] for r in code}
    risks = [dict(r, source="arbitro") for r in arbiter if r["code"] not in mine] + [dict(r) for r in code]
    omitted = sorted(mine - {r["code"] for r in arbiter})
    return risks, omitted


def aggravate(verdict: str, code: list[dict]) -> tuple[str, bool]:
    """Risco de código impede `aprovado` (piso `ajustar`); o árbitro pode subir para `rejeitado`, nunca descer abaixo do piso.
    Veredito ausente ou fora do contrato nunca aprova: cai no piso `ajustar`."""
    if verdict not in VERDICTS:
        verdict = "ajustar"
    if code and SEVERITY[verdict] < SEVERITY["ajustar"]:
        return "ajustar", True
    return verdict, False


def candidate_text(ctx: Ctx, c: dict, with_context: bool) -> str:
    m, idx = c["moment"], ctx.idx
    r = c.get("retention") or {}
    hk = (m.get("flags") or {}).get("gancho") or {}
    L = [f"## {c['id']} | votos dos modelos {c['votes']}/{ctx.params.get('_n_voters', 3)} | motor heurístico: {'também escolheu' if c.get('heuristic') else 'não escolheu'} | categoria {m['category']}",
         f"medidas do código (não discuta segundos): duração {m.get('dur', m['end'] - m['start']):.0f}s | gancho {hk.get('hook_s', '?')}s{' (' + hk['aviso'] + ')' if hk.get('aviso') else ''} | "
         f"retenção {r.get('score', '?')} (componentes {r.get('components', {})}; mín. {r.get('min_score', '?')}) | heat do YouTube {c.get('heat') if c.get('heat') is not None else 'sem dado'}",
         f"hook: «{m['hook']}»", f"texto de tela: {' / '.join(m.get('overlay') or []) or '-'}", f"título: {m.get('title', '-')}",
         f"o finder diz: {m.get('reason', '')} | sense_check: {m.get('sense_check', '')}"]
    pg = c.get("pregate") or {}
    if pg.get("acoes"):
        L.append("o pré-portão de código JÁ consertou: " + "; ".join(f"{a['achado']}: {a['acao']}" for a in pg["acoes"]))
    if pg.get("anotacoes"):
        L.append("anotações do pré-portão (sem conserto automático; são INFORMAÇÃO): " + "; ".join(f"{a['code']}" + (f" em {a['uid']}" if a.get("uid") else "") + f" ({a['detalhe'][:80]})" for a in pg["anotacoes"]))
    if with_context:
        i = idx.pos[m["u_start"]]
        L.append("contexto ANTERIOR à história (o espectador NÃO ouve):")
        L += [f"  [{u.uid}] {u.text}" for u in idx.units[max(i - 3, 0):i]]
    L += ["ROTEIRO (ordem de reprodução):"] + [f"  {s}" for s in script_lines(idx, m, tags=evidence.tags(idx, ctx.c, ctx.episode))]
    return "\n".join(L)


def _validate_reviews(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("reviews"), list) or not d["reviews"]:
        return "campo 'reviews' (lista não vazia) ausente"
    return None


def _validate_decisions(ids):
    def v(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("decisions"), list):
            return "campo 'decisions' ausente"
        got = {x.get("id"): x for x in d["decisions"] if isinstance(x, dict)}
        miss = [i for i in ids if i not in got]
        if miss:
            return f"faltam decisões para {miss}"
        bad = [i for i in ids if got[i].get("verdict") not in VERDICTS]
        return f"verdict inválido em {bad} (use aprovado|ajustar|rejeitado)" if bad else None
    return v


PREGATE_CODE = {"pronome_sem_dono": "pronome_sem_referente", "abertura_host_cta": "abertura_host_cta", "patrocinio": "patrocinio"}


def pregate_risks(c: dict) -> list[dict]:
    """Anotações que o pré-portão não conseguiu consertar -> riscos (fonte codigo; com a unidade e a correção sugerida). Nunca veto."""
    out = []
    for a in (c.get("pregate") or {}).get("anotacoes", []):
        code = PREGATE_CODE.get(a["code"], a["code"] if a["code"] in RISK_CODES else "outro")
        out.append({"code": code, "detail": f"{a['detalhe']} | unidade {a.get('uid') or '-'} | correção sugerida: {a.get('correcao_sugerida', '-')}", "source": "codigo"})
    return out


def objective_failure(ctx: Ctx, c: dict) -> str | None:
    """ÚNICA razão para `rejeitado`: falha objetiva medida pelo código (duração fora da janela, ID inválido, região excluída). Risco de conteúdo nunca rejeita."""
    m = c["moment"]
    d = c.get("dur") or m.get("dur")
    if d is None or not (DUR_MIN - 1e-6 <= d <= DUR_MAX + 1e-6):
        return f"duração {d} fora de {DUR_MIN:g}-{DUR_MAX:g} s"
    try:
        ks = played(ctx.idx, m)
    except (KeyError, ValueError, TypeError):
        return "ID de unidade inválido"
    why = evidence.touches_blocked(ctx.idx, ks, ctx.params.get("t_min", 0.0), evidence.exclude_ranges(ctx.c))
    return f"toca região bloqueada ({why})" if why else None


def _chunks(xs: list, n: int) -> list[list]:
    return [xs[i:i + n] for i in range(0, len(xs), max(n, 1))]


def run(ctx: Ctx) -> dict:
    import time
    from core import log as clog
    clog.step("iniciando critic")
    t0 = time.perf_counter()
    fin = ctx.inputs.get("pool") or ctx.inputs.get("candidate_pool") or ctx.inputs.get("moment_finder")
    if fin is None:
        raise SystemExit("critic: nem pool nem candidate_pool nem moment_finder encontradas nas entradas")
    ctx.params["_n_voters"] = len(fin.get("voters") or fin.get("clusters") or [])
    cands = (fin.get("candidates") or fin.get("clusters") or [])[:int(ctx.params.get("top_candidates", 28))]
    head = episode_map.brief(ctx.inputs["episode_map"]) + "\n" + evidence.LEGENDA + "\n"
    arb_chain = ctx.ranked("swarm_arbiter")                    # árbitro = o mais forte do roteador (ultra-550b)
    cr_code = {c["id"]: code_risks(c["moment"], ctx.idx) for c in cands}
    for c in cands:                                            # anotações do pré-portão entram como riscos de código (sem duplicar o código já detectado)
        have = {r["code"] for r in cr_code[c["id"]]}
        cr_code[c["id"]] += [r for r in pregate_risks(c) if r["code"] not in have]
    gate_p = pregate.Gate(ctx, ctx.inputs["episode_map"].get("stories") or [], fit_mod.names_from_map(ctx.inputs["episode_map"]))
    reviews, dec, m1, m2 = {}, {}, None, None
    batches = list(_chunks(cands, int(ctx.params.get("critic_batch", 10))))

    # ---------------- rodada 1: crítico frio em paralelo (lotes independentes) ----------------
    def rod1(bi: int) -> tuple[int, dict]:
        batch = batches[bi]
        ids = [c["id"] for c in batch]
        res = ctx.ask("critic_cold_viewer", "critic",
                      head + "\n# Candidatos\n\n" + "\n\n".join(candidate_text(ctx, c, True) for c in batch) + "\n",
                      _validate_reviews,
                      models=ctx.ranked("critic_cold_viewer", exclude=[arb_chain[0]]),
                      task=f"rodada1_critico_lote{bi + 1}")
        nonlocal m1
        m1 = m1 or res.model
        return bi, {x["id"]: x for x in res.data["reviews"] if isinstance(x, dict) and x.get("id") in ids}

    from concurrent.futures import ThreadPoolExecutor, as_completed
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(rod1, bi) for bi in range(len(batches))]
        for fut in as_completed(futs):
            bi, rv_b = fut.result()
            reviews.update(rv_b)

    # ---------------- rodada 2: árbitro só nos contestados (crítico disse rejeitado) ----------------
    contestados: list[dict] = []
    for c in cands:
        rv = reviews.get(c["id"], {})
        if rv.get("verdict") == "rejeitado":
            contestados.append(c)

    if contestados:
        dec_blocks: dict[int, str] = {}
        for c in contestados:
            rv = reviews.get(c["id"], {})
            dec_blocks[c["id"]] = (candidate_text(ctx, c, False)
                                   + f"\ncrítico (rodada 1): veredito={rv.get('verdict', '-')}; riscos={_risks(rv.get('risks'))}; nota: {rv.get('note', '')}"
                                   + f"\nriscos detectados pelo código (fonte: codigo; são ANOTAÇÕES, não veto): {[(x['code'], x['detail'][:160]) for x in cr_code[c['id']]] or 'nenhum'}"
                                   + f"\nopções de gancho da ficha (IDs; para `ajuste.trocar_gancho_por`): {gate_p.alts(c['moment']) or '-'}")
        ids_dec = [c["id"] for c in contestados]

        def rod2() -> dict:
            res = ctx.ask("swarm_arbiter", "arbiter",
                          head + "\n# Candidatos com a revisão do crítico\n\n" + "\n\n".join(dec_blocks[c["id"]] for c in contestados) + "\n",
                          _validate_decisions(ids_dec), models=arb_chain, task="rodada2_arbitro_contestados")
            nonlocal m2
            m2 = m2 or res.model
            return {x["id"]: x for x in res.data["decisions"] if isinstance(x, dict) and x.get("id") in ids_dec}

        with ThreadPoolExecutor(max_workers=1) as ex:
            dec = ex.submit(rod2).result()
    out, restored_n, floored_n, conv_n = [], 0, 0, 0
    for c in cands:
        d = dec.get(c["id"], {}) or {}
        rv = reviews.get(c["id"], {})
        # não contestado: o veredito do árbitro é o do crítico (não foi ao árbitro)
        arb_verdict = d.get("verdict") or rv.get("verdict") or "ajustar"    # sem crítica nem árbitro não há aprovação
        risks, omitted = merge_risks(_risks(d.get("risks")), cr_code[c["id"]])
        verdict, just = arb_verdict, str(d.get("justification", ""))[:600]
        fail = objective_failure(ctx, c)
        if verdict == "rejeitado" and not fail:                # risco de conteúdo NUNCA veta: vira anotação (usuário decide no portão)
            verdict, conv_n = "ajustar", conv_n + 1
            just += " [código: rejeição por risco/qualidade convertida em ANOTAÇÃO; só falha objetiva rejeita]"
        elif fail:
            verdict, just = "rejeitado", just + f" [código: falha objetiva: {fail}]"
        verdict, floored = aggravate(verdict, cr_code[c["id"]])
        if floored:
            just += " [código: risco anotado pelo código: confira no portão]"
        restored_n += bool(omitted)
        floored_n += floored
        adj = pregate.parse_adjust(d.get("ajuste"), ctx.idx, c["moment"], gate_p.alts(c["moment"]))
        out.append({"id": c["id"], "votes": c["votes"], "voters": c["voters"], "heuristic": c.get("heuristic"), "in_map": c["in_map"], "moment": c["moment"],
                    "dur": c.get("dur"), "retention": c.get("retention"), "heat": c.get("heat"), "pregate": c.get("pregate"),
                    "verdict": verdict, "justification": just, "risks": risks, "adjust": str(d.get("adjust_nota") or d.get("adjust") or "")[:400], "adjust_struct": adj,
                    "code_risks": [r["code"] for r in cr_code[c["id"]]], "riscos_restaurados": omitted, "verdict_do_arbitro": arb_verdict, "falha_objetiva": fail,
                    "critic_verdict": rv.get("verdict"), "critic_note": str(rv.get("note", ""))[:300], "critic_risks": _risks(rv.get("risks"))})
    dt = time.perf_counter() - t0
    clog.step(f"critic concluído: {len(out)} candidatos, {sum(1 for c in out if c['verdict'] == 'aprovado')} aprovados, {sum(1 for c in out if c['verdict'] == 'ajustar')} ajustar")
    clog.metric("phase_duration_s", round(dt, 3), phase="critic", candidates=len(out), aprovados=sum(1 for c in out if c['verdict'] == 'aprovado'))
    return {"schema": "critic/3", "n_voters": len(fin.get("voters") or fin.get("clusters") or []), "critic_model": m1, "arbiter_model": m2, "n_candidatos": len(out),
            "regra_dura": {"candidatos_com_risco_de_codigo": sum(bool(c["code_risks"]) for c in out), "arbitro_omitiu_risco_de_codigo": restored_n,
                           "veredito_rebaixado_pelo_codigo": floored_n, "rejeicoes_convertidas_em_anotacao": conv_n, "rejeitados_por_falha_objetiva": sum(1 for c in out if c["falha_objetiva"])},
            "candidates": out}


def gate_ids(data: dict) -> list[str]:
    return [c["id"] for c in data["candidates"]]


def gate_md(ctx: Ctx, data: dict) -> str:
    idx, N = ctx.idx, data["n_voters"]
    L = [f"# Portão humano: critic ({ctx.c.name})", "",
         f"Votação entre {N} modelos; crítico: `{data['critic_model']}`; árbitro: `{data['arbiter_model']}`. Leia o roteiro como espectador frio antes de aprovar.",
         "Riscos são ANOTAÇÕES (unidade + correção sugerida), nunca veto: só falha objetiva (duração, ID, faixa excluída) rejeita. Os com fonte `codigo` o árbitro não remove. Você decide.", "",
         "| id | votos | heat | heurístico | veredito | duração | retenção | riscos (anotações) | hook |", "|---|---|---|---|---|---|---|---|---|"]
    for c in data["candidates"]:
        m, r = c["moment"], c.get("retention") or {}
        L.append(f"| {c['id']} | {c['votes']}/{N} | {c.get('heat') if c.get('heat') is not None else '-'} | {'sim' if c.get('heuristic') else '-'} | {c['verdict']} | {m.get('dur', m['end'] - m['start']):.0f}s | {r.get('score', '-')} | "
                 f"{', '.join(x['code'] for x in c['risks']) or '-'} | {m['hook'][:60]} |")
    for c in data["candidates"]:
        m, r = c["moment"], c.get("retention") or {}
        L += ["", f"## {c['id']}: {c['verdict'].upper()} ({c['votes']}/{N} votos; {m['start']:.0f}–{m['end']:.0f} s do episódio)",
              f"- texto de tela: {' / '.join(m.get('overlay') or []) or '-'} | título: {m.get('title', '-')}",
              f"- retenção {r.get('score', '-')} {r.get('components', {})} | bônus de duração {'aplicado' if r.get('dur_bonus_aplicado') else 'NÃO aplicado'} ({r.get('dur_bonus', 0)}) | {r.get('detail', {})}",
              f"- árbitro: {c['justification']}"]
        hk = (m.get("flags") or {}).get("gancho") or {}
        if hk.get("aviso"):
            L.append(f"- AVISO de gancho: {hk['aviso']}")
        if c["adjust"]:
            L.append(f"- ajuste pedido: {c['adjust']}")
        if c.get("adjust_struct"):
            L.append(f"- ajuste estruturado (a fase fit aplica): {c['adjust_struct']}")
        pg = c.get("pregate") or {}
        L += [f"- pré-portão consertou `{a['achado']}`: {a['acao']}" for a in pg.get("acoes", [])]
        if c.get("falha_objetiva"):
            L.append(f"- FALHA OBJETIVA: {c['falha_objetiva']}")
        L += [f"- risco `{x['code']}` ({x.get('source', '?')}): {x['detail']}" for x in c["risks"]]
        L += ["", "```"] + script_lines(idx, m, with_time=True, tags=evidence.tags(idx, ctx.c, ctx.episode)) + ["```"]
    L += ["", "## Como aprovar", "`clippia swarm-approve critic` aprova todos com veredito aprovado/ajustar;",
          "`... swarm-approve critic --ids k001,k004` aprova exatamente esses (inclusive um rejeitado, se você discordar). Depois: `swarm-run`."]
    return "\n".join(L) + "\n"
