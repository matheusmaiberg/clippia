"""Registro dos comandos `context` e `moment` (stub da F1; implementação na F5/F6)."""
from __future__ import annotations

import sys


def _stub(_args) -> None:
    print("context: em construção (F5/F6)", file=sys.stderr)
    raise SystemExit(2)


def register(sub) -> None:
    p = sub.add_parser("context", help="estado da campanha e próximos comandos (em construção)")
    p.add_argument("--campaign", required=True)
    p.add_argument("--episode", default="")
    p.add_argument("--no-write", action="store_true")
    p.add_argument("--check", action="store_true")
    p.set_defaults(fn=_stub)

    m = sub.add_parser("moment", help="detalhe de um momento (em construção)")
    ms = m.add_subparsers(dest="acao")
    show = ms.add_parser("show")
    show.add_argument("momento")
    show.add_argument("--campaign", required=True)
    show.add_argument("--episode", default="")
    show.set_defaults(fn=_stub)
