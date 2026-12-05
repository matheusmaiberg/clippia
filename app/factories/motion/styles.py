"""Stylepacks versionados (`styles/<slug>/style.json`) como fonte da verdade da paleta.

O builder não decide cor: ele lê o stylepack e declara as cores como variáveis do HyperFrames
(`data-composition-variables`), referenciadas no CSS como `var(--cor-*)`. Assim o Studio pode
rebrandear sem editar Python, e o render fora do Studio continua com os defaults do stylepack.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

STYLES_DIR = Path(__file__).parent / "styles"
DEFAULT_SLUG = "papel-meio-tom"
CORES = ("tinta", "papel", "acento", "kraft", "branco")
ROTULOS = {"tinta": "Ink", "papel": "Paper", "acento": "Accent", "kraft": "Kraft", "branco": "White"}
FALLBACKS = {"tinta": "#16130f", "papel": "#E9E0C9", "acento": "#FFE600", "kraft": "#C9A678", "branco": "#FBF7EC"}


@lru_cache(maxsize=None)
def load(slug: str = DEFAULT_SLUG) -> dict:
    """Lê e valida o stylepack. Cacheado: o JSON é dados versionados, não muda durante o render."""
    path = STYLES_DIR / slug / "style.json"
    if not path.exists():
        raise FileNotFoundError(f"stylepack não encontrado: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "stylepack/1":
        raise ValueError(f"{path}: esperado schema stylepack/1, veio {data.get('schema')!r}")
    return data


def palette(slug: str = DEFAULT_SLUG) -> dict[str, str]:
    """Paleta canônica do stylepack. Chaves faltando são erro (não silencioso)."""
    pal = load(slug).get("paleta", {})
    faltando = [c for c in CORES if c not in pal]
    if faltando:
        raise ValueError(f"stylepack {slug!r}: faltam cores {faltando}")
    return {c: pal[c] for c in CORES}


def var(nome: str) -> str:
    """Referência CSS com fallback, para funcionar mesmo sem o painel de variáveis do Studio."""
    return f"var(--cor-{nome},{FALLBACKS[nome]})"


def declarations(slug: str = DEFAULT_SLUG) -> str:
    """JSON estável para o atributo `data-composition-variables` do <html>."""
    pal = palette(slug)
    return json.dumps(
        [{"id": f"cor-{c}", "type": "color", "label": ROTULOS[c], "default": pal[c]} for c in CORES],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def root_css(slug: str = DEFAULT_SLUG) -> str:
    """Defaults das variáveis para render fuera do Studio (CLI/pipeline)."""
    return ":root{" + "".join(f"--cor-{c}:{v};" for c, v in palette(slug).items()) + "}"
