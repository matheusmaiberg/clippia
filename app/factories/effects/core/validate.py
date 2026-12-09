"""Validação semântica de effect/1 (G6.2, G6.3, G6.4).

Aplica-se a efeitos com `ai_selectable: true` (camada de intenção, PRD §9).
Efeitos de infraestrutura (`ai_selectable: false` ou ausente) não são exigidos.

Códigos:
  fx_sem_semantica        ai_selectable=true sem bloco `semantics` completo (G6.2)
  fx_detector             triggers usa lista de termos ou tipo de detector inválido (G6.3)
  fx_semantica_divergente validação cruzada semantics x contrato não confere (G6.4)
  fx_param                parâmetro inválido (inclui x-enum-from) (G6.5)
"""
from __future__ import annotations

from typing import Any

# Tipos de detector válidos (PRD §9 / G6.3). Qualquer detector que começa com
# "lexicon:" é válido: o dado léxico mora em <campanha>/documentos/gatilhos.yaml,
# nunca no effect.json.
DETECTORES_VALIDOS = {
    "person_first_mention",
    "proper_noun_sequence",
    "visual_event",
    "emphasis_word",
    "audio_peak",
    "number_shock",
    "number_with_unit",
    "place_name",
    "quote_literal",
    "topic_shift",
}

COD_SEM_SEMANTICA = "fx_sem_semantica"
COD_DETECTOR = "fx_detector"
COD_DIVERGENTE = "fx_semantica_divergente"
COD_PARAM = "fx_param"


def _detector_valido(d: str) -> bool:
    return isinstance(d, str) and (d.startswith("lexicon:") or d in DETECTORES_VALIDOS)


def validar_x_enum_from(registry, pdef: dict, value: Any, param_name: str, eid: str) -> list[dict]:
    """Valida parâmetro com x-enum-from contra o registry.
    
    Suporta:
    - "registry:motion.*" -> valida contra efeitos motion.* no registry
    """
    findings: list[dict] = []
    x_enum_from = pdef.get("x-enum-from")
    if not x_enum_from:
        return findings
    
    if not isinstance(x_enum_from, str):
        findings.append({
            "nivel": "ERRO", "codigo": COD_PARAM, "campo": f"params.{param_name}.x-enum-from",
            "msg": f"{eid}: x-enum-from deve ser string, recebeu {type(x_enum_from).__name__}",
        })
        return findings
    
    if x_enum_from.startswith("registry:"):
        prefix = x_enum_from[len("registry:"):]  # ex.: "motion.*"
        if prefix.endswith(".*"):
            base_prefix = prefix[:-1]  # "motion."
            valid_values = [i for i in registry.all_ids() if i.startswith(base_prefix)]
            ids_base = {i.split("@")[0] for i in valid_values} | {i.split("@")[0][len(base_prefix):] for i in valid_values}
            if not isinstance(value, str) or value.split("@")[0] not in ids_base:
                findings.append({
                    "nivel": "ERRO", "codigo": COD_PARAM, "campo": f"params.{param_name}",
                    "msg": f"{eid}: {param_name}={value!r} não está em {prefix} (válidos: {sorted(valid_values)})",
                })
        else:
            # Match exato
            if value not in registry.all_ids():
                findings.append({
                    "nivel": "ERRO", "codigo": COD_PARAM, "campo": f"params.{param_name}",
                    "msg": f"{eid}: {param_name}={value!r} não está no registry",
                })
    else:
        findings.append({
            "nivel": "ERRO", "codigo": COD_PARAM, "campo": f"params.{param_name}.x-enum-from",
            "msg": f"{eid}: x-enum-from não suportado: {x_enum_from!r} (use registry:*)",
        })
    
    return findings


def _nao_vazio(v: Any) -> bool:
    """Valor preenchido: string não vazia, lista não vazia ou número."""
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, list):
        return len(v) > 0
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    return v is not None


def _palavras_significativas(texto: str) -> set[str]:
    """Palavras com >= 3 letras, minúsculas, para comparação de intenção x resumo."""
    import re

    return {w.lower() for w in re.findall(r"[A-Za-zÀ-ÿ]{3,}", texto or "")}


def _resumo_bate_intent(intent: str, llm_summary: str) -> bool:
    """llm_summary 'bate' com intent se compartilhar ao menos uma palavra significativa."""
    if not intent or not llm_summary:
        return False
    return bool(_palavras_significativas(intent) & _palavras_significativas(llm_summary))


