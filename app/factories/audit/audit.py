"""Núcleo puro da auditoria de erros (zero disco, zero modelo, zero rede).

Contrato `errors/1`: uma lista de achados com `origem` (preflight | clipscore | spec), nível
(ERRO | AVISO), código, tempo, mensagem e ação corretiva; um resumo; e `feedback` para o `find`
(heurística): ERRO objetivo bloqueia os IDs/trechos, AVISO só desconta pontos. Quem decide continua
sendo o humano no portão — a auditoria nunca renderiza, nunca aprova e nunca escolhe o momento.
"""
from __future__ import annotations

import re
from typing import Any, Sequence

from core.hashing import sha1_json

SCHEMA = "errors/1"
VERSION = "1"

RE_FINDING = re.compile(r"^- \*\*(ERRO|AVISO)\*\* `([^`]+)` \(([-\d.]+)s\): (.*)$", re.M)


def finding(nivel: str, codigo: str, msg: str, *, origem: str, t: float = 0.0,
            acao: str = "", **extra: Any) -> dict[str, Any]:
    f = {"nivel": "ERRO" if nivel == "ERRO" else "AVISO", "codigo": codigo, "t": round(float(t), 3),
         "msg": msg, "origem": origem, "acao": acao}
    f.update(extra)
    return f


def parse_preflight(text: str) -> list[dict[str, Any]]:
    """Lê os achados do `preflight.md` gerado por `render/clip --preflight-only`.

    Formato estável (edit.preflight.to_markdown): `- **AVISO** `codigo` (0.0s): msg`.
    """
    out = []
    for m in RE_FINDING.finditer(text or ""):
        out.append(finding(m.group(1), m.group(2), m.group(4).strip(), origem="preflight", t=float(m.group(3))))
    return out


def score_findings(score: dict[str, Any]) -> list[dict[str, Any]]:
    """Converte as metas fora do alvo do `clipscore/1` em achados de origem `clipscore`."""
    out = []
    for x in score.get("resultado", []):
        if x.get("status") == "ok":
            continue
        out.append(finding("ERRO" if x.get("status") == "erro" else "AVISO", str(x.get("metrica", "metrica")),
                           f"{x.get('metrica')} = {x.get('valor')} (meta {x.get('meta')})",
                           origem="clipscore", acao="ajustar o corte/ritmo antes de renderizar de novo"))
    return out


def _seg_dur(spec: dict[str, Any]) -> float:
    return round(sum(float(b) - float(a) for a, b in spec.get("segments", [])), 3)


def _mentioned(text: str, subjects: Sequence[str]) -> bool:
    low = text.lower()
    return any(str(s).strip().lower() in low for s in subjects if str(s).strip())


