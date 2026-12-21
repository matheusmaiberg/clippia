"""Avaliador genérico de `etapas.yaml` (PRD §7.3b): dados, não código.

Não conhece nenhum `id` de etapa (G3.6): adicionar/tirar/reordenar etapa é editar
o yaml. Valida na carga (id único, nível, fato no catálogo, chaves conhecidas,
vocabulário de condição) e **sai 2** em caso de defeito do arquivo — é erro do
repositório, não da campanha.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .fatos import CATALOGO, DESCONHECIDO, Fatos

NIVEIS = ("campanha", "episodio", "clipe")
QUEM = ("ia", "usuario")
CHAVES_ETAPA = {"id", "nivel", "rotulo", "aplica", "ok", "alerta", "bloqueia", "quem", "proximo", "depende_de"}
CHAVES_CONDICAO = {"fato", "existe", "igual", "em", "min", "todos", "algum", "nao"}
OPERADORES = ("existe", "igual", "em", "min")


@dataclass(frozen=True)
class Etapa:
    id: str
    nivel: str
    rotulo: str
    aplica: Any
    ok: Any
    alerta: Any
    bloqueia: bool
    quem: str
    proximo: str
    depende_de: tuple[str, ...]


@dataclass(frozen=True)
class EtapaAvaliada:
    id: str
    nivel: str
    alvo: str
    rotulo: str
    status: str  # ok | falta | ? | na
    alerta: bool
    bloqueia: bool
    quem: str
    proximo: str


@dataclass(frozen=True)
class Avaliacao:
    entradas: tuple[EtapaAvaliada, ...]
    proximo: EtapaAvaliada | None


def _erro(msg: str) -> None:
    print(f"etapas.yaml: {msg}", file=sys.stderr)
    raise SystemExit(2)


def _validar_condicao(cond: Any, etapa: str, campo: str) -> None:
    if not isinstance(cond, dict) or not cond:
        _erro(f"etapa {etapa!r}: `{campo}` deve ser um mapa de condição")
    desconhecidas = set(cond) - CHAVES_CONDICAO
    if desconhecidas:
        _erro(f"etapa {etapa!r}: `{campo}` com chave desconhecida {sorted(desconhecidas)}")
    for chave in ("todos", "algum"):
        if chave in cond:
            itens = cond[chave]
            if not isinstance(itens, list) or not itens:
                _erro(f"etapa {etapa!r}: `{campo}.{chave}` deve ser lista não vazia")
            if len(cond) != 1:
                _erro(f"etapa {etapa!r}: `{campo}.{chave}` não combina com outras chaves")
            for item in itens:
                _validar_condicao(item, etapa, f"{campo}.{chave}")
    if "nao" in cond:
        if len(cond) != 1:
            _erro(f"etapa {etapa!r}: `{campo}.nao` não combina com outras chaves")
        _validar_condicao(cond["nao"], etapa, f"{campo}.nao")
    if "fato" in cond:
        fato = str(cond["fato"])
        if fato not in CATALOGO:
            _erro(f"etapa {etapa!r}: fato {fato!r} fora do catálogo")
        operadores = [op for op in OPERADORES if op in cond]
        if len(operadores) != 1 or len(cond) != 2:
            _erro(f"etapa {etapa!r}: `{campo}` com `fato` exige exatamente um de {list(OPERADORES)}")
        if "em" in cond and not isinstance(cond["em"], list):
            _erro(f"etapa {etapa!r}: `{campo}.em` deve ser lista")
        if "min" in cond and not isinstance(cond["min"], (int, float)):
            _erro(f"etapa {etapa!r}: `{campo}.min` deve ser número")
    elif not any(k in cond for k in ("todos", "algum", "nao")):
        _erro(f"etapa {etapa!r}: `{campo}` sem `fato`, `todos`, `algum` ou `nao`")


def carregar(caminho: Path | None = None) -> tuple[Etapa, ...]:
    p = caminho or (Path(__file__).resolve().parent / "etapas.yaml")
    try:
        dados = yaml.safe_load(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as e:
        _erro(f"não foi possível ler {p}: {e}")
    if not isinstance(dados, dict) or dados.get("schema") != "context-etapas/1":
        _erro("schema deve ser context-etapas/1")
    if set(dados) - {"schema", "etapas"}:
        _erro(f"chaves desconhecidas no topo: {sorted(set(dados) - {'schema', 'etapas'})}")
    brutas = dados.get("etapas")
    if not isinstance(brutas, list) or not brutas:
        _erro("`etapas` deve ser lista não vazia")

    etapas: list[Etapa] = []
    vistos: set[str] = set()
    for i, bruta in enumerate(brutas, start=1):
        if not isinstance(bruta, dict):
            _erro(f"etapa #{i} não é um mapa")
        id_ = str(bruta.get("id") or "")
        if not id_:
            _erro(f"etapa #{i} sem `id`")
        if id_ in vistos:
            _erro(f"`id` repetido: {id_!r}")
        vistos.add(id_)
        desconhecidas = set(bruta) - CHAVES_ETAPA
        if desconhecidas:
            _erro(f"etapa {id_!r}: chaves desconhecidas {sorted(desconhecidas)}")
        nivel = str(bruta.get("nivel") or "")
        if nivel not in NIVEIS:
            _erro(f"etapa {id_!r}: `nivel` deve ser um de {list(NIVEIS)}")
        quem = str(bruta.get("quem") or "ia")
        if quem not in QUEM:
            _erro(f"etapa {id_!r}: `quem` deve ser um de {list(QUEM)}")
        if "ok" not in bruta:
            _erro(f"etapa {id_!r}: falta `ok`")
        for campo in ("aplica", "ok", "alerta"):
            if campo in bruta:
                _validar_condicao(bruta[campo], id_, campo)
        depende = bruta.get("depende_de") or ()
        if not isinstance(depende, (list, tuple)):
            _erro(f"etapa {id_!r}: `depende_de` deve ser lista")
        etapas.append(
            Etapa(
                id=id_,
                nivel=nivel,
                rotulo=str(bruta.get("rotulo") or id_),
                aplica=bruta.get("aplica"),
                ok=bruta["ok"],
                alerta=bruta.get("alerta"),
                bloqueia=bool(bruta.get("bloqueia", True)),
                quem=quem,
                proximo=str(bruta.get("proximo") or ""),
                depende_de=tuple(str(d) for d in depende),
            )
        )
    return tuple(etapas)


class _Ctx(dict):
    """`{c}`, `{e}`, `{n}`, `{saida}`; placeholder desconhecido vira "" (não quebra)."""

    def __missing__(self, chave: str) -> str:
        return ""


def expandir(texto: str, ctx: dict[str, Any]) -> str:
    return str(texto).format_map(_Ctx({k: str(v) for k, v in ctx.items()}))


def avaliar_condicao(cond: Any, fatos: Fatos, ctx: dict[str, Any]) -> Any:
    """True/False/DESCONHECIDO (tri-estado: fato desconhecido propaga `?`)."""
    if "todos" in cond:
        resultados = [avaliar_condicao(c, fatos, ctx) for c in cond["todos"]]
        if any(r is False for r in resultados):
            return False
        if any(r == DESCONHECIDO for r in resultados):
            return DESCONHECIDO
        return True
    if "algum" in cond:
        resultados = [avaliar_condicao(c, fatos, ctx) for c in cond["algum"]]
        if any(r is True for r in resultados):
            return True
        if any(r == DESCONHECIDO for r in resultados):
            return DESCONHECIDO
        return False
    if "nao" in cond:
        r = avaliar_condicao(cond["nao"], fatos, ctx)
        return r if r == DESCONHECIDO else not r

    valor = fatos.get(expandir(cond["fato"], ctx))
    if "existe" in cond:
        presente = valor != DESCONHECIDO and valor not in (None, "")
        return presente if cond["existe"] else not presente
    if valor == DESCONHECIDO:
        return DESCONHECIDO
    if "igual" in cond:
        return valor == cond["igual"]
    if "em" in cond:
        return valor in cond["em"]
    if "min" in cond:
        try:
            return float(valor) >= float(cond["min"])
        except (TypeError, ValueError):
            return DESCONHECIDO
    return DESCONHECIDO


def _alvos(etapa: Etapa, fatos: Fatos) -> tuple[str, ...]:
    if etapa.nivel == "campanha":
        return ("",)
    if etapa.nivel == "episodio":
        return fatos.episodios
    return tuple(f"{n:03d}" for n in fatos.numeros_clipes)


def avaliar(etapas: tuple[Etapa, ...], fatos: Fatos, campanha: str = "") -> Avaliacao:
    """Avalia `aplica` -> `ok` -> `alerta` por alvo; próximo = 1ª bloqueante não-ok."""
    entradas: list[EtapaAvaliada] = []
    nome = campanha or str(fatos.get("campanha.nome") or "")
    for etapa in etapas:
        for alvo in _alvos(etapa, fatos):
            ctx = {
                "c": nome,
                "e": alvo if etapa.nivel == "episodio" else (fatos.episodios[0] if fatos.episodios else ""),
                "n": alvo if etapa.nivel == "clipe" else "",
                "saida": fatos.get(f"clipe.{alvo}.saida") if etapa.nivel == "clipe" else "",
                # O download não tem `--episode`: `--arquivo` resolve qual live baixar.
                "arquivo": fatos.get(f"ep.{alvo}.fonte_arquivo") if etapa.nivel == "episodio" else "",
            }
            for chave in ("saida", "arquivo"):
                if ctx[chave] == DESCONHECIDO:
                    ctx[chave] = ""
            if etapa.aplica is not None and avaliar_condicao(etapa.aplica, fatos, ctx) is not True:
                status = "na"
            else:
                resultado = avaliar_condicao(etapa.ok, fatos, ctx)
                status = "?" if resultado == DESCONHECIDO else ("ok" if resultado is True else "falta")
            alerta = bool(
                etapa.alerta is not None and avaliar_condicao(etapa.alerta, fatos, ctx) is True
            )
            entradas.append(
                EtapaAvaliada(
                    id=etapa.id,
                    nivel=etapa.nivel,
                    alvo=alvo,
                    rotulo=etapa.rotulo,
                    status=status,
                    alerta=alerta,
                    bloqueia=etapa.bloqueia,
                    quem=etapa.quem,
                    proximo=expandir(etapa.proximo, ctx),
                )
            )
    proximo = next((e for e in entradas if e.bloqueia and e.status in ("falta", "?")), None)
    return Avaliacao(tuple(entradas), proximo)
