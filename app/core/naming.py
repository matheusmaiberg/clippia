"""Convenção central de nomes de arquivos de saída (porta).

O render (adapter) chama `output_stem`; a CLI e os testes usam a mesma função.
O nome do arquivo é o caminho da receita sem a categoria, com `-` no lugar de `/`
(`simple/title` -> `simple-title.mp4`, `interlude` -> `interlude.mp4`), mais a versão.

Também re-exporta funções de `cliplayout` para título seguro e nome de pasta.
"""
from __future__ import annotations

import re
import warnings

from core.cliplayout import safe_title, folder_name


# Presets por família visual (PRD receitas-yaml-camadas F3, Apêndice A do plano):
# cheio (tela cheia), interludio (zoom+hook+pops), dividido (split), janela-* (moldura+janela).
# Nomes antigos continuam valendo (specs congelados, swarm, docs): `canonical` troca pelo nome novo
# com AVISO de deprecação (uma vez por alias, por processo).
RECIPE_ALIASES = {
    # legados mais antigos (antes da renomeação F3)
    "podcasts/simple-title": "podcasts/cheio/titulo",
    "podcasts/simple-plus": "podcasts/cheio/limpa",
    "podcasts/standard-interludes": "podcasts/interludio",
    "podcasts/standard-cards": "podcasts/interludio/cartoes",
    "podcasts/standard": "podcasts/interludio/simples",
    "podcasts/split-cards": "podcasts/dividido/cartoes",
    "podcasts/split-video": "podcasts/dividido/video",
    "podcasts/advanced-papel": "podcasts/dividido/papel",
    # nomes substituídos na F3
    "podcasts/simple": "podcasts/cheio",
    "podcasts/simple/title": "podcasts/cheio/titulo",
    "podcasts/simple/plus": "podcasts/cheio/limpa",
    "podcasts/simple/plus-hasta": "podcasts/cheio/limpa-hasta",
    "podcasts/simple/plus-hook-first": "podcasts/cheio/gancho",
    "podcasts/interlude": "podcasts/interludio",
    "podcasts/interlude/cards": "podcasts/interludio/cartoes",
    "podcasts/interlude/plain": "podcasts/interludio/simples",
    "podcasts/split": "podcasts/dividido",
    "podcasts/split/cards": "podcasts/dividido/cartoes",
    "podcasts/split/papel": "podcasts/dividido/papel",
    "podcasts/split/video": "podcasts/dividido/video",
    "podcasts/dark-motivation": "podcasts/janela-escura",
    "podcasts/elegant": "podcasts/janela-elegante",
    "gaming/split-uefn": "gaming/gameplay",
    "gaming/split-uefn-emiru": "gaming/gameplay/emiru",
}

# Nome sem categoria dos presets NOVOS (ex.: "cheio-limpa", como o swarm guarda): sem AVISO (é o nome atual).
_BARE_NEW = {
    "cheio": "podcasts/cheio", "cheio-titulo": "podcasts/cheio/titulo", "cheio-limpa": "podcasts/cheio/limpa",
    "cheio-limpa-hasta": "podcasts/cheio/limpa-hasta", "cheio-gancho": "podcasts/cheio/gancho",
    "interludio": "podcasts/interludio", "interludio-cartoes": "podcasts/interludio/cartoes",
    "interludio-simples": "podcasts/interludio/simples", "dividido": "podcasts/dividido",
    "dividido-cartoes": "podcasts/dividido/cartoes", "dividido-papel": "podcasts/dividido/papel",
    "dividido-video": "podcasts/dividido/video", "janela-escura": "podcasts/janela-escura",
    "janela-elegante": "podcasts/janela-elegante", "gameplay": "gaming/gameplay",
    "gameplay-emiru": "gaming/gameplay/emiru",
}

_avisados: set[str] = set()


def _avisar_deprecacao(antigo: str, novo: str) -> None:
    if antigo in _avisados:
        return
    _avisados.add(antigo)
    warnings.warn(f"AVISO de deprecação: receita {antigo!r} agora se chama {novo!r} (alias de leitura; atualize o nome)",
                  UserWarning, stacklevel=3)


def canonical(recipe_name: str) -> str:
    """Nome atual da receita (aceita o nome antigo, com AVISO de deprecação uma vez por alias)."""
    if "/" not in recipe_name:
        if recipe_name in _BARE_NEW:
            return _BARE_NEW[recipe_name]
        for prefixo in ("podcasts/", "gaming/"):
            chave = prefixo + recipe_name
            if chave in RECIPE_ALIASES:
                novo = RECIPE_ALIASES[chave]
                _avisar_deprecacao(chave, novo)
                return novo
        return recipe_name
    novo = RECIPE_ALIASES.get(recipe_name)
    if novo is not None:
        _avisar_deprecacao(recipe_name, novo)
        return novo
    return recipe_name


def short_name(recipe_name: str) -> str:
    """Nome da receita sem a categoria, com `/` trocado por `-` (podcasts/cheio/titulo -> cheio-titulo; gaming/gameplay/emiru -> gameplay-emiru)."""
    return canonical(recipe_name).split("/", 1)[-1].replace("/", "-")


def output_stem(recipe_name: str, version: str = "") -> str:
    """Nome base do MP4/.md/.ass/etc. para uma receita e versão.

    >>> output_stem("podcasts/cheio/titulo")
    'cheio-titulo'
    >>> output_stem("podcasts/standard-interludes", "v1")
    'interludio-v1'
    >>> output_stem("podcasts/dividido", "a")
    'dividido-a'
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