def audit_spec(spec: dict[str, Any], recipe: dict[str, Any], *, expected_recipe: str = "",
               subjects: Sequence[str] = (), hashtags: Sequence[str] = (),
               fontes: Sequence[str] = (), post_text: str = "") -> list[dict[str, Any]]:
    """Auditoria determinística do spec/receita contra as regras da campanha e o contrato `clip/1`."""
    out: list[dict[str, Any]] = []
    name = str(recipe.get("name", ""))
    if spec.get("schema") != "clip/1":
        out.append(finding("ERRO", "clip_schema", f"spec com schema {spec.get('schema')!r}, esperado 'clip/1'",
                           origem="spec", acao="gerar o clip.json com clippia clip"))
    if recipe.get("schema") != "recipe/1":
        out.append(finding("ERRO", "receita_schema", f"receita com schema {recipe.get('schema')!r}, esperado 'recipe/1'", origem="spec"))
    if expected_recipe and name != expected_recipe:
        out.append(finding("ERRO", "receita_divergente", f"receita usada {name!r} != esperada {expected_recipe!r}",
                           origem="spec", acao=f"renderizar/reconstruir o spec com --recipe {expected_recipe}"))
    if fontes and spec.get("source") and str(spec["source"]) not in set(fontes):
        out.append(finding("ERRO", "fonte_fora_da_campanha",
                           f"source {spec['source']!r} não é uma das fontes declaradas em campanha.json: {list(fontes)}",
                           origem="spec", acao="usar um VOD da campanha (REGRAS.md) e congelar o offset no episódio"))

    segs = spec.get("segments") or []
    dur = _seg_dur(spec)
    cr = recipe.get("cut_rules") or {}
    if dur and cr.get("min_total_s") and not (cr["min_total_s"] <= dur <= cr["max_total_s"]):
        out.append(finding("AVISO", "duracao_fora_da_receita",
                           f"{dur:.1f}s fora de [{cr['min_total_s']}, {cr['max_total_s']}]s da receita {name}", origem="spec"))
    if (len(segs) >= 4 or dur >= 40.0) and not spec.get("phases"):
        out.append(finding("ERRO", "fases_obrigatorias",
                           f"{len(segs)} trecho(s) / {dur:.1f}s sem `phases` no clip.json",
                           origem="spec", acao="declarar hook/setup/tension/payoff ou encurtar o corte"))
    elif not spec.get("phases"):
        out.append(finding("AVISO", "sem_fases", "clip.json sem phases: checagem narrativa só heurística", origem="spec"))

    hook = spec.get("hook")
    if not isinstance(hook, list):
        out.append(finding("ERRO", "hook_tipo_invalido",
                           f"`hook` é {type(hook).__name__}, não lista: o pré-voo lê cada caractere como texto de tela ({list(str(hook))[:8]})",
                           origem="spec", acao='usar "hook": ["LINHA 1", "LINHA 2"] em inglês'))
        hook_txt = str(hook or "")
    else:
        hook_txt = " ".join(str(x) for x in hook)
        if len(hook) != 2:
            out.append(finding("AVISO", "hook_linhas", f"hook com {len(hook)} linha(s); o padrão é 2", origem="spec"))
        longas = [x for x in hook if isinstance(x, str) and len(x) > 24]
        if longas:
            out.append(finding("AVISO", "hook_linha_longa", f"linha(s) acima de 24 caracteres: {longas}", origem="spec"))
    if subjects and not _mentioned(hook_txt, subjects):
        out.append(finding("ERRO", "overlay_sem_sujeito",
                           f"texto de tela {hook_txt[:60]!r} não cita nenhum de {list(subjects)} (REGRAS.md, item 6)",
                           origem="spec", acao="nomear Emiru/ExtraEmily no overlay"))
    if not spec.get("cta_question"):
        out.append(finding("AVISO", "sem_cta", "sem cta_question no clip.json: o post sai sem pergunta de comentário", origem="spec"))

    bs = {str(x).lstrip("#").lower() for x in (recipe.get("post") or {}).get("base_tags", [])}
    missing = [h for h in hashtags if str(h).lstrip("#").lower() not in bs]
    if missing:
        out.append(finding("ERRO", "hashtags_da_receita",
                           f"receita {name!r} não traz as hashtags obrigatórias {missing} (base_tags={sorted(bs)})",
                           origem="spec", acao="usar a receita da campanha ou `CampaignPolicy.hashtags_base`"))
    if post_text:
        falta = [h for h in hashtags if f"#{str(h).lstrip('#').lower()}" not in post_text.lower()]
        if falta:
            out.append(finding("ERRO", "hashtags_no_post", f"post.md sem {falta}", origem="spec"))
        if subjects and not _mentioned(post_text, subjects):
            out.append(finding("ERRO", "nome_no_post", "post.md não cita nenhum dos nomes obrigatórios", origem="spec"))

    ly = recipe.get("layout") or {}
    if ly.get("type") == "split":
        fotos = list(spec.get("split_auto") or [])
        genericas = [p for p in fotos if p.get("person") == "generica" or p.get("why") == "fallback"]
        if ly.get("auto_photos") and genericas:
            out.append(finding("ERRO", "foto_generica_receita",
                               f"{len(genericas)} foto(s) genérica(s) de boxe da receita {name!r} (fallback_q={ly.get('fallback_q')})",
                               origem="spec", acao=f"usar a receita da campanha ({expected_recipe or 'gaming/split-uefn'}) com auto_photos=false e fotos de gameplay"))
        if not ly.get("auto_photos") and not spec.get("split_images") and not fotos:
            out.append(finding("ERRO", "split_sem_plano_fotos",
                               f"receita {name!r} tem auto_photos=false e o spec não traz split_images/split_auto",
                               origem="spec", acao="gerar fotos de gameplay e gravar split_images/split_auto no clip.json"))
        max_hold = float(ly.get("max_hold_s") or 8.0)
        for p in fotos:
            if float(p.get("end", 0)) - float(p.get("start", 0)) > max_hold:
                out.append(finding("AVISO", "foto_parada_demais_spec",
                                   f"foto {p.get('person')} fica {float(p['end']) - float(p['start']):.0f}s (> {max_hold:g}s)", origem="spec"))

    if spec.get("aprovado") is False:
        out.append(finding("AVISO", "portao_humano_pendente", "clip.json com aprovado=false: portão humano ainda não passou", origem="spec"))
    return out


