"""Expansão de macros (compose.expand) — PRD §8.1.

Um macro (kind == "macro") não tem slot nem build. `compose.expand` o
transforma em efeitos atômicos antes da validação (etapa 1 de validate).

Regras (PRD §8.1):
- Herança: só "$param" (bind), `when` por igualdade e âncora relativa (`offset_s`).
  Sem aritmética nem condicionais.
- Profundidade ≤ 2; ciclo = ERRO `fx_macro_ciclo`.
- Rastreabilidade: `origin: {macro, instance}` em cada atômico expandido.
- `when` inválido (parâmetro desconhecido) = ERRO `fx_when_invalido`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from factories.effects.core.registry import Registry

COD_CICLO = "fx_macro_ciclo"
COD_PROFUNDIDADE = "fx_macro_profundidade"
COD_WHEN_INVALIDO = "fx_when_invalido"
COD_PARAM_FILHO = "fx_macro_param_filho_desconhecido"
COD_PARAM = "fx_param"
COD_PARAM_DESCONHECIDO = "fx_param_desconhecido"

MAX_PROFUNDIDADE = 2

_BIND_REF_FULL = re.compile(r"^\$([A-Za-z_][A-Za-z0-9_]*)$")
_BIND_REF_ANY = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")


@dataclass(slots=True)
class Effect:
    """Efeito atômico resultante da expansão de um macro (nível de compose).

    Distinto de `registry.Effect`: aqui os parâmetros já estão resolvidos
    (valores concretos, não declarações de schema) e há rastreabilidade
    via `origin`.
    """
    use: str                  # id do efeito atômico (ex.: video.broll.fullscreen@1)
    params: dict              # parâmetros já resolvidos (bind aplicado)
    anchor: dict | None       # âncora com offset_s em domínio final, ou None
    host: str | None          # família do host (para modifiers), ou None
    origin: dict              # {"macro": "<id@major>", "instance": "<instance_id>"}
    findings: list[dict] = field(default_factory=list)


class MacroExpandError(Exception):
    """Erro de expansão de macro com código e nível (para o pré-voo reportar)."""
    def __init__(self, codigo: str, nivel: str, msg: str):
        self.codigo = codigo
        self.nivel = nivel
        self.msg = msg
        super().__init__(msg)


def _resolve_bind(value: Any, resolved_params: dict) -> Any:
    """Resolve referencias "$param" de `value` contra os parametros resolvidos do macro.

    - String inteira "$param"  -> retorna o valor bruto do parametro (dict, numero, etc.).
    - String composta ("motion.$type@1") -> substitui cada "$nome" por str(valor).
    - Nao-string -> retornada inalterada.
    Levanta MacroExpandError(fx_when_invalido) se o parametro referenciado nao existir.
    """
    if isinstance(value, str):
        m = _BIND_REF_FULL.match(value)
        if m:
            param_name = m.group(1)
            if param_name not in resolved_params:
                raise MacroExpandError(
                    COD_WHEN_INVALIDO, "ERRO",
                    f"bind referencia parametro desconhecido ${param_name}")
            return resolved_params[param_name]

        def repl(mm):
            param_name = mm.group(1)
            if param_name not in resolved_params:
                raise MacroExpandError(
                    COD_WHEN_INVALIDO, "ERRO",
                    f"bind referencia parametro desconhecido ${param_name}")
            return str(resolved_params[param_name])

        return _BIND_REF_ANY.sub(repl, value)
    return value


_TIPOS = {
    "float": (int, float), "number": (int, float), "int": (int,), "integer": (int,),
    "bool": (bool,), "boolean": (bool,), "string": (str,), "asset_ref": (str,),
    "object": (dict,), "list": (list,), "array": (list,),
}


def _limite(pdef: dict, curto: str, longo: str):
    v = pdef.get(curto)
    return pdef.get(longo) if v is None else v


def validar_params_macro(mid: str, declared: dict, params: dict, registry=None) -> list[dict]:
    """Valida os params fornecidos pelo chamador contra o schema de params do macro (tipo, enum, min/max, nomes, obrigatórios).
    Achados ERRO: `fx_param` (valor inválido/ausente) e `fx_param_desconhecido` (nome que o macro não declara)."""
    out: list[dict] = []

    def erro(codigo: str, campo: str, msg: str) -> None:
        out.append({"nivel": "ERRO", "codigo": codigo, "campo": f"params.{campo}", "msg": f"{mid}: {msg}"})

    for k, v in (params or {}).items():
        pdef = declared.get(k)
        if not isinstance(pdef, dict):
            erro(COD_PARAM_DESCONHECIDO, k, f"parâmetro {k!r} não declarado pelo macro (declara: {sorted(declared)})")
            continue
        tipos = _TIPOS.get(pdef.get("type"))
        if tipos and (not isinstance(v, tipos) or (isinstance(v, bool) and bool not in tipos)):
            erro(COD_PARAM, k, f"{k}: esperado {pdef.get('type')}, recebeu {type(v).__name__} ({v!r})")
            continue
        if pdef.get("enum") is not None and v not in pdef["enum"]:
            erro(COD_PARAM, k, f"{k}: {v!r} não está em {pdef['enum']}")
            continue
        if pdef.get("x-enum-from"):
            from .validate import validar_x_enum_from
            from .registry import get_registry
            achados = validar_x_enum_from(registry or get_registry(), pdef, v, k, mid)
            for a in achados:
                a["campo"] = a["campo"] if a["campo"].startswith("params.") else f"params.{a['campo']}"
            out.extend(achados)
            if achados:
                continue
        lo, hi = _limite(pdef, "min", "minimum"), _limite(pdef, "max", "maximum")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if lo is not None and v < lo:
                erro(COD_PARAM, k, f"{k}: {v} < min {lo}")
            elif hi is not None and v > hi:
                erro(COD_PARAM, k, f"{k}: {v} > max {hi}")
    for k, pdef in declared.items():
        if isinstance(pdef, dict) and pdef.get("default") is None and k not in (params or {}):
            erro(COD_PARAM, k, f"parâmetro obrigatório ausente: {k}")
            out[-1]["obrigatorio_ausente"] = True      # não aborta a expansão: o bind do filho também acusa (fx_when_invalido)
    return out


def _check_when(when: dict | None, resolved_params: dict, declared: dict | None = None) -> bool:
    """Retorna True se o child deve ser incluído (todas as condições de igualdade satisfazem).

    Levanta MacroExpandError(fx_when_invalido) se `when` referenciar parâmetro desconhecido
    ou não for um objeto.
    """
    if when is None:
        return True
    if not isinstance(when, dict):
        raise MacroExpandError(
            COD_WHEN_INVALIDO, "ERRO",
            f"when deve ser um objeto, veio {type(when).__name__}")
    for key, expected in when.items():
        if key not in resolved_params:
            raise MacroExpandError(
                COD_WHEN_INVALIDO, "ERRO",
                f"when referencia parâmetro desconhecido {key!r}")
        enum = (declared or {}).get(key, {}).get("enum") if isinstance((declared or {}).get(key), dict) else None
        if enum is not None and expected not in enum:
            raise MacroExpandError(
                COD_WHEN_INVALIDO, "ERRO",
                f"when {key}={expected!r} nunca casa: valores válidos {enum}")
        if resolved_params[key] != expected:
            return False
    return True


def _compor_anchor(pai: dict | None, filho: dict | None) -> dict | None:
    """Compõe o `at` do pai com o do atômico do sub-macro: offsets somam, a dur própria vence, a do pai é herdada."""
    if not pai:
        return filho
    if not filho:
        return dict(pai)
    off_p, off_f = pai.get("offset_s") or 0, filho.get("offset_s") or 0
    soma = off_p + off_f if all(isinstance(x, (int, float)) for x in (off_p, off_f)) else off_f
    dur = filho.get("dur") if filho.get("dur") is not None else pai.get("dur")
    return {"anchor": pai.get("anchor") or filho.get("anchor"), "offset_s": soma, "dur": dur}


def expand(
    macro_effect: dict,
    params: dict,
    ctx=None,
    *,
    registry: Registry | None = None,
    profundidade: int = 0,
    _pilha: list[str] | None = None,
    _instance: str | None = None,
) -> tuple[list[Effect], list[dict]]:
    """Expande um macro em efeitos atômicos.

    Retorna `(atomicos, findings)`:
      - atomicos: lista de `Effect` (compose) prontos para validação (slots, schema, assets...).
      - findings: achados de validação da expansão (ciclo, profundidade, when inválido, bind ausente).

    Parâmetros:
      macro_effect  — dict do effect.json do macro (id, params, children, anchor, conflicts...).
      params        — parâmetros fornecidos na instância do macro (ex.: do clip/1 ou recipe/1).
      ctx           — EffectContext (aceito por compatibilidade; não usado na expansão pura).
      registry      — Registry para resolver `use` de cada child (padrão: Registry.discover()).
      profundidade  — nível de aninhamento (0 = macro raiz).
      _pilha        — pilha de ids de macro em expansão (detecção de ciclo).
      _instance     — id da instância do macro (rastreabilidade; padrão = id do macro).
    """
    if registry is None:
        registry = Registry.discover()

    mid = macro_effect.get("id", "macro?")
    pilha = list(_pilha or [])
    instance = _instance or mid

    # --- Detecção de ciclo ---
    if mid in pilha:
        return [], [{
            "nivel": "ERRO", "codigo": COD_CICLO, "campo": "macro",
            "msg": f"ciclo de macro detectado: {' -> '.join(pilha + [mid])}",
        }]

    # --- Limite de profundidade ---
    if profundidade > MAX_PROFUNDIDADE:
        return [], [{
            "nivel": "ERRO", "codigo": COD_PROFUNDIDADE, "campo": "macro",
            "msg": f"profundidade de macro {profundidade} excede o limite {MAX_PROFUNDIDADE} ({mid})",
        }]

    # --- Resolver parâmetros do macro: defaults + fornecidos na instância ---
    declared = macro_effect.get("params", {}) or {}
    resolved_params: dict[str, Any] = {}
    for pname, pdef in declared.items():
        if not isinstance(pdef, dict):
            continue
        if "default" in pdef:
            resolved_params[pname] = pdef["default"]
    # --- Params do chamador contra o schema do macro: erro claro com código, nunca descarte silencioso ---
    achados_params = validar_params_macro(mid, declared, params or {}, registry)
    invalidos = [a for a in achados_params if not a.get("obrigatorio_ausente")]
    if invalidos:
        return [], invalidos
    resolved_params.update(params or {})

    atomicos: list[Effect] = []
    findings: list[dict] = list(achados_params)        # só sobram os "obrigatório ausente"

    children = macro_effect.get("children", []) or []
    if not isinstance(children, list):
        findings.append({
            "nivel": "ERRO", "codigo": "fx_macro_children_invalido", "campo": "children",
            "msg": f"{mid}: 'children' deve ser uma lista",
        })
        return atomicos, findings

    for child in children:
        if not isinstance(child, dict):
            findings.append({
                "nivel": "ERRO", "codigo": "fx_macro_child_invalido", "campo": "children",
                "msg": f"{mid}: child não é um objeto",
            })
            continue

        # --- when: condição de igualdade (todos os pares devem bater) ---
        try:
            incluir = _check_when(child.get("when"), resolved_params, declared)
        except MacroExpandError as e:
            findings.append({
                "nivel": e.nivel, "codigo": e.codigo, "campo": "children.when",
                "msg": f"{mid}: {e.msg}",
            })
            continue
        if not incluir:
            continue  # child desativado por when

        # --- bind: substituir $param pelos valores resolvidos do macro ---
        child_params: dict[str, Any] = {}
        child_bind = child.get("bind", {}) or {}
        if not isinstance(child_bind, dict):
            findings.append({
                "nivel": "ERRO", "codigo": "fx_macro_bind_invalido", "campo": "children.bind",
                "msg": f"{mid}: 'bind' deve ser um objeto",
            })
            continue
        bind_ok = True
        for bname, bvalue in child_bind.items():
            try:
                child_params[bname] = _resolve_bind(bvalue, resolved_params)
            except MacroExpandError as e:
                findings.append({
                    "nivel": e.nivel, "codigo": e.codigo, "campo": f"children.bind.{bname}",
                    "msg": f"{mid}: {e.msg}",
                })
                bind_ok = False
        if not bind_ok:
            continue  # child com bind com falha nao vira atômico

        # Resolver $param também em `use` e `host` (ex.: motion.$type@1)
        child_use_raw = child.get("use")
        if isinstance(child_use_raw, str):
            try:
                child_use = _resolve_bind(child_use_raw, resolved_params)
            except MacroExpandError as e:
                findings.append({
                    "nivel": e.nivel, "codigo": e.codigo, "campo": "children.use",
                    "msg": f"{mid}: {e.msg}",
                })
                continue
        else:
            child_use = child_use_raw
        child_host = child.get("host")
        if isinstance(child_host, str):
            try:
                child_host = _resolve_bind(child_host, resolved_params)
            except MacroExpandError as e:
                findings.append({
                    "nivel": e.nivel, "codigo": e.codigo, "campo": "children.host",
                    "msg": f"{mid}: {e.msg}",
                })
                continue

        # --- params próprios do child (valores fixos, não bind) ---
        child_own = child.get("params", {}) or {}
        if not isinstance(child_own, dict):
            findings.append({
                "nivel": "ERRO", "codigo": "fx_macro_child_params_invalido", "campo": "children.params",
                "msg": f"{mid}: 'params' do child deve ser um objeto",
            })
            continue
        for pname, pvalue in child_own.items():
            child_params[pname] = pvalue

        # --- at: âncora + offset_s (domínio final) ---
        anchor = None
        child_at = child.get("at")
        if child_at is not None:
            if not isinstance(child_at, dict):
                findings.append({
                    "nivel": "ERRO", "codigo": COD_WHEN_INVALIDO, "campo": "children.at",
                    "msg": f"{mid}: 'at' deve ser um objeto",
                })
                continue
            # --- at: âncora + offset_s/dur (domínio final); $param resolvido ---
            try:
                anchor = {
                    "anchor": child_at.get("anchor"),
                    "offset_s": _resolve_bind(child_at.get("offset_s", 0), resolved_params),
                    "dur": _resolve_bind(child_at.get("dur"), resolved_params),
                }
            except MacroExpandError as e:
                findings.append({
                    "nivel": e.nivel, "codigo": e.codigo, "campo": "children.at",
                    "msg": f"{mid}: {e.msg}",
                })
                continue

        # --- Resolver o efeito referenciado pelo child ---
        use = child_use
        if not use:
            findings.append({
                "nivel": "ERRO", "codigo": "fx_macro_child_sem_use", "campo": "children.use",
                "msg": f"{mid}: child sem 'use'",
            })
            continue

        eff = registry.get(use)
        if not eff:
            # motion.* nao vive no registry de effects (e motion.factory à parte);
            # tratar como child opaco (use literal, sem validar build/slot).
            if str(use).startswith("motion."):
                atomicos.append(Effect(
                    use=use,
                    params=child_params,
                    anchor=anchor,
                    host=child_host,
                    origin={"macro": mid, "instance": instance},
                ))
                continue
            findings.append({
                "nivel": "ERRO", "codigo": "fx_macro_child_nao_encontrado", "campo": "children.use",
                "msg": f"{mid}: efeito {use!r} não encontrado no registry",
            })
            continue

        # --- params do child só podem ser os que o efeito referenciado declara (nome errado = ERRO, nunca descartado em silêncio) ---
        desconhecidos = sorted(k for k in child_params if k not in eff.params)
        # `bind: {"params": "$type_params"}` (macro.interlude.ducked): passagem opaca dos parâmetros do motion escolhido;
        # o que vale validar são as chaves de dentro, contra os parâmetros declarados pelo motion.
        if "params" in desconhecidos and isinstance(child_params["params"], dict):
            desconhecidos.remove("params")
            desconhecidos += sorted(k for k in child_params["params"] if k not in eff.params)
        if desconhecidos:
            findings.append({
                "nivel": "ERRO", "codigo": COD_PARAM_FILHO, "campo": "children.params",
                "msg": f"{mid}: filho {use} não declara o(s) parâmetro(s) {desconhecidos} (declara: {sorted(eff.params)})",
            })
            continue

        # --- Se o child é um macro, expandir recursivamente ---
        if eff.kind == "macro":
            sub_atomicos, sub_findings = expand(
                {
                    "id": eff.id,
                    "params": {p: {
                        "type": pdef.type, "default": pdef.default,
                        "enum": pdef.enum, "min": pdef.min, "max": pdef.max,
                        "x-enum-from": pdef.x_enum_from,
                    } for p, pdef in eff.params.items()},
                    "children": eff.children or [],
                    "anchor": eff.anchor,
                },
                child_params,
                ctx,
                registry=registry,
                profundidade=profundidade + 1,
                _pilha=pilha + [mid],
                _instance=instance,
            )
            findings.extend(sub_findings)
            for sa in sub_atomicos:           # o `at` do pai (âncora/offset/dur) vale para tudo que o sub-macro expandiu
                sa.anchor = _compor_anchor(anchor, sa.anchor)
            atomicos.extend(sub_atomicos)
        else:
            atomicos.append(Effect(
                use=use,
                params=child_params,
                anchor=anchor,
                host=child_host,
                origin={"macro": mid, "instance": instance},
            ))

    return atomicos, findings


def expand_effect(
    effect: Any,
    params: dict,
    ctx=None,
    *,
    registry: Registry | None = None,
) -> tuple[list[Effect], list[dict]]:
    """Convenience: expande um `registry.Effect` (kind == macro) em atômicos.

    Reconstruí o dict do macro a partir do Effect do registry e chama `expand`.
    """
    if effect.kind != "macro":
        return [Effect(
            use=effect.id,
            params=dict(params),
            anchor=None,
            host=effect.host.inject if effect.host else None,
            origin={"macro": effect.id, "instance": effect.id},
        )], []

    macro_dict = {
        "id": effect.id,
        "params": {
            pname: {"type": pdef.type, "default": pdef.default,
                    "enum": pdef.enum, "min": pdef.min, "max": pdef.max,
                    "x-enum-from": pdef.x_enum_from}
            for pname, pdef in effect.params.items()
        },
        "children": effect.children or [],
        "anchor": effect.anchor,
    }
    return expand(macro_dict, params, ctx, registry=registry, _instance=effect.id)
