"""Agente nota: UMA rodada de nota por espectador frio sobre os momentos do pool, SEM veredito, sem árbitro, sem portão. RF10a: o modelo devolve os EIXOS absolutos `{id, hook/emocao/payoff 0-10, entrega_a_resolucao, motivo <= 140, riscos[]}` por momento e o CÓDIGO deriva a nota (média dos 3 eixos completos; eixos parciais -> fallback `nota_viral` legada quando presente — replay/golden). Sem os 3 eixos e sem legada válida, o review não presta (item descartado).
(lotes de `dimensionamento.lote_nota` (10; teto global `max_momentos_prompt`), `concorrencia` em paralelo; `critic_cold_viewer`); o código mede e ordena: nota desc, nulos no fim, empate por `params.nota.desempate`. Lote que falha (parse/reparo; `BudgetExceeded` sobe) é re-perguntado UMA vez como 2 sub-lotes pela metade, em paralelo; sub-lote que falha de novo -> `nota: null` + `sem_nota_ia` + `lotes_falhos`
(o momento continua na lista). Riscos de código entram sempre (fonte `codigo`). Nada é removido ou bloqueado: o usuário escolhe os ids em `documentos/moments.md`. Saída `nota/1`.
"""
from __future__ import annotations

from core import compliance
from core.viewer_promise import extract_contract_fields

from .. import dimensionamento
from . import episode_map, evidence, medidas
from .common import RISK_CODES, Ctx, played, script_lines

VERSION = "6"   # RF10a: prompt nota_v5 (eixos absolutos sem cota por lote) + média no código
PROMPTS = ["nota", "dur_rule"]
SCHEMA = "nota/1"
PREFLIGHT_CODES = ("pronome_sem_referente", "referente_ambiguo", "patrocinio")


def _lore_dep(v) -> int | None:
    """`lore_dep` da nota (0|1|2), tolerante como o resto do parsing: int puro ou inteiro via texto; bool/None/fora de 0–2 = None = não avaliado (ausente nunca vira 0). Sem teto/gate automático nesta rodada."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v if 0 <= v <= 2 else None
    if isinstance(v, float):
        return int(v) if v == int(v) and 0 <= v <= 2 else None
    if isinstance(v, str):
        try:
            n = int(v.strip())
        except ValueError:
            return None
        return n if 0 <= n <= 2 else None
    return None


EIXOS = ("hook", "emocao", "payoff")   # RF10a: eixos absolutos do prompt nota_v5


def _eixo(v) -> float | None:
    """Um eixo da nota (0–10), tolerante como `_lore_dep`: número ou texto numérico; bool/None/fora de 0–10/NaN = None (ausente nunca vira 0)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
    elif isinstance(v, str):
        try:
            f = float(v.strip())
        except ValueError:
            return None
    else:
        return None
    return f if 0 <= f <= 10 else None


def _nota_eixos(rv) -> dict:
    """Eixos do review: SÓ o conjunto completo (hook+emocao+payoff válidos) é persistível (I1 do vigia RF10a —
    parcial+legada criaria duas verdades; parcial sem legada nem chega aqui, é descartado na validação).
    `entrega_a_resolucao` (bool de verdade; string/1 descartados) viaja junto quando presente."""
    if not isinstance(rv, dict):
        return {}
    out = {}
    for k in EIXOS:
        e = _eixo(rv.get(k))
        if e is None:
            return {}
        out[k] = e
    if isinstance(rv.get("entrega_a_resolucao"), bool):
        out["entrega_a_resolucao"] = rv["entrega_a_resolucao"]
    return out


def _nota_final(rv) -> float | None:
    """Nota do review: RF10a — média dos 3 eixos completos (o código agrega, o modelo não dá nota final);
    eixos incompletos -> `nota_viral` legada válida (replay/golden); sem nenhum dos dois = None (não presta)."""
    if not isinstance(rv, dict):
        return None
    ex = _nota_eixos(rv)
    if len(ex) >= len(EIXOS):   # conjunto completo (dict de _nota_eixos só volta cheio)
        return round(sum(ex[k] for k in EIXOS) / 3, 2)
    n = rv.get("nota_viral")
    if not isinstance(n, bool) and isinstance(n, (int, float)) and 0 <= float(n) <= 10:
        return round(float(n), 2)
    return None


