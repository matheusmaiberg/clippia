"""Descoberta das factories: lê `factories/*/factory.json`, importa `factories.<nome>.cli` e chama `register(sub)`.

Sem lista manual: pasta nova com factory.json + cli.py vira comando sozinha. Falha CLARA (RegistryError) quando:
  - a pasta tem cli.py sem factory.json (ou o contrário), ou o factory.json viola o contrato factory/1;
  - o cli.py não tem `register(sub)`;
  - dois comandos têm o mesmo nome (a mensagem diz quais factories brigam);
  - a factory registra comandos diferentes dos que declara em `comandos`.
"""
from __future__ import annotations

import importlib

from . import factory_contract as fc


class RegistryError(SystemExit):
    """SystemExit com mensagem: o argparse/CLI sai com código 1 e imprime o motivo, sem traceback."""


class _Rastreador:
    """Envolve o subparsers para saber quem registrou cada comando (e barrar duplicata com mensagem útil)."""

    def __init__(self, sub, donos: dict[str, str]):
        self._sub, self._donos, self.factory, self.registrados = sub, donos, "", []

    def add_parser(self, name, **kw):
        if name in self._donos:
            raise RegistryError(f"colisão de comando {name!r}: já registrado por {self._donos[name]!r}, repetido por {self.factory!r}")
        self._donos[name] = self.factory
        self.registrados.append(name)
        return self._sub.add_parser(name, **kw)

    def __getattr__(self, k):                      # qualquer outro uso (add_parser é o único esperado) vai direto ao original
        return getattr(self._sub, k)


def discover(root=fc.FACTORIES_DIR) -> list[dict]:
    """Lista os factory.json válidos (ordem alfabética da pasta). Levanta RegistryError se algo violar o contrato."""
    errs = fc.validate_dir(root)
    if errs:
        raise RegistryError("factories inválidas:\n  " + "\n  ".join(errs))
    return [{**fc.load(d), "_modulo": mod} for d, mod in fc.iter_dirs(root) if (d / "factory.json").exists()]


def register_all(sub, donos: dict[str, str] | None = None, package: str = "factories", root=fc.FACTORIES_DIR) -> dict[str, str]:
    """Registra os comandos de todas as factories em `sub`. `donos`: comandos já tomados pelo núcleo (nome -> dono). Devolve comando -> factory."""
    donos = donos if donos is not None else {}
    tr = _Rastreador(sub, donos)
    for doc in discover(root):
        nome = doc["nome"]
        mod = importlib.import_module(f"{package}.{doc['_modulo']}.cli")
        if not hasattr(mod, "register"):
            raise RegistryError(f"{nome}: {package}.{doc['_modulo']}.cli não define register(sub)")
        tr.factory, tr.registrados = nome, []
        mod.register(tr)
        if sorted(tr.registrados) != sorted(doc["comandos"]):
            raise RegistryError(f"{nome}: factory.json declara comandos {sorted(doc['comandos'])} mas register() criou {sorted(tr.registrados)}")
    return donos