def build_report(*, campaign: str, clip: str, episode: str, spec_path: str, recipe_path: str,
                 preflight_path: str, score_path: str, spec: dict[str, Any], recipe: dict[str, Any],
                 preflight_text: str = "", score: dict[str, Any] | None = None,
                 expected_recipe: str = "", subjects: Sequence[str] = (), hashtags: Sequence[str] = (),
                 fontes: Sequence[str] = (), post_text: str = "") -> dict[str, Any]:
    """Junta as três origens e devolve um `errors/1` completo (inclusive o feedback para o `find`)."""
    achados = parse_preflight(preflight_text) + score_findings(score or {}) + audit_spec(
        spec, recipe, expected_recipe=expected_recipe, subjects=subjects, hashtags=hashtags,
        fontes=fontes, post_text=post_text)
    vistos: set[tuple[Any, ...]] = set()
    unicos = []
    for f in achados:
        key = (f["nivel"], f["codigo"], f["t"], f["origem"], f["msg"])
        if key not in vistos:
            vistos.add(key)
            unicos.append(f)
    erros = [f for f in unicos if f["nivel"] == "ERRO"]
    uids = [str(spec[k]) for k in ("u_start", "u_end") if spec.get(k)]
    bloqueio = bool(erros)
    feedback = {
        "bloqueio": bloqueio,
        "bloquear_uids": uids if bloqueio else [],
        "bloquear_trechos": [list(map(float, s)) for s in spec.get("segments", [])] if bloqueio else [],
        "penalizar_codigos": sorted({f["codigo"] for f in unicos}),
        "clip": clip, "episode": episode,
    }
    report = {
        "schema": SCHEMA, "versao": VERSION, "campaign": campaign, "clip": clip, "episode": episode,
        "spec": spec_path, "recipe": recipe_path, "receita_usada": recipe.get("name", ""),
        "receita_esperada": expected_recipe,
        "fontes_leram": {"preflight": preflight_path, "score": score_path, "spec": spec_path, "recipe": recipe_path},
        "achados": unicos,
        "resumo": {"erros": len(erros), "avisos": len(unicos) - len(erros),
                   "por_origem": {o: sum(1 for f in unicos if f["origem"] == o) for o in ("preflight", "clipscore", "spec")},
                   "fora_da_meta": [{"metrica": x.get("metrica"), "valor": x.get("valor"), "meta": x.get("meta")}
                                    for x in (score or {}).get("resultado", []) if x.get("status") != "ok"]},
        "feedback": feedback,
    }
    report["sha1"] = sha1_json(report)
    return report


def to_markdown(r: dict[str, Any]) -> str:
    linhas = [f"# Auditoria de erros · {r['clip']} · {r['campaign']}", "",
              f"Spec: `{r['spec']}` · receita: `{r['receita_usada']}`" + (f" (esperada: `{r['receita_esperada']}`)" if r.get("receita_esperada") else ""),
              f"ERROs: {r['resumo']['erros']} · AVISOs: {r['resumo']['avisos']} · " +
              " · ".join(f"{k}={v}" for k, v in r["resumo"]["por_origem"].items()), "",
              "## Achados", ""]
    for f in r["achados"]:
        linhas.append(f"- **{f['nivel']}** `{f['codigo']}` ({f['origem']}, {f['t']:.1f}s): {f['msg']}")
        if f.get("acao"):
            linhas.append(f"  - ação: {f['acao']}")
    linhas += ["", "## Feedback para a seleção (determinístico)", "",
               f"- bloqueio: {r['feedback']['bloqueio']}",
               f"- uids: {r['feedback']['bloquear_uids']}",
               f"- trechos: {r['feedback']['bloquear_trechos']}",
               f"- códigos penalizados: {r['feedback']['penalizar_codigos']}",
               "", "O portão humano continua soberano: isto é diagnóstico, não aprovação."]
    return "\n".join(linhas) + "\n"