def validar_semanticas(effect: dict) -> list[dict]:
    """Valida o bloco `semantics` de um efeito.

    Retorna lista de achados no formato do pré-voo: {nivel, codigo, campo, msg}.
    Vazia = efeito sem problemas semânticos.
    """
    findings: list[dict] = []
    eid = effect.get("id", "?")
    ai_selectable = bool(effect.get("ai_selectable", False))
    if not ai_selectable:
        return findings

    sem = effect.get("semantics")
    if not isinstance(sem, dict) or not sem:
        findings.append({
            "nivel": "ERRO", "codigo": COD_SEM_SEMANTICA, "campo": "semantics",
            "msg": f"{eid}: ai_selectable=true sem bloco 'semantics'",
        })
        return findings

    # ---- G6.2: campos obrigatórios da semântica ----
    def _campo_erro(chave: str, condicao: bool, msg: str) -> None:
        if not condicao:
            findings.append({
                "nivel": "ERRO", "codigo": COD_SEM_SEMANTICA, "campo": f"semantics.{chave}",
                "msg": f"{eid}: {msg}",
            })

    _campo_erro("intent", _nao_vazio(sem.get("intent")), "intent vazio ou ausente")
    _campo_erro("llm_summary", _nao_vazio(sem.get("llm_summary")), "llm_summary vazio ou ausente")

    use_when = sem.get("use_when")
    _campo_erro("use_when",
                isinstance(use_when, list) and len(use_when) >= 2,
                "use_when precisa de ao menos 2 itens")

    avoid_when = sem.get("avoid_when")
    _campo_erro("avoid_when",
                isinstance(avoid_when, list) and len(avoid_when) >= 2,
                "avoid_when precisa de ao menos 2 itens")

    examples = sem.get("examples")
    _campo_erro("examples",
                isinstance(examples, list) and len(examples) >= 2,
                "examples precisa de ao menos 2 itens")

    counter = sem.get("counter_examples")
    _campo_erro("counter_examples",
                isinstance(counter, list) and len(counter) >= 1,
                "counter_examples precisa de ao menos 1 item")

    _campo_erro("typical_dur_s", _nao_vazio(sem.get("typical_dur_s")),
                "typical_dur_s vazio ou ausente")

    density = sem.get("density")
    _campo_erro("density", isinstance(density, dict) and bool(density),
                "density vazio ou ausente")

    # ---- G6.3: triggers só com tipos de detector, nunca lista de termos ----
    triggers = sem.get("triggers")
    if not isinstance(triggers, dict) or not triggers:
        findings.append({
            "nivel": "ERRO", "codigo": COD_SEM_SEMANTICA, "campo": "semantics.triggers",
            "msg": f"{eid}: triggers obrigatório",
        })
    else:
        detectors = triggers.get("detectors")
        if not (isinstance(detectors, list) and len(detectors) >= 1):
            findings.append({
                "nivel": "ERRO", "codigo": COD_SEM_SEMANTICA, "campo": "semantics.triggers.detectors",
                "msg": f"{eid}: triggers.detectors precisa de ao menos 1 item",
            })
        else:
            for d in detectors:
                if not _detector_valido(d):
                    findings.append({
                        "nivel": "ERRO", "codigo": COD_DETECTOR, "campo": "semantics.triggers.detectors",
                        "msg": f"{eid}: detector inválido {d!r} (use tipos, ex.: lexicon:*, emphasis_word, audio_peak)",
                    })
        # chaves auxiliares de triggers (ex.: speech_patterns) são metadados informativos,
        # não detetores; só `detectors` é avaliado como tipos de detector (G6.3).

    # ---- G6.4: validação cruzada semantics x contrato ----
    intent = sem.get("intent", "")
    llm_summary = sem.get("llm_summary", "")
    if _nao_vazio(intent) and _nao_vazio(llm_summary) and not _resumo_bate_intent(intent, llm_summary):
        findings.append({
            "nivel": "ERRO", "codigo": COD_DIVERGENTE, "campo": "semantics.llm_summary",
            "msg": f"{eid}: llm_summary não condiz com intent",
        })

    typical = sem.get("typical_dur_s")
    temporal = effect.get("temporal")
    if isinstance(typical, list) and isinstance(temporal, dict):
        max_dur = temporal.get("max_dur_s")
        if max_dur is not None:
            for v in typical:
                if isinstance(v, (int, float)) and not isinstance(v, bool) and v > max_dur:
                    findings.append({
                        "nivel": "ERRO", "codigo": COD_DIVERGENTE, "campo": "semantics.typical_dur_s",
                        "msg": f"{eid}: typical_dur_s {v} excede temporal.max_dur_s {max_dur}",
                    })
    elif _nao_vazio(typical) and isinstance(temporal, dict):
        max_dur = temporal.get("max_dur_s")
        if max_dur is not None:
            try:
                v = float(typical)
                if v > max_dur:
                    findings.append({
                        "nivel": "ERRO", "codigo": COD_DIVERGENTE, "campo": "semantics.typical_dur_s",
                        "msg": f"{eid}: typical_dur_s {v} excede temporal.max_dur_s {max_dur}",
                    })
            except (TypeError, ValueError):
                pass

    return findings


def validar_catalogo(effects: list[dict]) -> dict[str, list[dict]]:
    """Valida semântica de um catálogo de effect.json (brutos).

    Devolve {id: [achados]} apenas para efeitos com achados.
    """
    out: dict[str, list[dict]] = {}
    for eff in effects:
        eid = eff.get("id", "?")
        achados = validar_semanticas(eff)
        if achados:
            out[eid] = achados
    return out
