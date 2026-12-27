"""CLI do Clippia: `clippia <comando> [opções]`; `app/run.py` é wrapper interno.

Comandos vêm das factories: `factories/<nome>/cli.py` com `register(sub)` é descoberto por `cli/registry.py`.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import sys
import unittest
from pathlib import Path

from . import output, registry

# Nenhum comando registrado fica fora do --help (decisão 2026-12-27, automação do EP):
# o índice lista TODOS os comandos descobertos; teste test_help_completo.py trava isso.
OCULTOS: set[str] = set()
NUCLEO = {"test": "cli"}        # comandos do núcleo (nome -> dono): reservados, uma factory não pode usá-los


def _versao() -> str:
    try:
        return importlib.metadata.version("clippia")
    except importlib.metadata.PackageNotFoundError:
        return "0.1.0"            # clippia sem instalação editável


def cmd_test(_a) -> None:
    tests = Path(__file__).resolve().parents[1] / "tests"
    sys.path.insert(0, str(tests))
    suite = unittest.defaultTestLoader.discover(str(tests))
    raise SystemExit(0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1)


def _resumo_comando(parser: argparse.ArgumentParser, acao=None) -> str:
    """Descrição de uma linha: help do subparser, docstring do fn ou description."""
    if acao is not None and acao.help:
        return " ".join(acao.help.split())
    fn = parser._defaults.get("fn")
    doc = (getattr(fn, "__doc__", None) or "").strip()
    if not doc:
        doc = (parser.description or "").strip()
    return " ".join(doc.splitlines()[0].split()) if doc else "ver ajuda: clippia " + parser.prog.split()[-1] + " --help"


def _indice(sub) -> str:
    acoes = {a.dest: a for a in getattr(sub, "_choices_actions", [])}
    return "\n".join(f"  {nome:<20} {_resumo_comando(p, acoes.get(nome))[:72]}"
                     for nome, p in sub.choices.items() if nome not in OCULTOS)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="clippia",
        usage="clippia <comando> [opções]",
        description="Clippia — extrai, transcreve e monta clipes verticais. Comandos:",
        epilog="Ajuda de um: clippia <comando> --help  |  Resumo curto: clippia --compact <comando> ...",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"clippia {_versao()}")
    p.add_argument("--compact", action="store_true", help="resumo curto; íntegra no log rolante .cache/clippia/ultimas-1000.log (últimas 1000 linhas)")
    p.add_argument("--json", action="store_true", help="um objeto JSON (com dados estruturados quando o comando os tem)")
    sub = p.add_subparsers(dest="cmd", required=True, help=argparse.SUPPRESS)
    registry.register_all(sub, dict(NUCLEO))
    sub.add_parser("test", help="roda a suíte de testes").set_defaults(fn=cmd_test)
    p.description += "\n" + _indice(sub)
    return p


def _extrair_flags(argv: list[str]) -> tuple[list[str], str]:
    """Aceita --compact/--json antes ou depois do comando, sem mexer nos subparsers."""
    limpos: list[str] = []
    modo = "normal"
    for arg in argv:
        if arg == "--compact":
            modo = "compacto"
        elif arg == "--json":
            modo = "json"
        else:
            limpos.append(arg)
    return limpos, modo


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):        # stdout pode ser StringIO em teste
        sys.stdout.reconfigure(encoding="utf-8")
    args, modo = _extrair_flags(list(sys.argv[1:] if argv is None else argv))
    output.set_modo(modo)
    p = build_parser()
    if not args:
        p.print_help()
        return 0
    a = p.parse_args(args)
    output.executar(a.cmd, a.fn, a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
