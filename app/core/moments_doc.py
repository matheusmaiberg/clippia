"""Resolução única de momento: qual `runs/*/moments.json` responde por um id (`m001`) e quais runs valem por episódio.
Regra: run indicado, senão o mais recente que contém o id."""
from __future__ import annotations

from pathlib import Path

from core.atomicio import read_json
from core.paths import Campaign


def resolver(c: Campaign, id: str, run: str | None = None) -> tuple[str, dict]:
    """-> (nome do run, momento). `run` indicado manda; sem ele vale o run mais recente que tem o id (R9: id estável)."""
    if run:
        m = next((m for m in read_json(c.runs / run / "moments.json")["moments"] if m["id"] == id), None)
        if m is None:
            raise SystemExit(f"momento {id} não existe em {run}")
        return run, m
    for rp in sorted(c.runs.glob("*/moments.json"), reverse=True):
        m = next((x for x in read_json(rp)["moments"] if x.get("id") == id), None)
        if m is not None:
            return rp.parent.name, m
    raise SystemExit(f"momento {id} não existe em nenhum run; informe --run <nome>")


def ultimo_run_por_episodio(c: Campaign) -> dict[str, Path]:
    """Último run COM `moments.json` de cada episódio (lê `run.json`); runs sem episódio gravado são ignorados."""
    out: dict[str, Path] = {}
    for d in sorted(c.runs.glob("*_swarm")) if c.runs.exists() else []:
        if not (d / "moments.json").is_file() or not (d / "run.json").is_file():
            continue
        try:
            ep = str(read_json(d / "run.json").get("episode") or "")
        except Exception:
            continue
        if ep:
            out[ep] = d                                     # ordem crescente: o último vence
    return out
