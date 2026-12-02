"""Comando `runs [--list]` (ou `runs list`): lista os runs/<id>/ de uma campanha/episodio.

Mostra, para cada run: timestamp, rótulo e quais estágios já concluíram
(moments.json existe? llm_raw preenchido? llm_input gerado?). Marca o último
run (mais recente) e imprime o comando pronto para reusá-lo, de modo que o
usuário não precise decorar o run_id.
"""
from __future__ import annotations

import argparse
from pathlib import Path


def _rotulo_run(d: Path) -> tuple[str, str]:
    """run_id (YYYYMMDD-HHMMSS_rotulo) -> (timestamp, rotulo)."""
    nome = d.name
    if "_" in nome:
        ts, rotulo = nome.split("_", 1)
    else:
        ts, rotulo = nome, ""
    return ts, rotulo


def _estagios(d: Path) -> dict[str, bool]:
    """Quais estágios já concluíram neste run."""
    return {
        "moments": (d / "moments.json").exists(),
        "llm_raw": (d / "llm_raw.json").exists() or bool(list(d.glob("llm_raw_*.json"))),
        "llm_input": bool(list(d.glob("llm_input_*.md"))),
    }


def cmd_runs(a) -> None:
    from core.paths import Campaign

    c = Campaign.find(a.campaign)
    runs_dir = c.runs

    print(f"=== runs: {c.name}/{a.episode} ===")
    if not runs_dir.exists():
        print(f"\n  {runs_dir}: (nenhuma pasta de runs ainda)")
        print("  Gere um run primeiro, p. ex.: clippia llm-prepare --campaign ... --episode ...")
        return {"runs": [], "ultimo": None, "campanha": c.name, "episodio": a.episode}

    run_dirs = [d for d in runs_dir.iterdir() if d.is_dir()]
    run_dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)

    if not run_dirs:
        print("\n  runs: (nenhum)")
        return {"runs": [], "ultimo": None, "campanha": c.name, "episodio": a.episode}

    print(f"\n  runs ({len(run_dirs)}):")
    saidas: list[dict] = []
    for d in run_dirs:
        ts, rotulo = _rotulo_run(d)
        est = _estagios(d)
        marca = "  (ultimo)" if d is run_dirs[0] else ""
        print(
            f"  {ts}  {rotulo:<14} "
            f"momentos={'sim' if est['moments'] else 'nao':<4} "
            f"llm_raw={'sim' if est['llm_raw'] else 'nao':<4} "
            f"llm_input={'sim' if est['llm_input'] else 'nao'}{marca}"
        )
        saidas.append({
            "run": d.name, "timestamp": ts, "rotulo": rotulo,
            "moments": est["moments"], "llm_raw": est["llm_raw"], "llm_input": est["llm_input"],
            "ultimo": d is run_dirs[0],
        })

    ultimo = run_dirs[0]
    print(f"\n  Último run: {ultimo.name}")
    print(f"    clippia llm-ingest --campaign {c.name} --episode {a.episode} --run {ultimo.name}")
    return {"runs": saidas, "ultimo": ultimo.name, "campanha": c.name, "episodio": a.episode}


def register(sub) -> None:
    sp = sub.add_parser("runs", help="lista os runs de uma campanha/episodio e ajuda a recuperar o run_id")
    from core.cliargs import add_campaign_args
    add_campaign_args(sp)
    sp.add_argument("--list", action="store_true", help="lista os runs (comportamento padrão)")
    sp.add_argument("acao", nargs="?", default="list", choices=["list"], help=argparse.SUPPRESS)
    sp.set_defaults(fn=cmd_runs)
