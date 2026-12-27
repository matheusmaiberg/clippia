"""Handoff do episódio (``documentos/handoff-<ep>.md``, em inglês).

Relato determinístico para a IA repassar ao usuário: onde está cada artefato
(caminho absoluto), como o pipeline foi configurado (valor efetivo + fonte) e
o que dá para mudar (knob → efeito → onde muda). Nunca executa nada: passos
manuais (``gatilhos-approve``, ``clip-review``, postagem com --confirm) são
listados como próximos passos do usuário, jamais rodados daqui.

Gerado pelo comando ``clippia handoff-ep`` e, em best-effort, ao fim de
``clippia workflow run`` (falha aqui só avisa; nunca derruba o run).
"""
from __future__ import annotations

from pathlib import Path

from core.atomicio import write_text
from core.paths import Campaign


def _rel(c, p: Path) -> str:
    try:
        return str(Path(p).resolve())
    except OSError:
        return str(p)


def _existe(p: Path) -> str:
    return "present" if Path(p).exists() else "missing"


def _run_do_ep(c, ep: str) -> Path | None:
    """Run _swarm mais recente cujo run.json é deste episódio (mesma regra do workflow)."""
    from core.atomicio import read_json
    runs = getattr(c, "runs", None)
    if runs is None or not Path(runs).is_dir():
        return None
    candidatos = []
    for d in sorted(Path(runs).glob("*_swarm")):
        if not d.is_dir():
            continue
        try:
            doc = read_json(d / "run.json")
        except Exception:
            continue
        if isinstance(doc, dict) and str(doc.get("episode") or "") == ep:
            candidatos.append(d)
    return candidatos[-1] if candidatos else None


def coletar(c, ep: str, linhas: list[dict]) -> dict:
    """Coleta (sem escrever) artefatos, estados de fase e config efetiva do episódio.

    `linhas` vem do chamador (o cli do workflow, dono de `_linhas`): esta factory
    não importa `cli` (guarda test_g94) nem factories — só core.
    """
    from core import sources
    from core.settings import load as _load_settings
    try:
        video_ep = str(sources.escolher(c, ep).arquivo)
    except Exception:
        video_ep = _rel(c, c.bruto)
    estados = {l["fase"]: l["estado"] for l in linhas}
    eng = _load_settings().engines
    camp_name = getattr(c, "name", "") or ""
    audio_dir = c.transcricao / "audio"
    run = _run_do_ep(c, ep)
    hl_jpg = audio_dir / "highlights.jpg"
    hl_json = audio_dir / "highlights.json"
    hl_ep_jpg = audio_dir / f"highlights-{ep}.jpg"
    hl_ep_json = audio_dir / f"highlights-{ep}.json"
    if hl_ep_jpg.exists():
        hl_jpg, hl_json = hl_ep_jpg, hl_ep_json
    return {
        "campaign": camp_name,
        "episode": ep,
        "root": _rel(c, c.root),
        "fases": estados,
        "engines": {
            "whisper_model": eng.whisper_model,
            "whisper_threads": eng.whisper_threads,
            "whisper_block_s": eng.whisper_block_s,
            "sheets_per_minute": eng.sheets_per_minute,
            "sheets_top_k": eng.sheets_top_k,
        },
        "artefatos": {
            "video (bruto/, read-only)": _rel(c, Path(video_ep)),
            "transcript json": _rel(c, c.transcript(ep)),
            "transcript srt": _rel(c, c.transcricao / f"{ep}.srt"),
            "transcript txt": _rel(c, c.transcricao / f"{ep}.txt"),
            "audio wav": _rel(c, c.audio(ep)),
            "moments.md": _rel(c, c.documentos / "moments.md"),
            "highlights sheet (jpg)": _rel(c, hl_jpg),
            "highlights manifest (json)": _rel(c, hl_json),
            "swarm run": _rel(c, run) if run else "(none for this episode)",
            "swarm moments.json": _rel(c, run / "moments.json") if run else "(none)",
        },
    }


