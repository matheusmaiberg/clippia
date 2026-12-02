"""Comando `status`: mostra o progresso de uma campanha/episodio."""
from __future__ import annotations

from pathlib import Path


def _lista(pasta: Path) -> list[str]:
    return sorted(p.name for p in pasta.iterdir() if p.is_dir()) if pasta.exists() else []


def cmd_status(a) -> None:
    from core.paths import Campaign

    c = Campaign.find(a.campaign)

    print(f"=== status: {c.name} ===")
    print(f"  campanha: {c.root}")

    # transcricao
    trans = c.transcricao
    ep_json = trans / f"{a.episode}.json"
    ep_wav = trans / "audio" / f"{a.episode}.wav"
    print(f"\n  transcricao ({trans}):")
    print(f"    episodio.json: {'sim' if ep_json.exists() else 'nao'}")
    print(f"    episodio.wav: {'sim' if ep_wav.exists() else 'nao'}")

    # runs
    runs = c.runs
    if runs.exists():
        run_dirs = [d for d in runs.iterdir() if d.is_dir()]
        print(f"\n  runs ({len(run_dirs)}):")
        for d in sorted(run_dirs, key=lambda p: p.stat().st_mtime, reverse=True)[:5]:
            momento = (d / "moments.json").exists()
            llm_raw = any(d.glob("llm_raw_*.json"))
            llm_input = any(d.glob("llm_input_*.md"))
            print(f"    {d.name}: moments={'sim' if momento else 'nao'}, llm_raw={'sim' if llm_raw else 'nao'}, llm_input={'sim' if llm_input else 'nao'}")
    else:
        print("\n  runs: (nenhum)")

    # cuts
    cuts = c.root / "cuts"
    if cuts.exists():
        cut_dirs = [d for d in cuts.iterdir() if d.is_dir()]
        print(f"\n  cuts ({len(cut_dirs)}):")
        for d in sorted(cut_dirs)[:5]:
            mp4s = list(d.glob("*.mp4"))
            print(f"    {d.name}: {len(mp4s)} mp4")
    else:
        print("\n  cuts: (nenhum)")

    print("\nProximo comando sugerido:")
    if not ep_wav.exists():
        print("  clippia transcribe --campaign <c> --episode <e>")
    elif not any(d.glob("llm_input_*.md") for d in (c.runs.iterdir() if c.runs.exists() else [])):
        print("  clippia llm-prepare --campaign <c> --episode <e> [--batch-min 20]")
    elif not any((d / "moments.json").exists() for d in (c.runs.iterdir() if c.runs.exists() else [])):
        print("  clippia llm-ingest --campaign <c> --episode <e> --run <run_id>")
    else:
        print("  clippia clip --campaign <c> --episode <e> --moment m001 --run <run_id> --name '...'")


def register(sub) -> None:
    sp = sub.add_parser("status", help="mostra o progresso de uma campanha/episodio")
    from core.cliargs import add_campaign_args
    add_campaign_args(sp)
    sp.set_defaults(fn=cmd_status)
