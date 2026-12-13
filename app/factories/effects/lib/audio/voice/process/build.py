"""Build do efeito audio.voice.process@1 — Voice Processing (HPF, EQ, Compressor).

Chain: highpass -> equalizer (low boost) -> equalizer (presence boost) -> acompressor (com makeup)

Todos os tempos ja estao no dominio do slot (pre) — NÃO usar speed aqui (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro de processamento de voz.

    Params (validados e com defaults do schema):
      highpass_hz            — frequencia do high-pass (Hz, default 80)
      low_boost_hz           — frequencia central do low boost (Hz, default 120)
      low_boost_db           — ganho do low boost (dB, default 3)
      presence_boost_hz      — frequencia central do presence boost (Hz, default 4000)
      presence_boost_db      — ganho do presence boost (dB, default 2)
      compressor_ratio       — ratio do compressor (default 3 = 3:1)
      compressor_threshold_db — threshold do compressor (dB, default -18)
      compressor_attack_ms   — ataque do compressor (ms, default 10)
      compressor_release_ms  — release do compressor (ms, default 100)
      compressor_makeup_db   — makeup gain do compressor (dB, default 0)
    """
    # High-pass filter
    hp_f = ctx.fmt.fmt("highpass_hz", params["highpass_hz"])
    highpass_filter = f"highpass=f={hp_f}"

    # Low boost EQ (equalizer com width_type=h para oitavas)
    low_hz_f = ctx.fmt.fmt("low_boost_hz", params["low_boost_hz"])
    low_db_f = ctx.fmt.fmt("low_boost_db", params["low_boost_db"])
    # width=1 oitava (padrao razoavel para boost de graves)
    low_eq_filter = f"equalizer=f={low_hz_f}:width_type=h:width=1:g={low_db_f}"

    # Presence boost EQ
    pres_hz_f = ctx.fmt.fmt("presence_boost_hz", params["presence_boost_hz"])
    pres_db_f = ctx.fmt.fmt("presence_boost_db", params["presence_boost_db"])
    # width=1 oitava para presence
    pres_eq_filter = f"equalizer=f={pres_hz_f}:width_type=h:width=1:g={pres_db_f}"

    # Compressor (acompressor usa threshold em linear 0-1, ratio, attack/release em ms, makeup em linear 1-64)
    # Converter threshold dB -> linear: 10^(db/20)
    # Converter makeup dB -> linear: 10^(db/20) (1.0 = 0dB)
    ratio_f = ctx.fmt.fmt("compressor_ratio", params["compressor_ratio"])
    thresh_db = params["compressor_threshold_db"]
    thresh_linear = 10 ** (thresh_db / 20.0)
    thresh_f = ctx.fmt.fmt("compressor_threshold_db", thresh_linear)
    attack_f = ctx.fmt.fmt("compressor_attack_ms", params["compressor_attack_ms"])
    release_f = ctx.fmt.fmt("compressor_release_ms", params["compressor_release_ms"])
    makeup_db = params["compressor_makeup_db"]
    makeup_linear = 10 ** (makeup_db / 20.0)
    makeup_f = ctx.fmt.fmt("compressor_makeup_db", makeup_linear)

    compressor_filter = (
        f"acompressor=threshold={thresh_f}:ratio={ratio_f}:"
        f"attack={attack_f}:release={release_f}:makeup={makeup_f}"
    )

    # Chain completo: highpass -> eq low -> eq presence -> compressor -> volume
    filter_str = (
        f"{highpass_filter},"
        f"{low_eq_filter},"
        f"{pres_eq_filter},"
        f"{compressor_filter}"
    )

    return FxOut(
        filters=[filter_str],
        inputs=[],
        out="[avoice]",
        exprs={},
        events=[],
        findings=[],
    )