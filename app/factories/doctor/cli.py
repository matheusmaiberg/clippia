"""Comando `doctor`: verifica ambiente antes de iniciar qualquer fluxo."""
from __future__ import annotations

import os
import shutil
import subprocess


def _tem(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def _env_ok() -> tuple[bool, str]:
    """Confirma OPENROUTER_API_KEY definida (sem imprimir o valor)."""
    v = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENROUTER_API_KEY_WIN")
    if not v:
        return False, "nao definida"
    return True, "definida (valor oculto)"


def cmd_doctor(a) -> None:
    problemas: list[str] = []
    ok: list[str] = []
    avisos: list[str] = []

    ffmpeg = _tem("ffmpeg")
    ytdlp = _tem("yt-dlp")
    chave, chave_status = _env_ok()

    if ffmpeg:
        ok.append("ffmpeg: instalado")
    else:
        problemas.append("ffmpeg: nao encontrado (instale ffmpeg e adicione ao PATH)")

    if ytdlp:
        ok.append("yt-dlp: instalado")
    else:
        problemas.append("yt-dlp: nao encontrado (instale yt-dlp e adicione ao PATH)")

    if chave:
        ok.append(f"OPENROUTER_API_KEY: {chave_status}")
    else:
        problemas.append("OPENROUTER_API_KEY: nao definida (defina como env global Windows ou VSCode settings)")

    campanha = getattr(a, "campaign", "") or ""
    if campanha:
        try:
            from core.paths import Campaign
            from core import transcript_health
            from factories import stages  # noqa: F401  (registra units)
            c = Campaign.find(campanha)
            h = transcript_health.load(c, c.episode_id(getattr(a, "episode", "")))
            if h is None:
                problemas.append(f"transcricao de {c.name}: ainda nao existe")
            elif h.get("status") == "erro":
                problemas.append(f"transcricao de {c.name}: {transcript_health.resumo(h)}")
            else:
                ok.append(f"transcricao de {c.name}: {transcript_health.resumo(h)}")
        except (SystemExit, ValueError, OSError) as e:
            avisos.append(f"transcricao: nao foi possivel avaliar ({e})")

    print("=== clippia doctor ===")
    for o in ok:
        print(f"  [OK] {o}")
    for p in problemas:
        print(f"  [FALHA] {p}")
    for w in avisos:
        print(f"  [AVISO] {w}")
    print()
    if problemas:
        print("Corrija as falhas acima antes de usar comandos de IA ou renderizacao.")
        raise SystemExit(1)
    print("Ambiente OK. Pode seguir.")


def register(sub) -> None:
    sp = sub.add_parser("doctor", help="verifica ambiente: ffmpeg, yt-dlp, OPENROUTER_API_KEY e transcrição")
    sp.add_argument("--campaign", default="", help="apelido da campanha para checar a transcrição (opcional)")
    sp.add_argument("--episode", default="", help="id do episódio (obrigatório se a campanha tem 2+ lives)")
    sp.set_defaults(fn=cmd_doctor)