def _risks(raw) -> list[dict]:
    out = []
    for r in raw if isinstance(raw, list) else []:
        if isinstance(r, dict):
            code = r.get("code") if r.get("code") in RISK_CODES else "outro"
            out.append({"code": code, "detail": str(r.get("detail", ""))[:300]})
    return out


def preflight_risks(idx, m: dict, policy=None) -> list[dict]:
    """Mesmas regras do pré-voo (`edit/preflight.findings`) sobre o roteiro tocado: pronome sem dono, referente ambíguo, patrocínio.
    `policy` (CampaignPolicy): os nomes de `falantes` contam como pessoa nomeada, igual ao pré-voo/render. Falha = marcador `preflight_nao_medida` (L3: nunca inventa achado, nunca finge ausência — sem medição ≠ sem problema)."""
    try:
        from core.findings import from_preflight_dict, to_swarm_risk
        from factories.edit.api import people, preflight
        t, script = 0.0, []
        for k in played(idx, m):
            u = idx.units[k]
            script.append({"t": round(t, 1), "speaker": "?", "text": u.text, "words": []})
            t += u.dur
        fs = preflight.findings(script, list(m.get("overlay") or []), people.load_registry(), policy=policy)
        seen, out = set(), []
        for f in fs:
            if f["codigo"] in PREFLIGHT_CODES and f["nivel"] == "ERRO" and f["codigo"] not in seen:
                seen.add(f["codigo"])
                out.append(to_swarm_risk(from_preflight_dict(f, domain="preflight")))
        return out
    except Exception as e:
        return [{"code": "preflight_nao_medida",
                 "detail": f"pré-voo não medido ({type(e).__name__}: {str(e)[:200]}) — ausência de achado aqui não é ausência de problema",
                 "source": "codigo"}]


def code_risks(m: dict, idx=None, policy=None) -> list[dict]:
    """Riscos que o código detecta sozinho: IA/japonês/marca escrita na tela (compliance) + pronome/referente/patrocínio no roteiro (pré-voo)."""
    from core.findings import from_preflight_dict, to_swarm_risk
    f = {"overlay": " / ".join(m.get("overlay") or []), "title": m.get("title", "")}
    out = [to_swarm_risk(from_preflight_dict(x, domain="compliance")) for x in compliance.text_findings(f, {"overlay"})]
    return out + (preflight_risks(idx, m, policy=policy) if idx is not None else [])


PREGATE_CODE = {"pronome_sem_dono": "pronome_sem_referente", "abertura_host_cta": "abertura_host_cta", "patrocinio": "patrocinio"}


def pregate_risks(c: dict) -> list[dict]:
    """Anotações que o pré-portão não conseguiu consertar -> riscos (fonte codigo; com a unidade e a correção sugerida). Nunca veto."""
    out = []
    for a in (c.get("pregate") or {}).get("anotacoes", []):
        code = PREGATE_CODE.get(a["code"], a["code"] if a["code"] in RISK_CODES else "outro")
        out.append({"code": code, "detail": f"{a['detalhe']} | unidade {a.get('uid') or '-'} | correção sugerida: {a.get('correcao_sugerida', '-')}", "source": "codigo"})
    return out


def candidate_text(ctx: Ctx, c: dict) -> str:
    """Prompt cego (emenda RF7): só conteúdo factual do moment — id, duração, hook, texto de
    tela, título, contexto que falta declarado pela ficha, ações/anotações do pregate, contexto
    anterior e roteiro com tags. Scores de código NÃO entram (retention/heat/ritmo/medidas):
    o critic ancorava neles — caso controlado m540 (momento idêntico, nota 7,0→3,0 só com o
    rótulo loop=0 no prompt). Medidas seguem computadas (medidas.json/coluna/desempate)."""
    m, idx = c["moment"], ctx.idx
    _dur = m.get("dur")
    _dur = float(_dur) if isinstance(_dur, (int, float)) and not isinstance(_dur, bool) else float(m["end"] - m["start"])
    L = [f"## {c['id']}", f"duração {_dur:.0f}s",
         f"hook: «{m['hook']}»", f"texto de tela: {' / '.join(m.get('overlay') or []) or '-'}"]
    if m.get("title"):                                          # RF8: título do momento quando existir — nunca inventar
        L.append(f"título: {m['title']}")
    _cm = m.get("context_missing")                              # RF3: o que a ficha diz que falta ao espectador frio (só quando a ficha declarou)
    if _cm:
        L.append(f"contexto que falta (ficha): {_cm}")
    pg = c.get("pregate") or {}
    if pg.get("acoes"):
        L.append("o pré-portão de código JÁ consertou: " + "; ".join(f"{a['achado']}: {a['acao']}" for a in pg["acoes"]))
    if pg.get("anotacoes"):
        L.append("anotações do pré-portão (sem conserto automático; são INFORMAÇÃO): " + "; ".join(f"{a['code']}" + (f" em {a['uid']}" if a.get("uid") else "") + f" ({a['detalhe'][:80]})" for a in pg["anotacoes"]))
    i = idx.pos[m["u_start"]]
    L.append("contexto ANTERIOR à história (o espectador NÃO ouve):")
    L += [f"  [{u.uid}] {u.text}" for u in idx.units[max(i - 3, 0):i]]
    L += ["ROTEIRO (ordem de reprodução):"] + [f"  {s}" for s in script_lines(idx, m, tags=evidence.tags_cegas(idx, ctx.c, ctx.episode))]   # RF7: sem calor/pausa no critic
    return "\n".join(L)


