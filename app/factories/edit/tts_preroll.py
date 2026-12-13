"""Geração de voz TTS para o pré-roll do simple-plus (edge-tts).

Quando `recipe.tts_preroll.enabled` está ligado e não há arquivo de voz declarado,
o áudio é gerado automaticamente a partir da frase `says` e salvo ao lado dos
arquivos do episódio em `<campanha>/transcricao/audio/<ep>_tts_preroll_<sha1>.mp3`.

edge-tts (vozes Microsoft Edge) é usado localmente, sem rede de terceiros além do
catálogo da Microsoft. Não há custo de LLM.
"""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

import edge_tts

VOZ_PADRAO = "en-US-ChristopherNeural"


def _nome_arquivo(ep: str, says: str, voz: str) -> str:
    chave = hashlib.sha1(f"{ep}|{voz}|{says}".encode("utf-8")).hexdigest()[:12]
    return f"{ep}_tts_preroll_{chave}.mp3"


def gerar(c, episode: str, says: str, voz: str | None = None) -> Path | None:
    """Gera o MP3 do pré-roll TTS e retorna o caminho. None se não houver o que falar."""
    if not says:
        return None
    ep = c.episode_id(episode)
    pasta = c.transcricao / "audio"
    pasta.mkdir(parents=True, exist_ok=True)
    voz = voz or VOZ_PADRAO
    saida = pasta / _nome_arquivo(ep, says, voz)
    if saida.exists():
        return saida
    tmp = saida.with_name(saida.name + ".tmp")
    try:
        async def _run():
            communicate = edge_tts.Communicate(says, voice=voz)
            await communicate.save(str(tmp))
        asyncio.run(_run())
        tmp.replace(saida)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)  # type: ignore[attr-defined]
        except Exception:
            pass
        raise
    return saida
