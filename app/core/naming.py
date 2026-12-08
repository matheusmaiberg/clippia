"""Convenção central de nomes de arquivos de saída (porta).

O render (adapter) chama `output_stem`; a CLI e os testes usam a mesma função.
O nome do arquivo é o caminho da receita sem a categoria, com `-` no lugar de `/`
(`simple/title` -> `simple-title.mp4`, `interlude` -> `interlude.mp4`), mais a versão.

Também re-exporta funções de `cliplayout` para título seguro e nome de pasta.
"""
from __future__ import annotations

import re

from core.cliplayout import safe_title, folder_name


# Receitas de podcast: 3 raízes (simple, interlude, split) e variantes de UM nível (<raiz>/<variante>).
# Nomes antigos continuam valendo (clip.json antigos, swarm, docs): `canonical` troca pelo nome novo.
RECIPE_ALIASES = {
    "podcasts/simple-title": "podcasts/simple/title",
    "podcasts/simple-plus": "podcasts/simple/plus",
    "podcasts/standard-interludes": "podcasts/interlude",
    "podcasts/standard-cards": "podcasts/interlude/cards",
    "podcasts/standard": "podcasts/interlude/plain",
    "podcasts/split-cards": "podcasts/split/cards",
    "podcasts/split-video": "podcasts/split/video",
    "podcasts/advanced-papel": "podcasts/split/papel",
}


def canonical(recipe_name: str) -> str:
    """Nome atual da receita (aceita o nome antigo)."""
    if "/" not in recipe_name and "podcasts/" + recipe_name in RECIPE_ALIASES:      # sem categoria (ex.: "standard-interludes", como o swarm guarda)
        return RECIPE_ALIASES["podcasts/" + recipe_name].removeprefix("podcasts/")
    return RECIPE_ALIASES.get(recipe_name, recipe_name)


def short_name(recipe_name: str) -> str:
    """Nome da receita sem a categoria, com `/` trocado por `-` (podcasts/simple/title -> simple-title; gaming/split-uefn -> split-uefn)."""
    return canonical(recipe_name).split("/", 1)[-1].replace("/", "-")


def output_stem(recipe_name: str, version: str = "") -> str:
    """Nome base do MP4/.md/.ass/etc. para uma receita e versão.

    >>> output_stem("podcasts/simple/title")
    'simple-title'
    >>> output_stem("podcasts/standard-interludes", "v1")
    'interlude-v1'
    >>> output_stem("podcasts/split", "a")
    'split-a'
    """
    base = short_name(recipe_name)
    v = str(version).strip()
    if not v or v == base:
        return base
    if re.fullmatch(r"[a-z]", v):          # compat: versões por letra
        return f"{base}-{v}"
    if re.fullmatch(r"v?\d+", v):          # versões númericas: v1, v2
        return f"{base}-v{int(v.lstrip('v'))}"
    return f"{base}-{v}"


def is_letter_version(version: str) -> bool:
    return bool(re.fullmatch(r"[a-z]", version or ""))


# Re-exports from cliplayout (porta única)
__all__ = [
    "RECIPE_ALIASES",
    "canonical",
    "short_name",
    "output_stem",
    "is_letter_version",
    "safe_title",
    "folder_name",
]
