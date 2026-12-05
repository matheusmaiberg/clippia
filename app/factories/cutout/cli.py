"""Comando `cutout`: clippia cutout IMG [IMG ...] --campaign C [--model u2net] [--soft]

Destino fixo: <campanha>/.clippia/cache/cutout/ (artefato intermediário, não clipe).
"""
from __future__ import annotations

from core import cliargs
from core.paths import Campaign


def cmd_cutout(a) -> None:
    from . import cutout
    cutout.run(a.imgs, Campaign.find(a.campaign), a.model, a.soft)


def register(sub) -> None:
    sp = sub.add_parser("cutout", help="recorta o fundo de imagens (rembg) -> PNG transparente no cache da campanha")
    cliargs.add_campaign_args(sp)
    sp.add_argument("imgs", nargs="+")
    sp.add_argument("--model", default="u2net", help="u2net (padrão), isnet-general-use (mais fino), u2net_human_seg (pessoas)")
    sp.add_argument("--soft", action="store_true", help="matting alfa (bordas de cabelo mais suaves; mais lento)")
    sp.set_defaults(fn=cmd_cutout)
