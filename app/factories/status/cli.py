"""Comando `status`: mostra o progresso de uma campanha/episodio."""
from __future__ import annotations

from pathlib import Path


def _lista(pasta: Path) -> list[str]:
    return sorted(p.name for p in pasta.iterdir() if p.is_dir()) if pasta.exists() else []


def cmd_status(a) -> None:
    from core.paths import Campaign
    from core.cliplayout import scan_clips

    c = Campaign.find(a.campaign)
    ep = c.episode_id(getattr(a, "episode", ""))

    print(f"=== status: {c.name} ===")
    print(f"  campanha: {c.root}")

    # transcricao
    trans = c.transcricao
    ep_json = trans / f"{ep}.json"
    ep_wav = trans / "audio" / f"{ep}.wav"
    print(f"\n  transcricao ({trans}):")
    print(f"    episodio.json: {'sim' if ep_json.exists() else 'nao'}")
    print(f"    episodio.wav: {'sim' if ep_wav.exists() else 'nao'}")
    if ep_json.exists():
        try:
            from core import transcript_health
            from factories import stages  # noqa: F401  (registra units)
            h = transcript_health.load(c, ep)
            print(f"    saude: {transcript_health.resumo(h)}")
        except (SystemExit, ValueError, OSError) as e:
            print(f"    saude: nao foi possivel avaliar ({e})")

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

    # cortes - usar cliplayout para listar clipes + estado da saída (clip-review)
    clips = scan_clips(c.root)
    if clips:
        # Estados das saídas via clip-review (derivado: aprovado/rejeitado/desatualizado/postado/rascunho)
        try:
            from factories.edit.api import review as RV
            revisoes = {e["saida"]: e for e in RV.gerar_revisoes(c)}
        except Exception:
            revisoes = {}
        print(f"\n  cuts ({len(clips)}):")
        for cr in clips[:5]:
            mp4s = sorted(cr.folder.glob("*.mp4"))
            estados = []
            for mp4 in mp4s:
                saida = mp4.stem
                rev = revisoes.get(saida)
                if rev:
                    estados.append(f"{saida}={rev['estado']}")
                else:
                    estados.append(f"{saida}=rascunho")
            est_txt = " | ".join(estados) if estados else "sem mp4"
            print(f"    {cr.folder.name}: {len(mp4s)} mp4  [{est_txt}]")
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
