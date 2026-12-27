"""Acesso às unidades (frases com ID) de um episódio: usado por vários comandos (moments, eval, edit).

Fica no core (e não em cli/) para que nenhuma factory dependa da camada de CLI nem do cli de outra factory.
O core NÃO importa factories: o estágio `units` é registrado por quem chama (`from factories import stages` na factory
que usa `units_for`; a CLI importa todas as factories antes de rodar qualquer comando).
"""
from __future__ import annotations

from pathlib import Path

from .contracts import UnitIndex
from .paths import Campaign
from .stage import registered, run_stage


PLATAFORMA_SUFFIXES = (".yt.json", ".drive.json", ".tw.json")   # YouTube/Twitch (captions), Drive (transcript colhido)


def platform_transcript_path(c: Campaign, episode: str) -> Path:
    """Transcrição de PLATAFORMA primeiro (velocidade); Whisper (<ep>.json) só como reserva.

    Ordem: <ep>.yt.json / <ep>.drive.json (plataforma) -> <ep>.json (oficial/Whisper).
    Sem nenhum dos três, devolve o caminho oficial (erro claro a jusante, como hoje).
    """
    ep = c.episode_id(episode)
    for suf in PLATAFORMA_SUFFIXES:
        p = c.transcricao / f"{ep}{suf}"
        if p.exists():
            return p
    return c.transcricao / f"{ep}.json"


def units_for(c: Campaign, episode: str, force: bool = False):
    """(resultado do estágio, UnitIndex) das unidades do episódio, cacheado em c.cache.

    Fonte: transcrição de plataforma (.yt.json/.drive.json) se existir; senão a oficial
    (Whisper) — plataforma é o caminho rápido, Whisper é o reserva quando a plataforma
    não entrega legenda (ex.: VOD da Twitch sem captions).
    """
    if not registered("units"):
        raise RuntimeError("estágio 'units' não registrado: faça `from factories import stages` no código que chama units_for")
    path = platform_transcript_path(c, episode)
    source = "plataforma" if path.name.endswith(PLATAFORMA_SUFFIXES) else "whisper"
    r = run_stage("units", {"transcript": path}, {"transcript_source": source}, c.cache, force=force)
    return r, UnitIndex.from_doc(r.load())
