"""Gate §4.3 do workflow status (Fase 3 PRD workflow-pendencias): aponta o
`PENDENCIAS.md` de cada versão em `cortes/` e resume o veredito já calculado pela
Fase 1 (`factories/edit/pendencias._gate`) — só leitura de arquivo, sem importar
factories (grade G94 do workflow) e sem aprovar/render nada: reporta o gate."""
from __future__ import annotations

import re
from pathlib import Path

_RE_PRONTO = re.compile(r"pronto_para_revisao_humana:\s*\*\*(sim|nao)\*\*")
_RE_ACAO = re.compile(r"proxima_acao:\s*`([^`]*)`")
_RE_BLOQUEIOS = re.compile(r"^- bloqueios: (.+)$", re.M)
_RE_CHECK = re.compile(r"^- \[(x| )\] `([^`]+)`", re.M)
_RE_TITULO = re.compile(r"^# PENDENCIAS — (.+?)\s*$", re.M)


def _rotulo(p: Path, cortes: Path) -> str:
    try:
        rel = p.relative_to(cortes).parent.as_posix()
    except ValueError:
        rel = p.parent.name
    return rel


def _parse(p: Path, cortes: Path) -> dict:
    ent = {"clip": _rotulo(p, cortes), "arquivo": str(p), "pronto": False,
           "veredito": "não", "motivo": "", "proxima_acao": None}
    try:
        texto = p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        ent["motivo"] = f"PENDENCIAS.md ilegível ({type(e).__name__}); regenere com clippia clip-pendencias"
        return ent
    m = _RE_TITULO.search(texto)
    if m:
        ent["clip"] = m.group(1).strip()
    m = _RE_ACAO.search(texto)
    ent["proxima_acao"] = m.group(1) if m else None
    checks = _RE_CHECK.findall(texto)
    ok = sum(1 for marca, _ in checks if marca == "x")
    falhos = [cid for marca, cid in checks if marca != "x"]
    m = _RE_BLOQUEIOS.search(texto)
    bloqueios = m.group(1).strip() if m else ""
    m = _RE_PRONTO.search(texto)
    if m is None:
        ent["motivo"] = ("PENDENCIAS.md sem linha pronto_para_revisao_humana "
                         "(ilegível/desatualizado; regenere com clippia clip-pendencias)")
        return ent
    pf = p.parent / "preflight.md"
    if pf.is_file() and pf.stat().st_mtime > p.stat().st_mtime:
        ent["motivo"] = ("desatualizado: preflight.md mais novo que pendencias.md "
                         "(regenere com clippia clip-pendencias)")
        if bloqueios:
            ent["motivo"] += f"; bloqueios: {bloqueios}"
        return ent
    if m.group(1) == "sim":
        ent["pronto"] = True
        ent["veredito"] = "sim"
        ent["motivo"] = f"checks do gate ok ({ok}/{len(checks)})" if checks else "gate ok no PENDENCIAS.md"
    else:
        ent["motivo"] = bloqueios or (f"checks falhos: {', '.join(falhos)}" if falhos else "gate não ok no PENDENCIAS.md")
    return ent


def gate(c) -> list[dict]:
    """Veredito por versão a partir de `cortes/**/pendencias.md`; nunca levanta."""
    cortes = getattr(c, "cortes", None)
    if cortes is None:
        return []
    cortes = Path(cortes)
    if not cortes.is_dir():
        return []
    try:
        arquivos = sorted(cortes.glob("**/pendencias.md"), key=str)
    except OSError:
        return []
    if arquivos:
        saida = []
        for p in arquivos:
            try:
                saida.append(_parse(p, cortes))
            except Exception as e:      # leitura extra nunca derruba o status
                saida.append({"clip": _rotulo(p, cortes), "arquivo": str(p), "pronto": False, "veredito": "não",
                              "motivo": f"PENDENCIAS.md ilegível ({type(e).__name__}); regenere com clippia clip-pendencias",
                              "proxima_acao": None})
        return saida
    specs = list(cortes.glob("**/clip.yaml")) + list(cortes.glob("**/clip.json"))
    if specs:
        return [{"clip": "(campanha)", "arquivo": str(cortes / "**" / "pendencias.md"), "pronto": False,
                 "veredito": "não",
                 "motivo": "sem PENDENCIAS.md (gate não calculável; gere com `clippia workflow make` ou `clippia clip-pendencias`)",
                 "proxima_acao": None}]
    return []
