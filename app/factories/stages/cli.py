"""Comandos da factory stages: units (transcript -> unidades com ID, cacheado) e align (alinhamento forçado wav2vec2)."""
from __future__ import annotations

from core.cliargs import add_campaign_args
from core.paths import Campaign
from core.units_index import units_for


def cmd_units(a) -> None:
    c = Campaign.find(a.campaign)
    r, idx = units_for(c, a.episode, a.force)
    durs = sorted(u.dur for u in idx.units)
    print(f"units: {len(idx)} | {'cache' if r.cached else 'calculado'} em {r.wall_s:.2f}s | "
          f"dur mediana {durs[len(durs)//2]:.1f}s, máx {durs[-1]:.1f}s | {r.path}")
    return {"unidades": len(idx), "cache": bool(r.cached), "segundos": round(r.wall_s, 3), "arquivo": str(r.path)}


def cmd_align(a) -> None:
    """Alinhamento forçado das palavras (wav2vec2): grava transcricao/<ep>.aligned.json (retomável, em CPU)."""
    from . import align
    c = Campaign.find(a.campaign)
    wav = c.transcricao / "audio" / f"{a.episode}.wav"
    r = align.run(wav, c.transcript(a.episode), c.transcricao / f"{a.episode}.aligned.json", c.cache_dir / "align", a.limit)
    print("alinhamento:", r)


def register(sub) -> None:
    sp = sub.add_parser("units"); add_campaign_args(sp); sp.set_defaults(fn=cmd_units)
    sp.add_argument("--force", action="store_true")
    sp = sub.add_parser("align"); add_campaign_args(sp); sp.set_defaults(fn=cmd_align)
    sp.add_argument("--limit", type=int, default=0, help="só os N primeiros segmentos (teste)")
