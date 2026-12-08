"""Efeito audio.music.duck-window@1 — event, slot A30, domínio final.

Abaixa a trilha (música) numa janela [at, at+dur] com ataque/release, para os
sons da animação do interlúdio aparecerem. Produz filtro de volume com enable
temporizado.

Build puro: sem I/O/rede/relógio. Tempos já no domínio do slot (GG5: sem speed).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    at = float(params["at"])
    dur = float(params.get("dur", 2.0))
    gain_db = float(params.get("gain_db", -9))
    attack_s = float(params.get("attack_s", 0.15))
    release_s = float(params.get("release_s", 0.3))

    at_f = ctx.fmt.fmt("at", at)
    end_f = ctx.fmt.fmt("at", at + dur)
    atk_f = ctx.fmt.fmt("attack_s", attack_s)
    rel_f = ctx.fmt.fmt("release_s", release_s)
    gain_f = ctx.fmt.fmt("gain_db", 10 ** (gain_db / 20.0))

    # Volume: ganho normal (1) fora da janela; dentro, abaixa para gain_db com
    # ataque/release suaves nas bordas da janela.
    volume_expr = (
        f"if(lt(t,{at_f}),1,"
        f"if(lt(t,{at_f}+{atk_f}),"
        f"  1-(1-{gain_f})*clip((t-{at_f})/{atk_f},0,1),"
        f"if(lt(t,{end_f}-{rel_f}),{gain_f},"
        f"  {gain_f}+(1-{gain_f})*clip((t-({end_f}-{rel_f}))/{rel_f},0,1))))"
    )

    return FxOut(
        filters=[f"volume='{volume_expr}':eval=frame"],
        inputs=[],
        out="[adu]",
        exprs={},
        events=[],
        findings=[],
    )
