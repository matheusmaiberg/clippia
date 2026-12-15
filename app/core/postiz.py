"""Transporte Postiz único: shim `.cmd`, subprocesso, JSON tolerante e grupo.

Só o mecânico mora aqui; cada chamador mapeia erros para o seu vocabulário
(postsend -> SystemExit, scraper -> PostizUnavailable/warnings). O retry de
upload continua no chamador.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Mapping


def norm(texto: object) -> str:
    """Só [a-z0-9] minúsculo (a normalização histórica dos dois lados)."""
    return re.sub(r"[^a-z0-9]", "", str(texto).lower())


def command_for_shim(exe: str) -> list[str]:
    """No Windows o `postiz` é um shim `.cmd` (pnpm) que o cmd.exe usa para quebrar aspas e espaços do `--settings` JSON: chama o `node` direto no `index.js` que o shim aponta."""
    if exe.lower().endswith(".cmd") and Path(exe).is_file() and shutil.which("node"):
        m = re.search(r'"%~dp0[\\/]([^"]+index\.js)"', Path(exe).read_text(encoding="utf-8", errors="replace"))
        if m and (Path(exe).parent / m.group(1)).is_file():
            return [shutil.which("node"), str(Path(exe).parent / m.group(1))]
    return [exe]


def run_postiz(args, *, runner: Callable[..., Any] | None = None, exe: str = "postiz", timeout: int = 600, comando=None):
    """Executa o binário `postiz` uma vez. ``runner`` injetável (seam de teste);
    ``comando`` troca o resolvedor do shim (default: command_for_shim)."""
    resolvido = shutil.which(exe) or exe
    cmd = [*(comando or command_for_shim)(resolvido), *[str(a) for a in args]]
    return (runner or subprocess.run)(
        cmd, capture_output=True, text=True, encoding="utf-8", timeout=timeout
    )


def extract_json(txt: str):
    """Primeiro JSON (`{`/`[`) de `txt` via raw_decode: tolera texto antes E depois.

    Levanta ValueError se não há JSON ou ele é ilegível.
    """
    candidatos = [k for k in (txt.find("{"), txt.find("[")) if k >= 0]
    if not candidatos:
        raise ValueError("postiz não devolveu JSON")
    valor, _ = json.JSONDecoder().raw_decode(txt[min(candidatos):])
    return valor


def matching_groups(groups, configured: str, fallback_name: str) -> list[dict[str, Any]]:
    """Grupos que casam: configurado por id exato ou nome normalizado;
    sem configurado, só o nome normalizado do fallback."""
    configurado = str(configured or "").strip()
    normalizados = [
        {"id": str(g.get("id", "")), "name": str(g.get("name", ""))}
        for g in groups
        if isinstance(g, Mapping)
    ]
    if configurado:
        alvo = norm(configurado)
        return [g for g in normalizados if g["id"] == configurado or norm(g["name"]) == alvo]
    alvo = norm(str(fallback_name or "").strip())
    return [g for g in normalizados if norm(g["name"]) == alvo]


def resolve_group(groups, configured: str, fallback_name: str) -> tuple[str, str | None]:
    """(group_id, error_code|None) puro. Códigos: sem_fonte, nao_encontrado, ambiguo."""
    configurado = str(configured or "").strip()
    fallback = str(fallback_name or "").strip()
    if not configurado and not fallback:
        return "", "sem_fonte"
    matches = matching_groups(groups, configurado, fallback)
    if not matches:
        return "", "nao_encontrado"
    if len(matches) > 1:
        return "", "ambiguo"
    return matches[0]["id"], None
