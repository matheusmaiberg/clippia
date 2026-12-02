"""Comando `cutout`: py -3.12 -I -X utf8 app/run.py cutout IMG [IMG ...] --out PASTA [--model u2net] [--soft]"""
from __future__ import annotations


def cmd_cutout(a) -> None:
    from . import cutout
    cutout.run(a.imgs, a.out, a.model, a.soft)


def register(sub) -> None:
    sp = sub.add_parser("cutout", help="recorta o fundo de imagens (rembg) -> PNG transparente")
    sp.add_argument("imgs", nargs="+")
    sp.add_argument("--out", required=True)
    sp.add_argument("--model", default="u2net", help="u2net (padrão), isnet-general-use (mais fino), u2net_human_seg (pessoas)")
    sp.add_argument("--soft", action="store_true", help="matting alfa (bordas de cabelo mais suaves; mais lento)")
    sp.set_defaults(fn=cmd_cutout)
