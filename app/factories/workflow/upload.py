"""Constroi o argv do `post-upload` (cola de postagem Fase 1/2) a partir dos args do workflow."""
from __future__ import annotations

# Espelha defaults canonicos de factories.campaign.contentrewards (sem importar: workflow/* nao depende de factories).
CR_ESPERA_PADRAO_S = 180
CR_INTERVALO_PADRAO_S = 15


def argv_upload(a) -> list[str]:
    argv = ["post-upload", "--campaign", a.campaign, "--clip", a.clip]
    for k in ("episode", "platforms", "versions", "integration", "when", "via", "tiktok_url"):
        v = str(getattr(a, k, "") or "").strip()
        if not v:
            continue
        if k == "when" and v == "+12m":
            continue
        if k == "via" and v == "auto":
            continue
        argv += [f"--{k.replace('_', '-')}", v]
    wait_s = int(getattr(a, "wait", CR_ESPERA_PADRAO_S) or 0)
    intervalo_s = int(getattr(a, "interval", CR_INTERVALO_PADRAO_S) or 1)
    if wait_s != CR_ESPERA_PADRAO_S:
        argv += ["--wait", str(wait_s)]
    if intervalo_s != CR_INTERVALO_PADRAO_S:
        argv += ["--interval", str(intervalo_s)]
    for k in ("private", "draft", "again", "ignore_preflight", "confirm"):
        if getattr(a, k, False):
            argv += [f"--{k.replace('_', '-')}"]
    return argv


def register_args(sps: dict) -> None:
    su = sps["upload"]
    su.add_argument("--clip", required=True, help="ex.: C005, 005 ou 5")
    for k, h in [("platforms", "override: plataformas"), ("versions", "override: mapa plataforma=versao"),
                 ("integration", "override: ids de integracao"), ("tiktok-url", "link manual do TikTok (resolve pendencia na coleta)")]:
        su.add_argument(f"--{k}", default="", help=h)
    su.add_argument("--when", default="+12m", help="+Nm/+Nh ou ISO 8601 (default: +12m)")
    su.add_argument("--wait", type=int, default=CR_ESPERA_PADRAO_S, help=f"segundos de polling da coleta pos-envio (padrao {CR_ESPERA_PADRAO_S}; 0 = uma consulta)")
    su.add_argument("--interval", type=int, default=CR_INTERVALO_PADRAO_S, help=f"intervalo do polling em segundos (padrao {CR_INTERVALO_PADRAO_S})")
    for k, h in [("private", "YouTube privado"), ("draft", "rascunho no Postiz"),
                 ("again", "permite replanejar clipe ja postado"), ("ignore-preflight", "ignora ERRO de preflight (decisao explicita)"),
                 ("confirm", "confirmacao explicita: envia e coleta releaseURL (wait limitado)")]:
        su.add_argument(f"--{k}", action="store_true", help=h)
    su.add_argument("--via", choices=("auto", "api", "cli"), default="auto", help="resolucao de canais")
