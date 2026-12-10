"""Configuração central do Clippia — fonte única em ``settings/*.yaml``.

Os caminhos são TRAVADOS: nenhuma opção de linha de comando pode apontar
saídas para outro lugar. Para mudar, edite o YAML correspondente.

Este módulo é ``core``: não importa ``factories`` nem ``cli``.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_ROOT = PROJECT_ROOT / "settings"


def _read(name: str) -> dict[str, Any]:
    p = SETTINGS_ROOT / f"{name}.yaml"
    if not p.is_file():
        raise SystemExit(f"settings/{name}.yaml não encontrado ({p})")
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"settings/{name}.yaml: esperado mapa no topo, veio {type(data).__name__}")
    return data


def _campo(data: dict, chave: str, tipo: type) -> Any:
    if chave not in data:
        raise SystemExit(f"settings: campo obrigatório ausente: {chave}")
    valor = data[chave]
    if not isinstance(valor, tipo):
        raise SystemExit(f"settings: {chave} deve ser {tipo.__name__}, veio {type(valor).__name__}")
    return valor


def _mapa(data: dict, chave: str, chaves: tuple[str, ...]) -> dict[str, str]:
    valor = _campo(data, chave, dict)
    for k in chaves:
        if k not in valor or not isinstance(valor[k], str) or not valor[k].strip():
            raise SystemExit(f"settings: {chave}.{k} deve ser texto não vazio")
    return {str(k): str(v) for k, v in valor.items()}


def _absoluto(valor: str) -> Path:
    p = Path(valor).expanduser()
    return p if p.is_absolute() else (PROJECT_ROOT / p)


@dataclass(frozen=True)
class PathsCfg:
    raiz_saida: Path
    raiz_legado: Path
    pastas: dict[str, str]
    interno: str
    internas: dict[str, str]
    biblioteca: Path | None = None


@dataclass(frozen=True)
class NamingCfg:
    fontes: dict[str, str]
    clipes: dict[str, str]
    documentos: dict[str, str]


@dataclass(frozen=True)
class CampaignsCfg:
    aliases: dict[str, str]


@dataclass(frozen=True)
class Settings:
    paths: PathsCfg
    naming: NamingCfg
    campaigns: CampaignsCfg


@lru_cache(maxsize=1)
def load() -> Settings:
    paths = _read("paths")
    naming = _read("naming")
    campaigns = _read("campaigns")

    roots_cfg = _campo(paths, "roots", dict)
    p = PathsCfg(
        raiz_saida=_absoluto(_campo(roots_cfg, "saida", str)),
        raiz_legado=_absoluto(_campo(roots_cfg, "legado", str)),
        pastas=_mapa(paths, "pastas", ("bruto", "cortes", "transcricao", "documentos")),
        interno=_campo(paths, "interno", str),
        internas=_mapa(paths, "internas", ("runs", "avaliacao", "cameras", "identidade", "cache")),
        biblioteca=_absoluto(roots_cfg.get("biblioteca", "")) if roots_cfg.get("biblioteca") else None,
    )
    n = NamingCfg(
        fontes=_mapa(naming, "fontes", ("download", "exportado")),
        clipes=_mapa(naming, "clipes", ("prefixo", "metadados", "assets", "manifesto")),
        documentos={"moments": "moments.md", **_mapa(naming, "documentos", ("regras", "fontes"))},
    )
    c = CampaignsCfg(aliases=_mapa(campaigns, "aliases", ()))
    return Settings(paths=p, naming=n, campaigns=c)


def reload() -> Settings:
    """Recarrega depois de editar um YAML (ou de um teste trocar SETTINGS_ROOT)."""
    load.cache_clear()
    return load()
