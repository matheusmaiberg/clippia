"""Constroi o argv do `post-upload` (cola de postagem Fase 1) a partir dos args do workflow."""
from __future__ import annotations


def argv_upload(a) -> list[str]:
    argv = ["post-upload", "--campaign", a.campaign, "--clip", a.clip]
    for k in ("episode", "platforms", "versions", "integration", "when", "via"):
        v = str(getattr(a, k, "") or "").strip()
        if v and not (k == "when" and v == "+12m") and not (k == "via" and v == "auto"):
            argv += [f"--{k}", v]
    for k in ("private", "draft", "again", "ignore_preflight"):
        if getattr(a, k, False):
            argv += [f"--{k.replace('_', '-')}"]
    return argv


def register_args(sps: dict) -> None:
    su = sps["upload"]
    su.add_argument("--clip", required=True, help="ex.: C005, 005 ou 5")
    for k, h in [("platforms", "override: plataformas"), ("versions", "override: mapa plataforma=versao"),
                 ("integration", "override: ids de integracao")]:
        su.add_argument(f"--{k}", default="", help=h)
    su.add_argument("--when", default="+12m", help="+Nm/+Nh ou ISO 8601 (default: +12m)")
    for k, h in [("private", "YouTube privado"), ("draft", "rascunho no Postiz"),
                 ("again", "permite replanejar clipe ja postado"), ("ignore-preflight", "ignora ERRO de preflight (decisao explicita)")]:
        su.add_argument(f"--{k}", action="store_true", help=h)
    su.add_argument("--via", choices=("auto", "api", "cli"), default="auto", help="resolucao de canais")
