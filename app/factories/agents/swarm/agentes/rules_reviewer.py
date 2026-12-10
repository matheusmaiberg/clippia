"""Agente rules_reviewer v1: REVISÃO DE REGRAS do pacote de postagem + roteiro (uma requisição para todos os candidatos; capacidade `rules_review`).
Devolve achados nos códigos do pré-voo (referente ambíguo, imagem negativa, marca, patrocínio, pronome sem referente, contexto faltando...) que se SOMAM aos
achados que o código já mediu (riscos de código do critic + ERROS/AVISOS do pré-voo do rascunho).
REGRA DURA (no código, não no prompt): o revisor só pode AGRAVAR/ACRESCENTAR. Os achados do código entram primeiro, com fonte `codigo`, e NUNCA saem da lista,
qualquer que seja a resposta da IA; `tem_erro_de_codigo` vem só do código (ERRO de pré-voo/risco de código). Achado da IA nunca vira ERRO sozinho: pede revisão humana.
Saída (rules_review/1): por candidato, achados_codigo, achados_ia, veredito (bloqueado | revisar | limpo) e a prova da regra dura (`regra_dura`).
"""
from __future__ import annotations

from pathlib import Path

from . import episode_map
from .common import RISK_CODES, Ctx, script_lines

VERSION = "1"
PROMPTS = ["rules_reviewer"]


def code_findings(cand: dict, pk: dict, compliance: dict | None = None, idx=None, c=None) -> list[dict]:
    """O que o código já mediu: riscos de código do critic + ERRO/AVISO do pré-voo do rascunho (se houver) + descartes por regra no pacote + compliance_check do momento.
    Também valida se corte estendido (≥4 trechos e ≥40s) tem `phases` obrigatório."""
    out = [{"code": r["code"], "detail": r["detail"], "where": "roteiro", "source": "codigo", "nivel": "ANOTACAO",
            "uid": r.get("uid")} for r in cand.get("risks", []) if r.get("source") == "codigo"]
    dr = (pk.get("draft") or {}).get("preflight") or {}
    for nivel, key in (("ERRO", "erros"), ("AVISO", "avisos")):
        for line in dr.get(key, []):
            code = line.split("[", 1)[1].split("]", 1)[0] if "[" in line else "outro"
            out.append({"code": code, "detail": line[:240], "where": "preflight", "source": "codigo", "nivel": nivel})
    for d in pk.get("descartes", []):
        if any(k in d["motivo"] for k in ("marca", "IA", "japon", "literal")):
            out.append({"code": "marca_no_texto" if "marca" in d["motivo"] else "outro", "detail": f"pacote: {d['campo']} descartado: {d['motivo'][:160]}", "where": d["campo"],
                        "source": "codigo", "nivel": "AVISO"})
    # Incluir achados do compliance_check do momento
    if compliance:
        for nivel, key in (("ERRO", "erros"), ("AVISO", "avisos")):
            for f in compliance.get(key, []):
                out.append({"code": f["code"], "detail": f["msg"], "where": "compliance_check", "source": "codigo", "nivel": nivel})
    
    # Validar phases obrigatório para cortes estendidos (≥4 trechos e ≥40s)
    m = cand.get("moment", {})
    if m.get("parts") and idx:
        # Conta trechos (segmentos) e duração
        from core.contracts import part_indices, parts_duration
        segs_count = len(m["parts"])
        dur = parts_duration(idx, m["parts"])
        if segs_count >= 4 and dur >= 40.0:
            # Verifica se o rascunho tem phases (o spec pode estar gravado relativo à campanha)
            dr_spec = (pk.get("draft") or {}).get("spec")
            has_phases, legivel = False, True
            if dr_spec:
                try:
                    from core.atomicio import read_json
                    if isinstance(dr_spec, str):
                        p = c.resolve_rel(dr_spec) if c is not None else Path(dr_spec)
                        spec = read_json(p)
                    else:
                        spec = dr_spec
                    has_phases = bool(spec.get("phases"))
                except Exception as e:
                    legivel = False
                    from core import log as clog
                    clog.warn("rules_reviewer: spec do rascunho ilegível", path=str(dr_spec)[:160], erro=type(e).__name__)
                    out.append({"code": "spec_ilegivel", "detail": f"não consegui ler o spec do rascunho ({type(e).__name__}); 'fases_obrigatorias' não pôde ser checado",
                                "where": "phases", "source": "codigo", "nivel": "AVISO"})
            if legivel and not has_phases:
                out.append({"code": "fases_obrigatorias", "detail": f"corte estendido ({segs_count} trechos, {dur:.0f}s) sem 'phases' no clip.json: declare hook/setup/tension/[twist]/payoff em segundos do clipe final", "where": "phases", "source": "codigo", "nivel": "ERRO"})
    return out