def _review_valido(x) -> bool:
    """Um review presta se é objeto com nota derivável: 3 eixos completos (RF10a) OU `nota_viral` legada número (não bool) de 0 a 10 — item a item."""
    return isinstance(x, dict) and _nota_final(x) is not None


def _validate_reviews(d) -> str | None:
    """Validação frouxa item a item (padrão episode_map): basta >= 1 review válido — os inválidos são descartados na
    extração e os seus momentos seguem `sem_nota_ia`, em vez de o lote inteiro queimar reparo/cadeia por um item só.
    Sem nenhum válido, o reparo guiado do cliente tenta de novo como antes."""
    if not isinstance(d, dict) or not isinstance(d.get("reviews"), list) or not d["reviews"]:
        return "campo 'reviews' (lista não vazia) ausente"
    if not any(_review_valido(x) for x in d["reviews"]):
        return "nenhum review válido {id, hook/emocao/payoff 0-10 ou nota_viral 0-10, motivo, riscos}"
    return None


def _chunks(xs: list, n: int) -> list[list]:
    return [xs[i:i + n] for i in range(0, len(xs), max(n, 1))]


def _gate_reserva(c: dict) -> bool:
    """Reserva quando o gate reprova ou não foi avaliado (sem gate = não promovido)."""
    gate = ((c.get("viewer_promise") or {}).get("gate") or {})
    if not gate:
        return True
    return gate.get("status") != "pass"


def _duracao_fora(c: dict) -> bool:
    """True quando o candidato tem o risco `duracao_fora` (informativo: fora da banda da campanha)."""
    for r in c.get("risks") or []:
        if r == "duracao_fora" or (isinstance(r, dict) and r.get("code") == "duracao_fora"):
            return True
    for r in c.get("code_risks") or []:
        if r == "duracao_fora" or (isinstance(r, dict) and r.get("code") == "duracao_fora"):
            return True
    return False


def ordenar(cands: list[dict], desempate: list[str] | None = None) -> list[dict]:
    """lote (gate pass) antes de reserva; camada `duracao_fora` (dentro da banda antes, fora depois — sem remover nem mudar a nota); depois nota desc, nulos no fim; empate pelas chaves de `desempate` (retention, loop, reacao, heat), desc; id estável."""
    desempate = desempate or ["retention", "heat"]

    def val(c: dict, k: str) -> float:
        if k == "retention":
            return float((c.get("retention") or {}).get("score") or 0.0)
        if k == "loop":                                           # RF6: score da medida (0/0,5/1); sem medida = 0 (ordem de sempre)
            v = ((c.get("medidas") or {}).get("loop") or {}).get("score")
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0
        if k == "reacao":                                         # RF4: reusa o sinal do pool (sinais.excitacao_max); sem sinais = 0, ordem idêntica
            v = ((c.get("sinais") or {}).get("excitacao_max") if isinstance(c.get("sinais"), dict) else None)
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0
        v = c.get(k)
        return float(v) if isinstance(v, (int, float)) else 0.0

    return sorted(cands, key=lambda c: (_gate_reserva(c), _duracao_fora(c), c.get("nota") is None, -(c.get("nota") or 0.0), *[-val(c, k) for k in desempate], str(c["id"])))


def _check_budget(ctx: Ctx, n: int) -> None:
    budget = getattr(getattr(ctx, "client", None), "budget", None)
    if budget is None or not n or not hasattr(budget, "restantes"):
        return
    restam = budget.restantes()
    if n > restam:
        raise SystemExit(f"orçamento insuficiente para a nota: previstas {n} requisições, restam {restam}; use --session-limit")