def montar_md(dados: dict) -> str:
    """Markdown em inglês (handoff é para o usuário ler; texto de tela de clipe é regra separada)."""
    ep = dados["episode"]
    eng = dados["engines"]
    L = [
        f"# Episode handoff — {dados['campaign']} / {ep}",
        "",
        f"Campaign root: `{dados['root']}`",
        "",
        "## Where everything is",
        "",
        "| Artifact | Path | Status |",
        "|---|---|---|",
    ]
    for nome, caminho in dados["artefatos"].items():
        status = _existe(Path(caminho)) if caminho.startswith(("C:", "/", "\\")) else "—"
        L.append(f"| {nome} | `{caminho}` | {status} |")
    L += ["", "## Pipeline phase states", "", "| Phase | State |", "|---|---|"]
    for fase, estado in dados["fases"].items():
        L.append(f"| {fase} | {estado} |")
    pm = eng["sheets_per_minute"]
    L += [
        "",
        "## Effective configuration (value — source)",
        "",
        f"- Whisper model: `{eng['whisper_model']}` — settings/engines.yaml `whisper.model` (CLI `--model` wins)",
        f"- Whisper threads: `{eng['whisper_threads']}` — settings/engines.yaml `whisper.threads` (CLI `--threads` wins)",
        f"- Whisper block: `{eng['whisper_block_s']}s` — settings/engines.yaml `whisper.block_s` (CLI `--block` wins)",
        f"- Highlights density: `{pm if pm is not None else 'top-K global'}` — "
        + ("settings/engines.yaml `sheets.highlights_per_minute` (CLI `--per-minute` wins)"
           if pm is not None else "settings/engines.yaml `sheets.highlights_per_minute` is null (top-K mode)"),
        f"- Highlights top-K: `{eng['sheets_top_k']}` — settings/engines.yaml `sheets.highlights_top_k` (CLI `--top-k` wins)",
        "- Swarm dimensioning: `swarm.json` defaults, overridden by `campanha.json` `swarm.dimensionamento`, per-run via `swarm run --set chave=valor` (CLI wins); effective values land in run.json",
        "",
        "## Knobs you can change",
        "",
        "| Knob | Effect | Where to change |",
        "|---|---|---|",
        "| whisper.model | transcription quality/speed | settings/engines.yaml or `clippia transcribe --model X` |",
        "| whisper.threads | Whisper CPU threads | settings/engines.yaml or `--threads` |",
        "| whisper.block_s | resumable block size | settings/engines.yaml or `--block` |",
        "| sheets.highlights_per_minute | frames/minute on the highlights sheet (best score per bucket) | settings/engines.yaml or `clippia highlights --per-minute N` |",
        "| sheets.highlights_top_k | global top-K when per-minute is off | settings/engines.yaml or `--top-k` |",
        "| swarm --set | chapters/windows/notes batching, measures | `clippia swarm run --set chave=valor` or campanha.json |",
        "| swarm --until / --t-min / --provider / --session-limit | run extent and LLM budget | `clippia swarm run` flags |",
        "",
        "## Next steps (yours — the AI never runs these)",
        "",
        "1. Approve triggers (user-only): `clippia gatilhos-approve --campaign " + dados["campaign"] + "`",
        "2. Pick moment ids in `documentos/moments.md`, then `clippia workflow make --ids <ids> --campaign "
        + dados["campaign"] + " --episode " + ep + "` (Concat is the main editing path; swarm make is on-demand legacy)",
        "3. Review outputs yourself: `clippia clip-review --campaign " + dados["campaign"] + "` (user-only)",
        "4. Post only after your OK: `clippia post-upload --campaign " + dados["campaign"] + " --clip <C##>` (dry-run first)",
        "",
    ]
    return "\n".join(L)


def gerar(c, ep: str, linhas: list[dict] | None = None) -> Path:
    """Gera documentos/handoff-<ep>.md atomicamente (via write_text do core) e devolve o caminho."""
    if linhas is None:
        linhas = []
    dados = coletar(c, ep, linhas)
    out = c.documentos / f"handoff-{ep}.md"
    write_text(out, montar_md(dados))
    return out


def hook_best_effort(c, ep: str, linhas: list[dict] | None = None) -> None:
    """Best-effort: falha só avisa (print), nunca levanta — o handoff não derruba o run."""
    try:
        gerar(c, ep, linhas)
    except SystemExit as e:
        print(f"[handoff] aviso: hook ignorado: {e}")
    except Exception as e:
        print(f"[handoff] aviso: hook ignorado: {type(e).__name__}: {e}")
