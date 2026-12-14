"""Comando `scraper project`: shim fino sobre `app/scraper/` (F3).

Forma v1 (ruling do controlador): lê o snapshot exportado do collector
(`{queries, inner_text, links, url, captured_at}`), roda o parser e os
writers na pasta da campanha resolvida por `Campaign.find`. A forma por URL
(RF12) depende do adaptador live do browser (smoke/F10) e fica fora daqui —
browser nenhum é dirigido de dentro do Python. `--dry-run` é relatório de
diff planejado com zero escrita na campanha (nem journal).

Rollback (fix round 1, I3): antes de qualquer escrita real, um journal é
gravado em `<campanha>/.clippia/scraper/runs/<run_id>/` com backup (bytes)
dos arquivos-alvo — ou a marca de ausência — mais `manifesto.json`.
`--rollback <run_id>` restaura bytes e apaga o que o run criou.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime
from pathlib import Path

_ALVOS_JOURNAL = (
    ".clippia/campanha.json",
    "documentos/fontes.yaml",
    "documentos/campanha.md",
    "documentos/REGRAS.md",
    "documentos/REGRAS.scraper.md",
)


def _carregar_snapshot(caminho: str) -> dict:
    p = Path(caminho)
    try:
        dados = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"scraper project: snapshot ilegível ({p}): {exc}") from exc
    if not isinstance(dados, dict):
        raise SystemExit(f"scraper project: snapshot deve ser um objeto JSON: {p}")
    faltando = [k for k in ("queries", "captured_at") if not dados.get(k)]
    if faltando:
        raise SystemExit(
            f"scraper project: snapshot sem {', '.join(faltando)} "
            "(esperado {queries, inner_text, links, url, captured_at})"
        )
    consultas = dados["queries"]
    if not isinstance(consultas, dict):
        raise SystemExit("scraper project: snapshot.queries deve ser um objeto")
    # I4: objeto único (golden cru) vira lista de 1; lista exige só dicts.
    # Escalar/não-dict é erro nomeado — nunca embrulhar e deixar o parser ignorar.
    normalizadas: dict[str, list] = {}
    for chave, valor in consultas.items():
        if isinstance(valor, dict):
            normalizadas[chave] = [valor]
        elif isinstance(valor, list) and all(isinstance(item, dict) for item in valor):
            normalizadas[chave] = list(valor)
        else:
            tipo = type(valor).__name__
            raise SystemExit(
                f"scraper project: snapshot.queries[{chave!r}] deve ser objeto ou "
                f"lista de objetos (veio {tipo}); nada foi escrito"
            )
    dados["queries"] = normalizadas
    return dados


def _escrever_bytes_atomico(path: Path, dados: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("xb") as fh:
            fh.write(dados)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _runs_dir(root: Path) -> Path:
    return root / ".clippia" / "scraper" / "runs"


def _gravar_manifesto(journal: Path, manifesto: dict) -> None:
    from core.atomicio import write_text

    write_text(journal / "manifesto.json", json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n")


def _criar_journal(root: Path) -> tuple[str, Path, dict]:
    """Backup dos alvos (bytes ou ausência) + manifesto, antes de qualquer escrita do run."""
    run_id = f"{datetime.now().astimezone():%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    journal = _runs_dir(root) / run_id
    journal.mkdir(parents=True, exist_ok=False)
    arquivos: list[dict] = []
    for i, rel in enumerate(_ALVOS_JOURNAL):
        alvo = root / rel
        if alvo.is_file():
            dados = alvo.read_bytes()
            backup = f"backup-{i:02d}"
            _escrever_bytes_atomico(journal / backup, dados)
            arquivos.append(
                {"caminho": rel, "existia": True, "backup": backup,
                 "sha1_antes": hashlib.sha1(dados).hexdigest()}
            )
        else:
            arquivos.append(
                {"caminho": rel, "existia": False, "backup": None, "sha1_antes": None}
            )
    documentos = root / "documentos"
    manifesto = {
        "run_id": run_id,
        "criado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
        "arquivos": arquivos,
        "documentos_antes": sorted(p.name for p in documentos.iterdir() if p.is_file())
        if documentos.is_dir() else [],
    }
    _gravar_manifesto(journal, manifesto)
    return run_id, journal, manifesto


def _registrar_sidecars_novos(root: Path, journal: Path, manifesto: dict) -> None:
    """Sidecars sufixados criados pelo run entram no manifesto como ausentes-antes."""
    documentos = root / "documentos"
    if not documentos.is_dir():
        return
    conhecidos = {a["caminho"] for a in manifesto["arquivos"]}
    antes = set(manifesto.get("documentos_antes", []))
    novos = []
    for p in sorted(documentos.glob("REGRAS.scraper*.md")):
        rel = p.relative_to(root).as_posix()
        if rel not in conhecidos and p.name not in antes:
            novos.append({"caminho": rel, "existia": False, "backup": None, "sha1_antes": None})
    if novos:
        manifesto["arquivos"].extend(novos)
        _gravar_manifesto(journal, manifesto)


def _rollback(root: Path, run_id: str, *, dry_run: bool = False) -> dict:
    """Restaura o journal: repõe bytes dos existentes, apaga os criados pelo run."""
    if (
        not run_id or run_id in {".", ".."}
        or "/" in run_id or "\\" in run_id or ".." in Path(run_id).parts
    ):
        raise SystemExit(f"scraper project --rollback: run_id inválido: {run_id!r}")
    journal = _runs_dir(root) / run_id
    manifesto_p = journal / "manifesto.json"
    if not manifesto_p.is_file():
        raise SystemExit(
            f"scraper project --rollback: run {run_id!r} não encontrado em {_runs_dir(root)}"
        )
    try:
        manifesto = json.loads(manifesto_p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"scraper project --rollback: manifesto ilegível ({manifesto_p}): {exc}") from exc
    entradas = manifesto.get("arquivos") if isinstance(manifesto, dict) else None
    if not isinstance(entradas, list):
        raise SystemExit(f"scraper project --rollback: manifesto sem lista de arquivos: {manifesto_p}")
    # Pré-validação inteira antes de tocar em qualquer arquivo.
    for entrada in entradas:
        rel = entrada.get("caminho") if isinstance(entrada, dict) else None
        if not isinstance(rel, str) or Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise SystemExit(f"scraper project --rollback: caminho inválido no manifesto: {rel!r}")
        if entrada.get("existia"):
            backup = journal / str(entrada.get("backup") or "")
            if not entrada.get("backup") or not backup.is_file():
                raise SystemExit(
                    f"scraper project --rollback: backup ausente para {rel} em {journal}"
                )
    restaurados: list[str] = []
    removidos: list[str] = []
    for entrada in reversed(entradas):
        rel = entrada["caminho"]
        alvo = root / rel
        if entrada.get("existia"):
            if not dry_run:
                _escrever_bytes_atomico(alvo, (journal / entrada["backup"]).read_bytes())
            restaurados.append(rel)
        elif alvo.is_file():
            if not dry_run:
                alvo.unlink()
            removidos.append(rel)
    return {"run_id": run_id, "restaurados": restaurados, "removidos": removidos}


def cmd_project(a) -> dict:
    """Roda parse_campaign + os 3 writers do scraper na pasta da campanha (ou --rollback)."""
    from core.paths import Campaign

    campanha = Campaign.find(a.campaign)
    root = campanha.root
    dry_run = bool(getattr(a, "dry_run", False))

    rollback = getattr(a, "rollback", None)
    if rollback:
        resultado = _rollback(root, str(rollback), dry_run=dry_run)
        print(f"=== scraper project --rollback {resultado['run_id']}{' [dry-run]' if dry_run else ''} ===")
        print(f"  campanha: {root}")
        for rel in resultado["restaurados"]:
            print(f"  restaurado: {rel}")
        for rel in resultado["removidos"]:
            print(f"  removido (criado pelo run): {rel}")
        return {"campanha": str(root), "rollback": resultado["run_id"], "dry_run": dry_run, **resultado}

    if not getattr(a, "snapshot", None):
        raise SystemExit("scraper project: --snapshot é obrigatório (exceto com --rollback)")

    from scraper.parse.campaign import parse_campaign
    from scraper.parse.episodes import extract_episode_refs, merge_episode_refs
    from scraper.writers.campanha_json import merge_hashtags
    from scraper.writers.fontes import merge_fontes
    from scraper.writers.regras_md import write_projections

    snap = _carregar_snapshot(a.snapshot)
    try:
        parsed = parse_campaign(
            snap["queries"],
            url=snap.get("url") or None,
            captured_at=str(snap["captured_at"]),
            inner_text=str(snap.get("inner_text") or ""),
            links=snap.get("links") or (),
            # Fix round 1 (I1): replay re-extrai os episódios dos briefs que o
            # collector gravou no snapshot — sem isto o merge_fontes recebia [].
            episodes=merge_episode_refs(
                [
                    extract_episode_refs(
                        str(b.get("text") or ""), origin=str(b.get("origin") or "")
                    )
                    for b in snap.get("briefs") or []
                    if isinstance(b, dict)
                ]
            ),
        )
    except ValueError as exc:
        raise SystemExit(f"scraper project: snapshot não virou campanha: {exc}") from exc
    campaign = parsed.campaign

    run_id = None
    journal = None
    manifesto = None
    if not dry_run:
        run_id, journal, manifesto = _criar_journal(root)
        print(f"  journal: {journal} (rollback: clippia scraper project --campaign {a.campaign} --rollback {run_id})")

    hashtags = merge_hashtags(root, campaign.briefing.caption_hashtags, dry_run=dry_run)
    fontes = merge_fontes(root, campaign.episodes, dry_run=dry_run)
    projecoes = write_projections(root, campaign, dry_run=dry_run)
    if journal is not None and manifesto is not None:
        _registrar_sidecars_novos(root, journal, manifesto)

    prefixo = "[dry-run] " if dry_run else ""
    print(f"=== scraper project: {campaign.title} ({campaign.external_id}) ===")
    print(f"  {prefixo}campanha: {root}")
    print(f"  {prefixo}hashtags_base +{hashtags.added} -> {hashtags.path}")
    print(f"  {prefixo}fontes +{fontes.added} (já presentes: {fontes.skipped}) -> {fontes.path}")
    print(f"  {prefixo}campanha.md{' (mudaria)' if projecoes.campanha_changed else ''} -> {projecoes.campanha_path}")
    print(
        f"  {prefixo}REGRAS ({projecoes.regras_mode})"
        f"{' (mudaria)' if projecoes.regras_changed else ''} -> {projecoes.regras_path}"
    )
    for aviso in projecoes.warnings:
        print(f"  AVISO: {aviso}")
    for codigo in campaign.warnings:
        print(f"  warning_parse: {codigo}")
    return {
        "campanha": str(root),
        "titulo": campaign.title,
        "external_id": campaign.external_id,
        "dry_run": dry_run,
        "run_id": run_id,
        "journal": str(journal) if journal else None,
        "hashtags_adicionadas": hashtags.added,
        "hashtags_base": hashtags.hashtags,
        "fontes_adicionados": fontes.added,
        "fontes_ja_presentes": fontes.skipped,
        "fontes_criado": fontes.created,
        "campanha_md": str(projecoes.campanha_path),
        "campanha_md_mudou": projecoes.campanha_changed,
        "regras": str(projecoes.regras_path),
        "regras_mode": projecoes.regras_mode,
        "regras_mudou": projecoes.regras_changed,
        "warnings": projecoes.warnings,
        "warnings_parse": list(campaign.warnings),
    }


def register(sub) -> None:
    sp = sub.add_parser(
        "scraper",
        help="scraper desacoplado (app/scraper/): projeta snapshot do collector na campanha",
    )
    subs = sp.add_subparsers(dest="scraper_cmd", required=True)
    pp = subs.add_parser(
        "project",
        help="snapshot exportado -> parse_campaign + writers (hashtags/fontes/REGRAS) na campanha",
    )
    pp.add_argument("--campaign", required=True, help="apelido da campanha em settings/campaigns.yaml")
    pp.add_argument(
        "--snapshot",
        required=False,
        default=None,
        help="JSON do collector: {queries, inner_text, links, url, captured_at} (obrigatório, exceto com --rollback)",
    )
    pp.add_argument(
        "--rollback",
        metavar="RUN_ID",
        default=None,
        help="restaura o journal do run (bytes dos arquivos-alvo; criado pelo run é apagado)",
    )
    pp.add_argument("--dry-run", action="store_true", help="só o relatório de diff; zero escrita na campanha (nem journal)")
    pp.set_defaults(fn=cmd_project)
