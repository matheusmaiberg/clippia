"""Convenção central de nomes de arquivos de saída (porta).

O render (adapter) chama `output_stem`; a CLI e os testes usam a mesma função.
Nomes amigáveis: `simple-v1.mp4` (sem interlúdios), `interlude-v1.mp4` (com
interlúdios). Receitas fora do par continua com o nome curto da receita.
"""
from __future__ import annotations

import re


# alias de publiqueza: nome da receita -> nome base do arquivo
ALIASES = {
    "standard": "simple",
    "standard-interludes": "interlude",
}


def short_name(recipe_name: str) -> str:
    """ Último componente do nome da receita (podcasts/standard -> standard)."""
    return recipe_name.rsplit("/", 1)[-1]


def output_stem(recipe_name: str, version: str = "") -> str:
    """Nome base do MP4/.md/.ass/etc. para uma receita e versão.

    >>> output_stem("podcasts/standard", "v1")
    'simple-v1'
    >>> output_stem("podcasts/standard-interludes", "v1")
    'interlude-v1'
    >>> output_stem("podcasts/split", "a")
    'split-a'
    """
    v = str(version).strip()
    if not v:                                          # golden/legacy: nome da receita, sem alias
        return short_name(recipe_name)
    base = ALIASES.get(short_name(recipe_name), short_name(recipe_name))
    if v == base:
        return base
    if re.fullmatch(r"[a-z]", v):          # compat: versões por letra
        return f"{base}-{v}"
    if re.fullmatch(r"v?\d+", v):          # versões númericas: v1, v2
        return f"{base}-v{int(v.lstrip('v'))}"
    return f"{base}-{v}"


def is_letter_version(version: str) -> bool:
    return bool(re.fullmatch(r"[a-z]", version or ""))
