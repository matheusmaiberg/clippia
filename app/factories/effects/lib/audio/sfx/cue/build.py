"""Build do efeito audio.sfx.cue@1 — dispara um som curto num instante (domínio FINAL).

Produz: atrim=start=<skip_s>,asetpts=PTS-STARTPTS,adelay=<at_ms>|<at_ms>|<at_ms>,volume=<gain_linear>

Som por id: `synth:nome` (10 sons de sfx_bus.LIB) ou `asset:<sha1[:12]>`.
Som não encontrado -> AVISO fx_som_desconhecido (D13: finding, não ERRO nesta fase).

Build puro: sem I/O/rede/relógio. O caminho do arquivo vem de ctx.assets (resolvido
antes pelo registry). Tempos já no domínio do slot (final) — NÃO usar speed (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut

# 10 sons sintetizados de sfx_bus.LIB (hardcoded para nao importar factories.edit, GG3)
SFX_SYNTH_NAMES = {
    "thud", "pop", "slot_tick", "type_key", "tape_rip", "paper_slide",
    "marker", "flutter", "whoosh_curto", "whoosh_longo",
}

# Nivel do achado fx_som_desconhecido. D13: passa a ERRO no gate da F7 quando a
# varredura G4.4 der 0 desconhecidos em todas as campanhas (ja verificado: 0).
# Default ERRO. Ajustar com som_cue.som_desconhecido_nivel("AVISO") se necessario.
SOM_DESCONHECIDO_NIVEL = "ERRO"


def som_desconhecido_nivel(nivel: str | None = None) -> str:
    """Devolve (e, se fornecido, define) o nivel do achado fx_som_desconhecido."""
    global SOM_DESCONHECIDO_NIVEL
    if nivel is not None:
        SOM_DESCONHECIDO_NIVEL = nivel
    return SOM_DESCONHECIDO_NIVEL


def _som_conhecido(sound: str, assets: EffectContext) -> bool:
    """Verifica se o som e valido (sintetizado conhecido ou asset resolvido em ctx.assets)."""
    if sound.startswith("synth:"):
        nome = sound.split(":", 1)[1]
        return nome in SFX_SYNTH_NAMES
    if sound.startswith("asset:"):
        return assets.get_path(sound) is not None or assets.get_path(sound.split(":", 1)[1]) is not None
    # id simples: tentar resolver direto em ctx.assets
    return assets.get_path(sound) is not None


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro de disparo de sfx.

    Params:
      sound   — id do som (synth:nome ou asset:<sha1[:12]>)
      at      — instante do disparo em segundos (dominio final, x-tempo: final)
      gain_db — ganho em dB (default 0, x-fmt: g) -> linear para o filtro volume
      skip_s  — inicio da leitura dentro do arquivo (dominio asset, default 0)
    """
    sound = params["sound"]

    # Som desconhecido -> achado fx_som_desconhecido (sem filtro, grafo segue).
    # Nivel: ERRO se D13 ativa (varredura G4.4 = 0), senão AVISO.
    if not _som_conhecido(sound, ctx.assets):
        return FxOut(
            filters=[],
            inputs=[],
            out="",
            exprs={},
            events=[],
            findings=[
                {
                    "nivel": som_desconhecido_nivel(),
                    "msg": f"som nao encontrado: {sound}",
                    "campo": "sound",
                    "codigo": "fx_som_desconhecido",
                }
            ],
        )

    # Caminho do arquivo de som (resolvido pelo registry em ctx.assets)
    sound_path = (
        ctx.assets.get_path(sound)
        or ctx.assets.get_path(sound.split(":", 1)[1] if ":" in sound else sound)
    )
    if sound_path is None:
        return FxOut(
            filters=[],
            inputs=[],
            out="",
            exprs={},
            events=[],
            findings=[
                {
                    "nivel": som_desconhecido_nivel(),
                    "msg": f"som nao resolvido: {sound}",
                    "campo": "sound",
                    "codigo": "fx_som_desconhecido",
                }
            ],
        )

    at_s = params["at"]
    gain_db = params.get("gain_db", 0)
    skip_s = params.get("skip_s", 0)

    # at em segundos -> ms (adelay trabalha em ms)
    at_ms = int(round(at_s * 1000))

    # gain_db (dB) -> linear para o filtro volume do ffmpeg
    gain_linear = 10 ** (gain_db / 20.0)
    gain_f = ctx.fmt.fmt("gain_db", gain_linear)

    skip_f = ctx.fmt.fmt("skip_s", skip_s)

    filter_str = (
        f"atrim=start={skip_f},asetpts=PTS-STARTPTS,"
        f"adelay={at_ms}|{at_ms}|{at_ms},"
        f"volume={gain_f}"
    )

    return FxOut(
        filters=[filter_str],
        inputs=[["-i", sound_path.as_posix()]],
        out="[asfx]",
        exprs={},
        events=[],
        findings=[],
    )
