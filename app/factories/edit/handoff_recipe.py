"""Decisão de receita do handoff: congelada da versão vence a viva.

Puro/testável: quem lê YAML e chama `recipe.load` é o chamador (`cmd_handoff`);
este módulo só decide e devolve avisos nomeados.
"""
from __future__ import annotations

from pathlib import Path


def _fps(recipe: dict) -> float:
    try:
        return float((recipe.get("canvas") or {}).get("fps", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def _eh_receita(d: dict) -> bool:
    return isinstance(d, dict) and bool(d.get("name") or d.get("speed") is not None or d.get("canvas"))


def resolver_receita_handoff(spec: dict, snapshot_path: Path, carregar_viva,
                             ler_snapshot=None) -> tuple[dict, list[str]]:
    """Congelada (snapshot da versão) vence; sem snapshot legível, viva + overrides do spec.

    - `carregar_viva`: callable(overrides: dict) -> receita resolvida
      (o chamador faz `recipe.load(name, merge_recipe_overrides(defaults, spec.overrides))`).
    - `ler_snapshot`: callable(path) -> dict|None; default lê YAML estrito via core.yamlstrict.
    Retorna (receita_vencedora, avisos).
    """
    overrides = dict(spec.get("overrides") or {})
    avisos: list[str] = []
    congelada = None
    snap = Path(snapshot_path) if snapshot_path else None
    if snap is not None and snap.is_file():
        if ler_snapshot is not None:
            try:
                congelada = ler_snapshot(snap)
            except Exception:
                congelada = None
        else:
            try:
                from core import yamlstrict as YS
                congelada = YS.load_file(snap)
            except Exception:
                congelada = None
        if not _eh_receita(congelada or {}):
            avisos.append(f"snapshot de receita ilegível ({snap}); usando a receita viva")
            congelada = None
    if congelada is not None:
        viva = carregar_viva(overrides)
        if _fps(congelada) != _fps(viva) or float(congelada.get("speed", 1.0) or 1.0) != float(viva.get("speed", 1.0) or 1.0):
            avisos.append("receita congelada da versão difere da viva atual (fps/speed); usando a congelada")
        else:
            avisos.append("usando receita congelada da versão")
        return congelada, avisos
    return carregar_viva(overrides), avisos


def receita_vencedora(spec: dict, vdir: Path, carregar_viva, destino: str = "") -> tuple[dict, list[str]]:
    """Atalho sobre `recipe_snapshot_path(vdir)` — usado pelo cmd_handoff."""
    from core.cliplayout import recipe_snapshot_path
    return resolver_receita_handoff(spec, recipe_snapshot_path(Path(vdir)), carregar_viva)
