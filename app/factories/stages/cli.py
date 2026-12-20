"""Comandos da factory stages: units (transcript -> unidades com ID, cacheado), align (alinhamento forçado wav2vec2) e captions (transcrição de plataforma provisória)."""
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
    ep = c.episode_id(a.episode)
    wav = c.audio(ep)
    r = align.run(wav, c.transcript(ep), c.transcricao / f"{ep}.aligned.json", c.cache_dir / "align", a.limit)
    print("alinhamento:", r)


def cmd_captions(a) -> None:
    """Transcrição de plataforma (YouTube/Twitch): grava <ep>.yt/.tw.json provisório (schema do Whisper; Whisper é reserva)."""
    from core import sources
    from . import captions
    c = Campaign.find(a.campaign)
    ep = c.episode_id(a.episode)
    f = sources.escolher(c, ep)
    if not f.url:
        raise SystemExit(f"fonte {ep!r} sem url em documentos/fontes.yaml; declare url: para baixar a legenda do YouTube")
    r = captions.run(c, ep, f.url, force=a.force)
    print(f"transcrição de plataforma ({r.get('plataforma', 'youtube')}, {r['lang']}, vídeo {r['video_id']}): {r['palavras']} palavras, {r['segmentos']} segmentos"
          f" | {'cache' if r['cache'] else 'baixado'} -> {r['arquivo']}")
    return {"arquivo": str(r["arquivo"]), "txt": str(r["txt"]), "cache": bool(r["cache"]),
            "palavras": r["palavras"], "segmentos": r["segmentos"], "lang": r["lang"], "video_id": r["video_id"]}


def register(sub) -> None:
    sp = sub.add_parser("units"); add_campaign_args(sp); sp.set_defaults(fn=cmd_units)
    sp.add_argument("--force", action="store_true")
    sp = sub.add_parser("align"); add_campaign_args(sp); sp.set_defaults(fn=cmd_align)
    sp.add_argument("--limit", type=int, default=0, help="só os N primeiros segmentos (teste)")
    sp = sub.add_parser("captions", help="transcrição de plataforma (YouTube/Twitch) -> <ep>.yt/.tw.json provisório (Whisper é reserva)")
    add_campaign_args(sp); sp.set_defaults(fn=cmd_captions)
    sp.add_argument("--force", action="store_true", help="rebaixa mesmo se <ep>.yt.json já existir")
