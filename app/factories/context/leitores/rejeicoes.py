"""Porta `rejeicoes`: `avaliacao/rotulos.jsonl`, `runs/erros.jsonl` e `.clippia/exclusoes.json`."""
from __future__ import annotations

from dataclasses import dataclass

from core.paths import Campaign

from .base import Leitura, aviso, ler_json, ler_jsonl, ok

SCHEMAS = ("errors/1", "exclusoes/1")


@dataclass(frozen=True)
class RejeicoesValor:
    rotulos: tuple[dict, ...]
    erros: tuple[dict, ...]
    exclusoes: tuple[dict, ...]


def ler(campanha: Campaign) -> Leitura[RejeicoesValor]:
    rotulos_l = ler_jsonl(campanha.rotulos)
    erros_l = ler_jsonl(campanha.runs / "erros.jsonl")
    p_excl = campanha.config("exclusoes.json")
    excl_l = ler_json(p_excl, SCHEMAS)
    existe_excl = p_excl.is_file()

    if existe_excl and not excl_l.ok and any(a.codigo == "formato_desconhecido" for a in excl_l.avisos):
        return Leitura(False, None, excl_l.schemas_vistos, excl_l.avisos)

    avisos = []
    if rotulos_l.ok:
        rotulos = rotulos_l.valor or ()
    else:
        rotulos = ()
        if campanha.rotulos.exists():
            avisos.extend(rotulos_l.avisos)
    if erros_l.ok:
        erros = erros_l.valor or ()
    else:
        erros = ()
        if (campanha.runs / "erros.jsonl").exists():
            avisos.extend(erros_l.avisos)
    if excl_l.ok:
        exclusoes = tuple((excl_l.valor or {}).get("ranges") or ())
    else:
        exclusoes = ()
        if existe_excl:
            avisos.extend(excl_l.avisos)

    return ok(RejeicoesValor(tuple(rotulos), tuple(erros), tuple(exclusoes)), excl_l.schemas_vistos, tuple(avisos))
