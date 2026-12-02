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


def cmd_doctor(_a) -> None:
    problemas: list[str] = []
    ok: list[str] = []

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

    print("=== clippia doctor ===")
    for o in ok:
        print(f"  [OK] {o}")
    for p in problemas:
        print(f"  [FALHA] {p}")
    print()
    if problemas:
        print("Corrija as falhas acima antes de usar comandos de IA ou renderizacao.")
        raise SystemExit(1)
    print("Ambiente OK. Pode seguir.")


def register(sub) -> None:
    sp = sub.add_parser("doctor", help="verifica ambiente: ffmpeg, yt-dlp e OPENROUTER_API_KEY")
    sp.set_defaults(fn=cmd_doctor)
