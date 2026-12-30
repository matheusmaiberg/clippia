"""Estado por conta do aquecimento (``warmup-state/1``, RF10).

Mora em ``data/warmup/<conta>/estado.json`` (gitignored). Leitura ausente =
estado vazio default; arquivo presente mas ilegível/corrompido levanta
``WarmupStateError`` nomeado (``estado_ilegivel``) — nunca reset silencioso,
que repetiria alvo dentro do cooldown. Escrita atômica (tmp + replace).
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..models import canonical_json

STATE_SCHEMA = "clippia/scraper/warmup-state/1"


class WarmupStateError(ValueError):
    """Estado de warmup ilegível; ``code`` é o código nomeado (fail-closed)."""

    def __init__(self, detalhe: str = "", *, code: str = "estado_ilegivel"):
        super().__init__(f"{code}: {detalhe}" if detalhe else code)
        self.code = code


def _erro(detalhe: str) -> WarmupStateError:
    return WarmupStateError(detalhe)


def raiz_warmup() -> Path:
    """``<raiz do repo>/data/warmup`` (nenhuma flag muda diretório)."""
    return Path(__file__).resolve().parents[3] / "data" / "warmup"


def caminho_estado(conta: str, base: Path | str | None = None) -> Path:
    conta = str(conta or "")
    if not conta or conta in {".", ".."} or "/" in conta or "\\" in conta:
        raise _erro(f"conta inválida para o estado: {conta!r}")
    raiz = Path(base) if base is not None else raiz_warmup()
    return raiz / conta / "estado.json"


@dataclass
class WarmupState:
    """Últimas ações por alvo+tipo, sessões/dia e tetos (RF10)."""

    conta: str = ""
    sessoes_por_dia: dict[str, int] = field(default_factory=dict)
    ultima_sessao_at: str | None = None
    acoes: dict[str, dict[str, str]] = field(default_factory=dict)
    comentarios_por_dia: dict[str, int] = field(default_factory=dict)
    seguindo: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": STATE_SCHEMA,
            "conta": self.conta,
            "sessoes_por_dia": dict(self.sessoes_por_dia),
            "ultima_sessao_at": self.ultima_sessao_at,
            "acoes": {k: dict(v) for k, v in self.acoes.items()},
            "comentarios_por_dia": dict(self.comentarios_por_dia),
            "seguindo": list(self.seguindo),
        }

    @classmethod
    def from_dict(cls, dados: Any, *, conta: str = "") -> "WarmupState":
        if not isinstance(dados, dict):
            raise _erro(f"esperado objeto JSON, veio {type(dados).__name__}")
        if dados.get("schema") != STATE_SCHEMA:
            raise _erro(f"schema inesperado: {dados.get('schema')!r} (esperado {STATE_SCHEMA!r})")
        conta_dados = dados.get("conta", "")
        if not isinstance(conta_dados, str):
            raise _erro("conta deve ser texto")
        if conta and conta_dados and conta_dados != conta:
            raise _erro(f"conta divergente: arquivo é de {conta_dados!r}, pedido {conta!r}")

        def contadores(nome: str) -> dict[str, int]:
            bruto = dados.get(nome, {})
            if not isinstance(bruto, dict):
                raise _erro(f"{nome} deve ser mapa data -> inteiro")
            out: dict[str, int] = {}
            for chave, valor in bruto.items():
                if not isinstance(chave, str) or isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
                    raise _erro(f"{nome}[{chave!r}] deve ser inteiro >= 0")
                out[chave] = valor
            return out

        ultima = dados.get("ultima_sessao_at")
        if ultima is not None and not isinstance(ultima, str):
            raise _erro("ultima_sessao_at deve ser texto ISO ou null")
        acoes_bruto = dados.get("acoes", {})
        if not isinstance(acoes_bruto, dict):
            raise _erro("acoes deve ser mapa alvo|tipo -> {ultima_vez}")
        acoes: dict[str, dict[str, str]] = {}
        for chave, entrada in acoes_bruto.items():
            if not isinstance(chave, str) or not isinstance(entrada, dict):
                raise _erro(f"acoes[{chave!r}] deve ser mapa com ultima_vez")
            ultima_vez = entrada.get("ultima_vez")
            if not isinstance(ultima_vez, str) or not ultima_vez:
                raise _erro(f"acoes[{chave!r}].ultima_vez deve ser texto ISO não vazio")
            limpa: dict[str, str] = {}
            for k, v in entrada.items():
                if not isinstance(k, str) or not isinstance(v, str):
                    raise _erro(f"acoes[{chave!r}] deve ter só valores de texto")
                limpa[k] = v
            acoes[chave] = limpa
        seguindo = dados.get("seguindo", [])
        if not isinstance(seguindo, list) or any(not isinstance(h, str) for h in seguindo):
            raise _erro("seguindo deve ser lista de handles de texto")
        return cls(
            conta=conta_dados or conta,
            sessoes_por_dia=contadores("sessoes_por_dia"),
            ultima_sessao_at=ultima or None,
            acoes=acoes,
            comentarios_por_dia=contadores("comentarios_por_dia"),
            seguindo=list(seguindo),
        )


def estado_vazio(conta: str = "") -> WarmupState:
    return WarmupState(conta=conta)


def carregar_estado(conta: str, base: Path | str | None = None) -> WarmupState:
    """Lê ``<base>/<conta>/estado.json``; ausente = vazio; corrompido = erro nomeado."""
    caminho = caminho_estado(conta, base)
    if not caminho.exists():
        return WarmupState(conta=conta)
    try:
        texto = caminho.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise _erro(f"estado ilegível em {caminho}: {exc}") from exc
    try:
        dados = json.loads(texto)
    except ValueError as exc:
        raise _erro(f"estado ilegível em {caminho}: {exc}") from exc
    return WarmupState.from_dict(dados, conta=conta)


def salvar_estado(conta: str, estado: Any, base: Path | str | None = None) -> Path:
    """Grava atômico (arquivo temporário no mesmo diretório + ``os.replace``)."""
    caminho = caminho_estado(conta, base)
    if isinstance(estado, WarmupState):
        dados = estado.to_dict()
    elif isinstance(estado, dict):
        dados = dict(estado)
        dados.setdefault("schema", STATE_SCHEMA)
        dados.setdefault("conta", conta)
    else:
        dados = estado.to_dict()
    payload = canonical_json(dados).encode("utf-8")
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_nome = tempfile.mkstemp(
        dir=str(caminho.parent), prefix=caminho.name + ".", suffix=".tmp")
    tmp = Path(tmp_nome)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(tmp, caminho)
    finally:
        if tmp.exists():
            tmp.unlink()
    return caminho


# Aliases em inglês, mesmo molde dos loaders do scraper.
load_state = carregar_estado
save_state = salvar_estado
estado_path = caminho_estado
