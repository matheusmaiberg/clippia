"""Comandos da factory reference: ref-add, ref-analyze, ref-style (referências de estilo: baixar, medir, guia em docs/planejamento/03_estilo/)."""
from __future__ import annotations

from . import reference as RF


def cmd_ref_add(a) -> None:
    slug = RF.validate_slug(a.slug or RF.slugify(a.url.rsplit("/", 1)[-1]))
    d = RF.add(a.url, slug)
    print("baixado em", d)


def cmd_ref_analyze(a) -> None:
    for s in a.slugs or sorted(p.name for p in RF.REF_ROOT.iterdir() if p.is_dir() and not p.name.startswith("_")):
        RF.validate_slug(s)
        r = RF.analyze(RF.REF_ROOT / s, a.model)
        print(f"{s}: {r['dur']}s, {r['n_cuts']} cortes ({r['cuts_per_min']}/min), {r['wpm']} palavras/min, {r['lufs']} LUFS -> {RF.REF_ROOT / s / 'analise.md'}")


def cmd_ref_style(a) -> None:
    print("guia de estilo:", RF.style_guide(a.slugs or None))


def cmd_highlights_cli(a):
    return RF.cmd_highlights(a)


def register(sub) -> None:
    sp = sub.add_parser("ref-add"); sp.set_defaults(fn=cmd_ref_add); sp.add_argument("url"); sp.add_argument("--slug", default="")
    sp = sub.add_parser("ref-analyze"); sp.set_defaults(fn=cmd_ref_analyze); sp.add_argument("slugs", nargs="*"); sp.add_argument("--model", default="small")
    sp = sub.add_parser("ref-style"); sp.set_defaults(fn=cmd_ref_style); sp.add_argument("slugs", nargs="*")
    sp = sub.add_parser("highlights", help="highlights sheet do episódio (fase automática do workflow): melhor frame por bucket ou top-K, par jpg+json em transcricao/audio/")
    sp.set_defaults(fn=cmd_highlights_cli)
    sp.add_argument("--campaign", default=""); sp.add_argument("--episode", default="")
    sp.add_argument("--per-minute", type=float, default=None, help="frames por minuto selecionados (melhor score por bucket de 60/valor s; default: settings/engines.yaml sheets.highlights_per_minute)")
    sp.add_argument("--top-k", type=int, default=None, help="top-K global quando sem --per-minute (default: settings/engines.yaml sheets.highlights_top_k)")
