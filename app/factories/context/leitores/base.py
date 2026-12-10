"""Contrato comum das portas de leitura (`Leitura[T]`) e leitura defensiva de JSON/JSONL.

Regra: uma porta **nunca levanta** por arquivo ausente, ilegível ou com schema
desconhecido; devolve `Leitura(ok=False, ...)` com um `Aviso`. Exceções
inesperadas são capturadas pelo chamador (`fatos.py`), que as transforma em
`leitor_falhou`.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generic, Sequence, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Aviso:
    codigo: str
    caminho: str
    msg: str

    def como_dict(self) -> dict[str, str]:
        return {"codigo": self.codigo, "caminho": self.caminho, "msg": self.msg}


@dataclass(frozen=True)
class Leitura(Generic[T]):
    ok: bool
    valor: T | None
    schemas_vistos: tuple[str, ...] = ()
    avisos: tuple[Aviso, ...] = ()


def ok(valor: T, schemas: Sequence[str] = (), avisos: Sequence[Aviso] = ()) -> Leitura[T]:
    return Leitura(True, valor, tuple(schemas), tuple(avisos))


def falha(codigo: str, caminho: Path | str, msg: str, schemas: Sequence[str] = ()) -> Leitura[Any]:
    return Leitura(False, None, tuple(schemas), (Aviso(codigo, str(caminho), msg),))


def aviso(codigo: str, caminho: Path | str, msg: str) -> Aviso:
    return Aviso(codigo, str(caminho), msg)


def ler_json(path: Path, schemas_aceitos: Sequence[str] = ()) -> Leitura[dict]:
    """Lê um objeto JSON e confere `schema`. Nunca levanta por entrada ruim."""
    if not path.exists():
        return falha("ausente", path, "arquivo não existe")
    if not path.is_file():
        return falha("ausente", path, "não é um arquivo")
    try:
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        return falha("json_ilegivel", path, f"JSON ilegível: {e}")
    if not isinstance(obj, dict):
        return falha("json_ilegivel", path, "o topo do JSON não é um objeto")
    schema = str(obj.get("schema") or "")
    vistos: tuple[str, ...] = (schema,) if schema else ()
    if schemas_aceitos and schema not in schemas_aceitos:
        return Leitura(
            False,
            None,
            vistos,
            (
                aviso(
                    "formato_desconhecido",
                    path,
                    f"schema {schema!r} não aceito (aceitos: {', '.join(schemas_aceitos)})",
                ),
            ),
        )
    return Leitura(True, obj, vistos, ())


def ler_jsonl(path: Path) -> Leitura[tuple[Any, ...]]:
    """Lê JSONL tolerante: linha inválida vira aviso, o resto é devolvido."""
    if not path.exists():
        return falha("ausente", path, "arquivo não existe")
    if not path.is_file():
        return falha("ausente", path, "não é um arquivo")
    itens: list[Any] = []
    avisos: list[Aviso] = []
    try:
        for numero, linha in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
            if not linha.strip():
                continue
            try:
                itens.append(json.loads(linha))
            except json.JSONDecodeError as e:
                avisos.append(aviso("json_ilegivel", path, f"linha {numero}: {e}"))
    except (OSError, UnicodeError) as e:
        return falha("json_ilegivel", path, str(e))
    return Leitura(True, tuple(itens), (), tuple(avisos))


def iso_maior(valores: Sequence[Any]) -> str:
    """Maior timestamp ISO 8601 (comparação lexical funciona no formato do projeto)."""
    textos = [str(v) for v in valores if v]
    return max(textos) if textos else ""
