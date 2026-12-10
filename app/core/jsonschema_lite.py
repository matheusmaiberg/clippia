"""Validador mínimo de JSON Schema (subconjunto do draft 2020-12), só com stdlib. Lê os mesmos arquivos `*.schema.json` que qualquer
validador completo leria; devolve achados no formato do pré-voo: {"nivel", "codigo", "caminho", "msg"}.

Subconjunto: type (str|lista), properties, required, additionalProperties (bool|schema), items, prefixItems, minItems, maxItems, enum, const,
minimum, maximum, exclusiveMinimum, pattern, minLength, maxLength (em code points, como `len()`), $ref local (#/$defs/...). Anotações próprias: `deprecated` (AVISO campo_obsoleto quando a chave existe)
e `x-tempo` (origem|pre|final: só documentação do referencial de tempo do campo).

Campo desconhecido (additionalProperties: false) sai no nível `UNKNOWN_KEY_LEVEL`: começa AVISO (transição) e vira ERRO quando o schema estiver
provado contra as receitas e clipes reais. Tipo errado, obrigatório ausente e valor inválido são ERRO desde já.
"""
from __future__ import annotations

import re
from typing import Any

UNKNOWN_KEY_LEVEL = "AVISO"

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "null": lambda v: v is None,
}


def _ecma(pattern: str) -> str:
    r"""`$` do JSON Schema (ECMA, sem flag m) só casa no fim do texto; o do Python também casa antes de um `\n` final, então 'ab\n' passaria
    em `^[a-z]+$`. Troca `$` (fora de classe e sem escape) por `\Z`."""
    out, i, em_classe = [], 0, False
    while i < len(pattern):
        c = pattern[i]
        if c == "\\" and i + 1 < len(pattern):
            out.append(pattern[i:i + 2]); i += 2; continue
        if c == "[":
            em_classe = True
        elif c == "]":
            em_classe = False
        out.append("\\Z" if (c == "$" and not em_classe) else c)
        i += 1
    return "".join(out)


def _f(nivel: str, codigo: str, caminho: str, msg: str) -> dict:
    return {"nivel": nivel, "codigo": codigo, "caminho": caminho, "msg": msg}


def _resolve(schema: dict, root: dict) -> dict:
    ref = schema.get("$ref")
    if not ref:
        return schema
    if not ref.startswith("#/"):
        raise ValueError(f"$ref não local: {ref}")
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part]
    return {**node, **{k: v for k, v in schema.items() if k != "$ref"}}


def validate(instance: Any, schema: dict, root: dict | None = None, path: str = "$", unknown_level: str | None = None) -> list[dict]:
    root = root if root is not None else schema
    lvl = unknown_level or UNKNOWN_KEY_LEVEL
    schema = _resolve(schema, root)
    out: list[dict] = []
    t = schema.get("type")
    if t is not None:
        names = t if isinstance(t, list) else [t]
        if not any(_TYPES[n](instance) for n in names):
            out.append(_f("ERRO", "schema_tipo", path, f"{path}: esperava {'|'.join(names)}, veio {type(instance).__name__}"))
            return out
    if "const" in schema and instance != schema["const"]:
        code = "schema_etiqueta" if path.endswith(".schema") else "schema_valor"
        out.append(_f("ERRO", code, path, f"{path}: esperava {schema['const']!r}, veio {instance!r}"))
    if "enum" in schema and instance not in schema["enum"]:
        out.append(_f("ERRO", "schema_valor", path, f"{path}: {instance!r} fora de {schema['enum']}"))
    if isinstance(instance, str) and "pattern" in schema and not re.search(_ecma(schema["pattern"]), instance):
        out.append(_f("ERRO", "schema_valor", path, f"{path}: {instance!r} não casa com {schema['pattern']}"))
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            out.append(_f("ERRO", "schema_valor", path, f"{path}: precisa de ao menos {schema['minLength']} caractere(s), tem {len(instance)}"))
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            out.append(_f("ERRO", "schema_valor", path, f"{path}: no máximo {schema['maxLength']} caractere(s), tem {len(instance)}"))
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            out.append(_f("ERRO", "schema_valor", path, f"{path}: {instance} < mínimo {schema['minimum']}"))
        if "maximum" in schema and instance > schema["maximum"]:
            out.append(_f("ERRO", "schema_valor", path, f"{path}: {instance} > máximo {schema['maximum']}"))
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            out.append(_f("ERRO", "schema_valor", path, f"{path}: {instance} deve ser > {schema['exclusiveMinimum']}"))
    if isinstance(instance, dict):
        props = schema.get("properties", {})
        for k in schema.get("required", []):
            if k not in instance:
                out.append(_f("ERRO", "schema_obrigatorio", f"{path}.{k}", f"{path}.{k}: campo obrigatório ausente"))
        extra = schema.get("additionalProperties", True)
        for k, v in instance.items():
            sub = f"{path}.{k}"
            if k in props:
                ps = _resolve(props[k], root)
                if ps.get("deprecated"):
                    out.append(_f("AVISO", "campo_obsoleto", sub, f"{sub}: campo obsoleto{(' (' + ps['description'] + ')') if ps.get('description') else ''}"))
                out += validate(v, props[k], root, sub, unknown_level)
            elif extra is False:
                near = _nearest(k, list(props))
                out.append(_f(lvl, "schema_campo_desconhecido", sub, f"{sub}: campo desconhecido" + (f" (quis dizer '{near}'?)" if near else "")))
            elif isinstance(extra, dict):
                out += validate(v, extra, root, sub, unknown_level)
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            out.append(_f("ERRO", "schema_valor", path, f"{path}: precisa de ao menos {schema['minItems']} item(ns), tem {len(instance)}"))
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            out.append(_f("ERRO", "schema_valor", path, f"{path}: no máximo {schema['maxItems']} item(ns), tem {len(instance)}"))
        pre = schema.get("prefixItems", [])
        for i, v in enumerate(instance):
            if i < len(pre):
                out += validate(v, pre[i], root, f"{path}[{i}]", unknown_level)
            elif "items" in schema:
                out += validate(v, schema["items"], root, f"{path}[{i}]", unknown_level)
    return out


def _nearest(key: str, options: list[str]) -> str | None:
    """Sugestão para typo: 1 inserção/remoção/troca de distância (ex.: `brol` -> `broll`)."""
    for o in options:
        if abs(len(o) - len(key)) > 1:
            continue
        if sum(1 for a, b in zip(o, key) if a != b) + abs(len(o) - len(key)) <= 1 or o.startswith(key) or key.startswith(o):
            return o
    return None
