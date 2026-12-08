"""Build do efeito audio.music.bed-ducked@1 — trilha com ducking (sidechain) e fade in/out (dominio FINAL).

Produz sidechaincompress sobre voz+sfx com a trilha, fade in/out da trilha.
Requer slot A40 (loudness) presente: sem trilha o duck nao faz nada.

Build puro: sem I/O/rede/relógio. Caminho da trilha via ctx.assets. Tempos ja no
dominio do slot (final) — NÃO usar speed (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut

DEFAULT_FADE_S = 1.0


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro de trilha com ducking.

    Params (validados e com defaults do schema):
      file     — id da trilha (asset:<sha1[:12]>)
      start_s  — inicio da trilha em segundos (dominio final, x-tempo: final)
      gain_db  — ganho da trilha em dB (default -12, x-fmt: g) -> linear
      duck_db  — abaixamento da trilha na fala (default -9, x-fmt: g)
      attack_s — ataque do ducking em segundos (default 0.015)
      release_s — liberacao do ducking em segundos (default 0.45)
    """
    file_id = params["file"]
    start_s = params.get("start_s", 0.0)
    gain_db = params["gain_db"]
    duck_db = params["duck_db"]
    attack_s = params["attack_s"]
    release_s = params["release_s"]

    # Arquivo da trilha (resolvido pelo registry em ctx.assets)
    music_path = ctx.assets.get_path(file_id)
    if music_path is None:
        return FxOut(
            filters=[],
            inputs=[],
            out="",
            exprs={},
            events=[],
            findings=[
                {
                    "nivel": "AVISO",
                    "msg": f"trilha nao resolvida: {file_id}",
                    "campo": "file",
                    "codigo": "fx_asset_ausente",
                }
            ],
        )

    gain_linear = 10 ** (gain_db / 20.0)
    gain_f = ctx.fmt.fmt("gain_db", gain_linear)

    # Duracao total para o fade-out (dominio final)
    final_dur = getattr(ctx.tl, "final_dur", None)
    if final_dur is None:
        final_dur = start_s + 60.0  # fallback seguro
    fade = DEFAULT_FADE_S
    st_out = max(final_dur - fade, start_s)

    start_f = ctx.fmt.fmt("start_s", start_s)
    # attack/release em segundos -> ms para o sidechaincompress
    attack_ms = round(attack_s * 1000)
    release_ms = round(release_s * 1000)
    attack_f = ctx.fmt.fmt("attack_s", attack_ms)
    release_f = ctx.fmt.fmt("release_s", release_ms)
    # duck_db (dB) -> amplitude linear para o threshold do sidechaincompress
    threshold_f = ctx.fmt.fmt("duck_db", 10 ** (duck_db / 20.0))
    st_out_f = ctx.fmt.fmt("start_s", st_out) if isinstance(st_out, float) else f"{st_out:.3f}"

    # Filtro da trilha: atrim + volume + fade in/out
    music_filter = (
        f"atrim=start={start_f},asetpts=PTS-STARTPTS,volume={gain_f},"
        f"afade=t=in:st=0:d={fade},afade=t=out:st={st_out_f}:d={fade}"
    )

    # Sidechain: voz+sfx (entrada upstream) abaixa a trilha quando fala
    sidechain = (
        f"sidechaincompress=threshold={threshold_f}:ratio=10:"
        f"attack={attack_f}:release={release_f}:makeup=1"
    )

    filters = [
        music_filter,
        sidechain,
    ]

    return FxOut(
        filters=filters,
        inputs=[["-i", music_path.as_posix()]],
        out="[amusic]",
        exprs={},
        events=[],
        findings=[],
    )
