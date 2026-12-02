"""Contrato `factory/1`: o que todo `app/factories/<nome>/factory.json` precisa trazer. Único lugar que define o formato.

Uma factory = pasta `app/factories/<nome>/` com:
  factory.json   este contrato (nome == nome da pasta)
  cli.py         `def register(sub)` que cria os subparsers dos comandos listados em `comandos`
  (código)       funções puras separadas da E/S

Funções puras: nada aqui toca em disco, exceto `load` (leitura) e `scan` (listagem).
"""
from __future__ import annotations

import json
from pathlib import Path

SCHEMA = "factory/1"
FACTORIES_DIR = Path(__file__).resolve().parents[1] / "factories"

GRUPOS = ("agents",)        # pastas-grupo: sem factory.json/cli.py próprios; cada subpasta é uma factory (factories.<grupo>.<nome>)

# campo -> tipo esperado. `comandos` só é exigido de quem tem cli.py (validate_dir confere).
REQUIRED = {"schema": str, "nome": str, "camada": str, "descricao": str, "entradas": list, "saidas": list, "versao": str, "comandos": list}


def iter_dirs(root: Path = FACTORIES_DIR) -> list[tuple[Path, str]]:
    """(pasta, caminho pontilhado relativo ao pacote) de cada factory candidata: pastas diretas + subpastas de um grupo."""
    out = []
    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
        if d.name in GRUPOS and not (d / "factory.json").exists():
            out += [(s, f"{d.name}.{s.name}") for s in sorted(x for x in d.iterdir() if x.is_dir() and not x.name.startswith(("_", ".")))]
        else:
            out.append((d, d.name))
    return out


def validate(doc: object, pasta: str | None = None) -> list[str]:
    """Devolve a lista de erros do dict (vazia = válido). `pasta`: nome da pasta da factory, para checar nome == pasta."""
    if not isinstance(doc, dict):
        return ["factory.json não é um objeto JSON"]
    errs = []
    for k, t in REQUIRED.items():
        if k not in doc:
            errs.append(f"campo obrigatório ausente: {k}")
        elif not isinstance(doc[k], t):
            errs.append(f"campo {k}: esperado {t.__name__}, veio {type(doc[k]).__name__}")
    if errs:
        return errs
    if doc["schema"] != SCHEMA:
        errs.append(f"schema deve ser {SCHEMA!r}, veio {doc['schema']!r}")
    for k in ("nome", "camada", "descricao", "versao"):
        if not doc[k].strip():
            errs.append(f"campo {k} vazio")
    if pasta is not None and doc["nome"] != pasta:
        errs.append(f"nome {doc['nome']!r} difere da pasta {pasta!r}")
    if not doc["comandos"]:
        errs.append("comandos vazio: a factory não registra nada (remova a pasta ou liste os subcomandos)")
    if not all(isinstance(x, str) and x for x in doc["comandos"]):
        errs.append("comandos: só strings não vazias")
    if len(set(doc["comandos"])) != len(doc["comandos"]):
        errs.append("comandos: nome repetido")
    return errs


def load(pasta: Path) -> dict:
    return json.loads((pasta / "factory.json").read_text(encoding="utf-8"))


def scan(root: Path = FACTORIES_DIR) -> tuple[list[str], list[str]]:
    """(pastas com cli.py sem factory.json, pastas com factory.json sem cli.py), ambas ordenadas."""
    sem_json, sem_cli = [], []
    for d, _ in iter_dirs(root):
        tem_cli, tem_json = (d / "cli.py").exists(), (d / "factory.json").exists()
        if tem_cli and not tem_json:
            sem_json.append(d.name)
        if tem_json and not tem_cli:
            sem_cli.append(d.name)
    return sem_json, sem_cli


def validate_dir(root: Path = FACTORIES_DIR) -> list[str]:
    """Valida TODAS as factories de `root`: contrato, nome == pasta, cli.py <-> factory.json. Erros prefixados pela pasta."""
    errs = []
    sem_json, sem_cli = scan(root)
    errs += [f"{n}: tem cli.py mas não tem factory.json" for n in sem_json]
    errs += [f"{n}: tem factory.json mas não tem cli.py" for n in sem_cli]
    for d in (p for p, _ in iter_dirs(root) if (p / "factory.json").exists()):
        try:
            doc = load(d)
        except (OSError, ValueError) as e:
            errs.append(f"{d.name}: factory.json ilegível ({e})")
            continue
        errs += [f"{d.name}: {e}" for e in validate(doc, d.name)]
    return errs
