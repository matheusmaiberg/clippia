"""Comando `context`: gera `documentos/contexto-<ep>.md` a partir da transcrição."""
from __future__ import annotations

from pathlib import Path


def cmd_context(a) -> None:
    from core.paths import Campaign
    from . import context as C

    c = Campaign.find(a.campaign)
    ep = c.episode_id(getattr(a, "episode", ""))
    r = C.run(
        c,
        ep,
        use_ai=not bool(getattr(a, "no_ai", False)),
        provider=str(getattr(a, "provider", "nvidia") or "nvidia"),
        session_limit=int(getattr(a, "session_limit", 2) or 2),
        model=str(getattr(a, "model", "") or ""),
        timeout=float(getattr(a, "timeout", 120.0) or 120.0),
        log=print,
    )
    print(f"contexto: {r['path']}")
    print(f"  origem={r.get('origem')} modelo={r.get('modelo') or '-'} topicos={r.get('topicos')} pessoas={r.get('pessoas')} claims={r.get('claims')}")
    return r


def register(sub) -> None:
    sp = sub.add_parser("context", help="gera contexto pesquisável do episódio (documentos/contexto-<ep>.md)")
    sp.add_argument("--campaign", default="")
    sp.add_argument("--episode", default="episodio")
    sp.add_argument("--provider", default="nvidia", help="provedor de IA (default: nvidia)")
    sp.add_argument("--model", default="", help="modelo (default: automático do catálogo)")
    sp.add_argument("--session-limit", type=int, default=2, help="limite de requisições IA da sessão (default: 2)")
    sp.add_argument("--timeout", type=float, default=120.0, help="timeout IA em segundos")
    sp.add_argument("--no-ai", action="store_true", help="força modo determinístico (sem IA)")
    sp.set_defaults(fn=cmd_context)
