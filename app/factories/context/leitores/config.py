"""Porta `config`: `.clippia/campanha.json` (sinais) e presença de `documentos/gatilhos.yaml`."""
from __future__ import annotations

from dataclasses import dataclass

from core.paths import Campaign

from .base import Leitura, aviso, ler_json, ok

SCHEMAS = ("", "campanha/1")


@dataclass(frozen=True)
class ConfigValor:
    sinais_ativado: bool
    tem_gatilhos: bool
    hashtags_base: tuple[str, ...]


def ler(campanha: Campaign) -> Leitura[ConfigValor]:
    p = campanha.config("campanha.json")
    cfg_leitura = ler_json(p)
    dados = cfg_leitura.valor if cfg_leitura.ok else {}
    if cfg_leitura.ok and "schema" in (dados or {}) and str(dados.get("schema") or "") not in SCHEMAS:
        schema = str(dados.get("schema") or "")
        return Leitura(
            False,
            None,
            cfg_leitura.schemas_vistos,
            (aviso("formato_desconhecido", p, f"schema {schema!r} não aceito (aceitos: campanha/1)"),),
        )
    sinais = (dados or {}).get("sinais") or {}
    ativado = bool(sinais.get("ativado")) if isinstance(sinais, dict) else False
    hashtags = (dados or {}).get("hashtags_base") or []
    gatilhos = campanha.documento("gatilhos.yaml")
    avisos = () if cfg_leitura.ok or not p.exists() else cfg_leitura.avisos
    return ok(
        ConfigValor(
            sinais_ativado=ativado,
            tem_gatilhos=gatilhos.is_file(),
            hashtags_base=tuple(str(h) for h in hashtags if h),
        ),
        cfg_leitura.schemas_vistos,
        avisos,
    )
