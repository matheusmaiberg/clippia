"""Porta `fontes`: `documentos/fontes.yaml` + arquivos em `bruto/`."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from core import sources
from core.paths import Campaign
from core.settings import load as _settings

from .base import Aviso, Leitura, aviso, falha, ok

SCHEMAS = ("", "fontes/1")


@dataclass(frozen=True)
class FonteInfo:
    id: str
    arquivo: Path
    existe: bool
    offset_s: float
    tipo: str


@dataclass(frozen=True)
class FontesValor:
    fontes: tuple[FonteInfo, ...]
    tem_fontes_yaml: bool

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(f.id for f in self.fontes)


def _schema_do_yaml(p: Path) -> tuple[str, Aviso | None]:
    try:
        dados = yaml.safe_load(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as e:
        return "", aviso("json_ilegivel", p, f"não foi possível ler fontes.yaml: {e}")
    if not isinstance(dados, dict):
        return "", aviso("json_ilegivel", p, "fontes.yaml: esperado mapa no topo")
    schema = str(dados.get("schema") or "")
    return schema, None


def ler(campanha: Campaign) -> Leitura[FontesValor]:
    p = campanha.documento(_settings().naming.documentos["fontes"])
    tem = p.is_file()
    if p.exists() and not p.is_file():
        return falha("ausente", p, "fontes.yaml não é um arquivo")
    schema = ""
    avisos: list[Aviso] = []
    if tem:
        schema, aviso_schema = _schema_do_yaml(p)
        if aviso_schema:
            return Leitura(False, None, (), (aviso_schema,))
        if schema and schema not in SCHEMAS:
            return Leitura(False, None, (schema,), (aviso("formato_desconhecido", p, f"schema {schema!r} não aceito (aceitos: fontes/1)"),))
    try:
        carregadas = sources.load(campanha)
    except SystemExit as e:
        return falha("fontes_invalido", p, str(e))
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as e:
        return falha("json_ilegivel", p, f"não foi possível ler fontes.yaml: {e}")
    infos = tuple(
        FonteInfo(
            id=f.id,
            arquivo=f.arquivo,
            existe=f.arquivo.is_file(),
            offset_s=float(f.offset_s),
            tipo=f.tipo,
        )
        for f in carregadas
    )
    if not tem:
        avisos = [aviso("sem_fontes_yaml", p, "fontes.yaml ausente; usando os nomes canônicos de naming.yaml")]
    return ok(FontesValor(infos, tem), (schema,) if schema else (("fontes/yaml",) if tem else ()), tuple(avisos))