def run(ctx: Ctx) -> dict:
    import time
    from concurrent.futures import ThreadPoolExecutor
    from core import log as clog
    from core.llm_budget import BudgetExceeded
    from core.policy import FilePolicy
    clog.step("iniciando nota")
    t0 = time.perf_counter()
    fin = ctx.inputs.get("pool")
    if fin is None:
        raise SystemExit("nota: fase pool não encontrada nas entradas")
    cands = list(fin.get("candidates") or [])
    dim = dimensionamento.of(ctx.params)
    med_doc = medidas.run(ctx)["_files"]["medidas.json"] if dim["medidas"] else None   # medidas dentro da nota (sem fase no grafo); []/nenhuma = sem medidas.json
    por_medida = (med_doc or {}).get("por_momento") or {}
    cands_prompt = [dict(c, medidas=por_medida[c["id"]]) if c["id"] in por_medida else c for c in cands]
    head = episode_map.brief(ctx.inputs["episode_map"]) + "\n" + evidence.LEGENDA + "\n"   # legenda completa (há calor/pausa nela) tolerável: o roteiro cego não carrega essas marcas
    pol = FilePolicy().load(ctx.c)                                        # falantes da campanha contam como pessoa nomeada
    cr_code = {c["id"]: list(c.get("code_risks") or code_risks(c["moment"], ctx.idx, policy=pol)) for c in cands}
    batches = _chunks(cands_prompt, dimensionamento.lote_nota(dim))
    _check_budget(ctx, len(batches))

    def _pedir(batch: list, task: str) -> tuple[dict, str | None]:
        """Uma pergunta de nota para `batch` -> (reviews válidos por id, modelo). Falha sobe para quem chama decidir
        (bisect na 1ª, registro na 2ª); `BudgetExceeded` sempre sobe. Item inválido é descartado aqui (validação frouxa).
        Resposta sem NENHUM válido dos ids do lote (ex.: só ids estranhos) é falha da chamada, nunca lote vazio em silêncio."""
        ids = [c["id"] for c in batch]
        res = ctx.ask("critic_cold_viewer", "nota", head + "\n# Momentos\n\n" + "\n\n".join(candidate_text(ctx, c) for c in batch) + "\n",
                      _validate_reviews, models=ctx.ranked("critic_cold_viewer"), task=task,
                      MEDIDAS="")   # RF7: prompt cego — medidas não ancoram o critic (seguem em medidas.json/desempate)
        reviews = {x["id"]: x for x in res.data["reviews"] if _review_valido(x) and x.get("id") in ids}
        if not reviews:
            raise ValueError(f"resposta sem nenhum review válido para os ids do lote {ids}")
        return reviews, res.model

    def lote(bi: int) -> tuple[dict, str | None, str | None]:
        try:
            rv, model = _pedir(batches[bi], f"nota_lote{bi + 1}")
            return rv, model, None
        except BudgetExceeded:
            raise
        except Exception as e:                                           # falha de parse/reparo: o bisect re-pergunta pela metade
            return {}, None, f"{type(e).__name__}: {str(e)[:240]}"

    def sub_lote(alvo: tuple[int, int, list]) -> tuple[dict, str | None, str | None]:
        bi, si, batch = alvo
        try:
            rv, model = _pedir(batch, f"nota_lote{bi + 1}_{si + 1}")
            return rv, model, None
        except BudgetExceeded:
            raise
        except Exception as e:
            return {}, None, f"{type(e).__name__}: {str(e)[:240]}"

    with ThreadPoolExecutor(max_workers=dim["concorrencia"]) as ex:
        resp = [f.result() for f in [clog.submit(ex, lote, bi) for bi in range(len(batches))]]
        subs_por_lote: dict[int, list[tuple[list, dict, str | None, str | None]]] = {}
        falhados = [bi for bi, (_, _, erro) in enumerate(resp) if erro]
        if falhados:                                                     # retry-bissect: 1 rodada só, cada lote falho vira 2 sub-lotes pela metade, em paralelo (mesmo executor/teto)
            alvos = [(bi, si, sb) for bi in falhados for si, sb in enumerate(_chunks(batches[bi], (len(batches[bi]) + 1) // 2))]
            sub_resp = [f.result() for f in [clog.submit(ex, sub_lote, alvo) for alvo in alvos]]
            for (bi, _, sb), (srv, smodel, serro) in zip(alvos, sub_resp):
                subs_por_lote.setdefault(bi, []).append((sb, srv, smodel, serro))
    reviews: dict[str, dict] = {}
    modelos: list[str] = []
    falhas: list[dict] = []
    for bi, (rv, model, erro) in enumerate(resp):
        if not erro:
            reviews.update(rv)
            if model and model not in modelos:
                modelos.append(model)
            continue
        for sb, srv, smodel, serro in subs_por_lote.get(bi, []):
            if serro:                                                    # sub-lote que falhou de novo: registrado como lote falho, seus momentos seguem sem nota
                falhas.append({"lote": bi + 1, "ids": [c["id"] for c in sb], "motivo": serro})
            else:
                reviews.update(srv)
                if smodel and smodel not in modelos:
                    modelos.append(smodel)
    out = []
    for c in cands:
        rv = reviews.get(c["id"])
        risks = [dict(r) for r in cr_code[c["id"]]]
        have = {r["code"] for r in risks}
        risks += [dict(r, source="modelo") for r in _risks((rv or {}).get("riscos")) if r["code"] not in have]
        nota = _nota_final(rv) if rv else None   # RF10a: média dos eixos (fallback legada); review sem nota derivável já foi descartado
        llm_contract = extract_contract_fields(rv) if isinstance(rv, dict) else {}
        moment = dict(c["moment"])
        vp = c.get("viewer_promise")
        if llm_contract:
            moment.update(llm_contract)
            from . import pool as _pool
            vp = _pool.viewer_promise(ctx.idx, moment, code_risks=cr_code[c["id"]])
        item = {k: c[k] for k in ("id", "origem", "ch_id", "ch_title", "moment", "dur", "trilha", "retention", "heat", "pregate", "variantes", "votes", "voters", "in_map", "heuristic", "sinais", "viewer_promise") if k in c}   # RF9: trilha viaja p/ o moments_md
        item["moment"] = moment
        if vp is not None:
            item["viewer_promise"] = vp
        item.update(nota=nota, motivo=str((rv or {}).get("motivo", ""))[:140], risks=risks, code_risks=[r["code"] for r in cr_code[c["id"]]],
                    sem_nota_ia=rv is None)
        _med = por_medida.get(c["id"])
        if _med:                                                # RF6: o score do loop desempata — viaja no item (o medidas.json sai via _files desta fase)
            item["medidas"] = _med
        ex = _nota_eixos(rv) if isinstance(rv, dict) else {}
        if ex:                                        # RF10a: conjunto completo viaja no item E no momento (moment['hook'] é texto — eixo mora em nota_eixos); parcial NÃO persiste (I1)
            item["nota_eixos"] = ex
            item["moment"]["nota_eixos"] = ex
        ld = _lore_dep((rv or {}).get("lore_dep")) if isinstance(rv, dict) else None
        if ld is not None:                                      # avaliado: preserva no item E no momento (moments.md lê o momento); ausente = NÃO presumir 0
            item["lore_dep"] = ld
            item["moment"]["lore_dep"] = ld
        out.append(item)
    out = ordenar(out, (ctx.params.get("nota") or {}).get("desempate"))
    for rank, c in enumerate(out, 1):
        c["rank"] = rank
    dt = time.perf_counter() - t0
    sem = sum(1 for c in out if c["sem_nota_ia"])
    status = "parcial" if falhas else "ok"
    if falhas:
        clog.warn(f"nota parcial: {len(falhas)} lote(s) sem resposta, {sem} momentos sem nota (continuam na lista)", janelas_falhas=len(falhas))
    clog.step(f"nota concluída: {len(out)} momentos, {len(out) - sem} com nota")
    clog.metric("phase_duration_s", round(dt, 3), phase="nota", momentos=len(out), sem_nota=sem)
    doc = {"schema": SCHEMA, "version": VERSION, "status": status, "model": modelos[0] if modelos else None, "models": modelos,
           "n_candidatos": len(out), "candidates": out, "lotes_falhos": falhas,
           "metrics": {"listados": len(out), "com_nota": len(out) - sem, "sem_nota_ia": sem, "lotes": len(batches), "janelas_falhas": len(falhas),
                       "removidos": len(cands) - len(out), "wall_s": round(dt, 3)}}
    if med_doc is not None:                                       # runner grava medidas.json junto do wrapper da nota
        doc["_files"] = {"medidas.json": med_doc}
    return doc