def merge(code: list[dict], ia: list[dict]) -> tuple[list[dict], dict]:
    """Regra dura: união com os achados de código SEMPRE presentes e intactos; a IA só acrescenta. -> (lista final, prova)."""
    final = [dict(x) for x in code]
    seen = {(x["code"], x["where"], x.get("uid")) for x in final}
    added = 0
    for f in ia:
        key = (f["code"], f["where"], f.get("uid"))
        if key in seen:
            continue                                   # repetiu o de código: não duplica nem rebaixa
        seen.add(key)
        final.append(f)
        added += 1
    keep = all(x in final for x in code) and sum(f["source"] == "codigo" for f in final) == len(code)
    return final, {"achados_codigo": len(code), "achados_ia_acrescentados": added, "codigo_preservado": keep}


def _clean_ia(raw) -> list[dict]:
    out = []
    for f in raw if isinstance(raw, list) else []:
        if isinstance(f, dict) and str(f.get("detail", "")).strip():
            code = f.get("code") if f.get("code") in RISK_CODES else "outro"
            out.append({"code": code, "detail": str(f["detail"])[:300], "where": str(f.get("where", ""))[:30] or "roteiro", "source": "ia", "nivel": "REVISAR"})
    return out


def _validate(ids):
    def v(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("reviews"), list):
            return "campo 'reviews' ausente"
        miss = [i for i in ids if i not in {x.get("id") for x in d["reviews"] if isinstance(x, dict)}]
        return f"faltam revisões para {miss}" if miss else None
    return v


def block(ctx: Ctx, cand: dict, pk: dict, code: list[dict]) -> str:
    m = cand["moment"]
    cf = [f"{x['nivel']} {x['code']} ({x['where']}): {x['detail'][:140]}" for x in code] or ["nenhum"]
    return "\n".join([f"## {cand['id']} | duração {m.get('dur', 0):.0f}s", "achados do código (inegociáveis): " + " | ".join(cf),
                      f"títulos: {pk['titles']}", f"descrição: {pk['description']}", f"tags: {pk['tags']}", f"cta_question: {pk['cta_question']}", f"hook_text (tela): {pk['hook_text']}",
                      "cartões: " + (str([(c['kind'], c.get('eyebrow'), c.get('title', c.get('to'))) for c in pk['cards']]) or "-"),
                      "interlúdios: " + (str([(i['type'], i['params']) for i in pk['interludes']]) or "-"), "ROTEIRO (ordem de reprodução):"] + [f"  {s}" for s in script_lines(ctx.idx, m)])


def run(ctx: Ctx) -> dict:
    crt, fitd = ctx.inputs["creator"], ctx.inputs["fit"]
    
    # Carregar resultados do compliance_check
    compliance_data = ctx.inputs.get("compliance_check", {})
    compliance_by_id = {c["id"]: c for c in compliance_data.get("candidates", [])}
    
    byid = {c["id"]: c for c in fitd["candidates"]}
    pks = [p for p in crt["packages"] if p["completo"] and p["id"] in byid]
    if not pks:
        return {"schema": "rules_review/1", "provisional": crt["provisional"], "reviews": [], "n_ia": 0}
    codes = {p["id"]: code_findings(byid[p["id"]], p, compliance_by_id.get(p["id"]), ctx.idx, ctx.c) for p in pks}
    ids = [p["id"] for p in pks]
    user = episode_map.brief(ctx.inputs["episode_map"]) + "\n# Candidatos com pacote\n\n" + "\n\n".join(block(ctx, byid[p["id"]], p, codes[p["id"]]) for p in pks) + "\n"
    res = ctx.ask("rules_review", "rules_reviewer", user, _validate(ids), task="revisao_de_regras")
    raw = {x["id"]: x for x in res.data["reviews"] if isinstance(x, dict) and x.get("id") in ids}
    out = []
    for p in pks:
        rv = raw.get(p["id"], {})
        ia = _clean_ia(rv.get("findings"))
        final, proof = merge(codes[p["id"]], ia)
        bloq = any(f["source"] == "codigo" and f["nivel"] == "ERRO" for f in final)
        ver = "bloqueado" if bloq else ("revisar" if any(f["source"] == "ia" for f in final) else "limpo")
        out.append({"id": p["id"], "veredito": ver, "tem_erro_de_codigo": bloq, "achados": final, "n_codigo": proof["achados_codigo"], "n_ia": proof["achados_ia_acrescentados"],
                    "regra_dura": proof, "nota": str(rv.get("note", ""))[:300]})
    return {"schema": "rules_review/1", "provisional": crt["provisional"], "model": res.model, "reviews": out,
            "regra_dura": {"codigo_preservado_em_todos": all(o["regra_dura"]["codigo_preservado"] for o in out), "achados_ia_total": sum(o["n_ia"] for o in out)}}
