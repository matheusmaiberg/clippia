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

F6: ``project --postiz`` sugere canais (só leitura, nunca grava `postiz`) e
``--folder-art --cover-file <path>`` aplica a arte do Windows na pasta.

O subcomando ``download`` (F5) usa o mesmo replay de episódios: sem
``--confirm`` imprime só o plano + ``plan_sha1`` (zero escrita); com o sha1
confirmado baixa p/ ``bruto/`` via stage próprio (journal + rollback por run).
Nenhum download real roda sem o opt-in explícito do usuário.

F8: ``credentials check --service <nome>`` imprime só o status da credencial
Bitwarden do serviço (``ok`` mascarado / ``vault_locked`` /
``nao_configurado`` / código) a partir dos ids de
``settings/credentials.yaml`` — nunca username completo nem segredo.

F9: ``metrics`` roda o sync de ``/c/submissions`` (provider injetável em
teste/smoke — adaptador browse live pendente, sem provider a chamada
recusa sem escrever) ou o intake de print RF16 (``--print``, sem OCR,
exige ``--confirmed``), e imprime o resumo por campanha. O ``campaign_id``
vem de ``--campaign-id`` ou do ``external_id`` de
``documentos/campanha.yaml`` quando ele existe.

F10: ``tick`` roda a manutenção local da prateleira (``roots.prateleira``)
sempre e, com provider injetável, refresh+descoberta+filtro; sem provider
live só a parte local roda (``skipped_browser_unavailable``).

F11: ``promote <external_id>`` move a pasta aprovada da prateleira p/
``roots.saida/<tipo>/<influenciador>/<campanha>`` (destino do
``decisao.yaml``) com plano+``--confirm <plan_sha1>`` e journal/rollback;
sem ``--confirm`` só imprime o plano. O ``tick`` passa a expurgar as
pastas decididas na manutenção local (``--dry-run`` só relata).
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
    # F6: arte do Windows entra no mesmo journal (rollback apaga/restaura).
    "folder.ico",
    "desktop.ini",
    "identidade/capa.jpg",
    "identidade/capa.png",
    "identidade/capa.webp",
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


def _cfg_campanha(root: Path) -> tuple[dict, str]:
    """campanha.json bruto p/ resolver o grupo Postiz; ilegível = ({}, warning)."""
    p = root / ".clippia" / "campanha.json"
    if not p.is_file():
        return {}, ""
    try:
        dados = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}, "canais_cfg_ilegivel"
    if not isinstance(dados, dict):
        return {}, "canais_cfg_ilegivel"
    return dados, ""


def cmd_project(a, *, postiz_reader=None, attr_runner=None) -> dict:
    """Roda parse_campaign + os 3 writers do scraper na pasta da campanha (ou --rollback).

    F6: `--postiz` sugere canais (leitura real via CliPostizReader; `postiz_reader`
    injetável em teste) sem nunca escrever `postiz` na config; `--folder-art`
    aplica capa/ico/ini via `write_windows_folder` (`attr_runner` injetável),
    desligado em dry-run. Reader/attr injetados são costura de teste, não flag.
    """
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

    folder_art = bool(getattr(a, "folder_art", False))
    cover_file = getattr(a, "cover_file", None)
    if folder_art and not cover_file:
        raise SystemExit(
            "scraper project --folder-art: --cover-file é obrigatório "
            "(arquivo de capa jpeg/png/webp >=640px)"
        )

    if not getattr(a, "snapshot", None):
        raise SystemExit("scraper project: --snapshot é obrigatório (exceto com --rollback)")

    from scraper.writers.campanha_json import merge_hashtags
    from scraper.writers.fontes import merge_fontes
    from scraper.writers.regras_md import write_projections

    snap = _carregar_snapshot(a.snapshot)
    # Replay único (_campanha_do_snapshot): briefs do snapshot + payload_rules;
    # sem isto o merge_fontes recebia [] (fix F4/I1 preservado no helper).
    campaign = _campanha_do_snapshot(snap, "scraper project")

    # Fix round 1 (Important 2): capa lida+validada ANTES de journal/writers —
    # inclusive em dry-run (leitura apenas). Capa ruim falha aqui, com zero
    # escrita na campanha (nem journal, nem .clippia/).
    cover_bytes = None
    if folder_art:
        from scraper.writers.windows_folder import WindowsFolderError, validate_cover

        try:
            cover_bytes = Path(cover_file).read_bytes()
        except OSError as exc:
            raise SystemExit(
                f"scraper project --folder-art: --cover-file ilegível ({cover_file}): {exc}"
            ) from exc
        try:
            validate_cover(cover_bytes)
        except WindowsFolderError as exc:
            raise SystemExit(
                f"scraper project --folder-art: {exc.code}: {exc}"
            ) from exc

    canais_sugeridos: list[dict] = []
    canais_warnings: list[str] = []
    grupo_id = ""
    if getattr(a, "postiz", False):
        from scraper.sources.postiz import CliPostizReader, suggest_channels

        reader = postiz_reader or CliPostizReader()
        cfg, cfg_warning = _cfg_campanha(root)
        if cfg_warning:
            canais_warnings.append(cfg_warning)
        try:
            res = suggest_channels(
                campaign,
                cfg,
                reader,
                influenciador=str(getattr(campanha, "influenciador", "") or ""),
            )
        except Exception as exc:  # leitura Postiz não derruba o project
            code = str(getattr(exc, "code", "") or type(exc).__name__)
            canais_warnings.append(f"canais_falha:{code}")
        else:
            canais_sugeridos = [s.to_dict() for s in res.suggestions]
            grupo_id = res.group_id
            for codigo in res.warnings:
                if codigo not in canais_warnings:
                    canais_warnings.append(codigo)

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

    pasta_result = None
    if folder_art and not dry_run:
        from scraper.writers.windows_folder import (
            WindowsFolderError,
            write_windows_folder,
        )

        try:
            pasta_result = write_windows_folder(root, cover_bytes, attr_runner=attr_runner)
        except WindowsFolderError as exc:
            rollback_dica = (
                f" (rollback: clippia scraper project --campaign {a.campaign} --rollback {run_id})"
                if run_id else ""
            )
            raise SystemExit(
                f"scraper project --folder-art: {exc.code}: {exc}{rollback_dica}"
            ) from exc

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
    if getattr(a, "postiz", False):
        print(f"  {prefixo}canais Postiz (grupo {grupo_id or '-'}):")
        for s in canais_sugeridos:
            print(
                f"  {prefixo}canal_sugerido: {s['platform']} "
                f"id={s['integration_id']} origin={s['origin']}"
            )
        if not canais_sugeridos and not canais_warnings:
            print(f"  {prefixo}canal_sugerido: (sem plataformas pagas)")
        for codigo in canais_warnings:
            print(f"  warning_canais: {codigo}")
    folder_art_dict = None
    if folder_art:
        if dry_run:
            print("  [dry-run] folder-art desligado (nada escrito)")
        elif pasta_result is not None:
            folder_art_dict = {
                "capa": str(pasta_result.capa_path),
                "ico": str(pasta_result.ico_path),
                "ini": str(pasta_result.ini_path),
                "changed": list(pasta_result.changed),
                "warnings": list(pasta_result.warnings),
                "sha1": pasta_result.capa_sha1,
                "capa_sha1": pasta_result.capa_sha1,
                "largura": pasta_result.largura,
                "altura": pasta_result.altura,
            }
            mudados = ", ".join(pasta_result.changed) or "(sem mudança)"
            print(
                f"  folder-art: capa {pasta_result.capa_path} "
                f"({pasta_result.largura}x{pasta_result.altura}, sha1={pasta_result.capa_sha1})"
            )
            print(f"  folder-art: ico {pasta_result.ico_path} · ini {pasta_result.ini_path}")
            print(f"  folder-art: changed: {mudados}")
            for aviso in pasta_result.warnings:
                print(f"  AVISO folder-art: {aviso}")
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
        "canais_sugeridos": canais_sugeridos,
        "canais_warnings": canais_warnings,
        "canais_grupo": grupo_id,
        "folder_art": folder_art_dict,
    }


def _campanha_do_snapshot(snap: dict, rotulo: str):
    """Replay F3/F4/F5: briefs do snapshot + payload_rules via parse_campaign.

    Único caminho de replay: ``project`` projeta estes episódios e
    ``download`` baixa exatamente eles — nunca dois parses divergentes.
    """
    from scraper.parse.campaign import parse_campaign
    from scraper.parse.episodes import extract_episode_refs, merge_episode_refs

    try:
        parsed = parse_campaign(
            snap["queries"],
            url=snap.get("url") or None,
            captured_at=str(snap["captured_at"]),
            inner_text=str(snap.get("inner_text") or ""),
            links=snap.get("links") or (),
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
        raise SystemExit(f"{rotulo}: snapshot não virou campanha: {exc}") from exc
    return parsed.campaign


def cmd_download(a) -> dict:
    """Plano de download dos episódios do snapshot; aplica só com --confirm."""
    from core.paths import Campaign

    campanha = Campaign.find(a.campaign)
    root = campanha.root

    rollback = getattr(a, "rollback", None)
    if rollback:
        from scraper.download.stage import rollback_downloads

        try:
            resultado = rollback_downloads(root, str(rollback))
        except ValueError as exc:
            raise SystemExit(f"scraper download --rollback: {exc}") from exc
        print(f"=== scraper download --rollback {resultado.run_id} ===")
        print(f"  campanha: {root}")
        for rel in resultado.removidos:
            print(f"  removido (criado pelo run): {rel}")
        for rel in resultado.ausentes:
            print(f"  ausente (já não existia): {rel}")
        for rel in resultado.preservados:
            print(f"  preservado (sha1 diverge do run): {rel}")
        return {
            "campanha": str(root),
            "rollback": resultado.run_id,
            "removidos": list(resultado.removidos),
            "ausentes": list(resultado.ausentes),
            "preservados": list(resultado.preservados),
        }

    if not getattr(a, "snapshot", None):
        raise SystemExit("scraper download: --snapshot é obrigatório (exceto com --rollback)")

    from scraper.download.stage import plan_downloads

    snap = _carregar_snapshot(a.snapshot)
    episodios = list(_campanha_do_snapshot(snap, "scraper download").episodes)
    try:
        plan = plan_downloads(root, episodios)
    except ValueError as exc:
        raise SystemExit(f"scraper download: plano recusado: {exc}") from exc

    print("=== scraper download: plano ===")
    print(f"  campanha: {root}")
    for e in plan.entries:
        print(f"  [{e.action}] {e.kind}:{e.video_id} -> {e.dest} ({e.url or 'sem-url'})")
    print(f"  plan_sha1: {plan.plan_sha1}")

    confirm = getattr(a, "confirm", None)
    if not confirm:
        print("  [dry-run] nenhum download feito; confirme com "
              f"--confirm {plan.plan_sha1} para baixar")
        return {
            "campanha": str(root),
            "dry_run": True,
            "plan_sha1": plan.plan_sha1,
            "entradas": [e.to_dict() for e in plan.entries],
            "run_id": None,
        }

    from scraper.download.drive import DriveDownloader
    from scraper.download.dropbox import DropboxDownloader
    from scraper.download.stage import apply_downloads
    from scraper.download.youtube import YoutubeDownloader

    adapters = {
        "youtube": YoutubeDownloader(),
        "drive": DriveDownloader(),
        "dropbox": DropboxDownloader(),
    }
    try:
        res = apply_downloads(root, plan, confirm_sha1=str(confirm), adapters=adapters)
    except ValueError as exc:
        raise SystemExit(f"scraper download: {exc}") from exc
    print(f"  journal: {res.journal_path} (rollback: clippia scraper download "
          f"--campaign {a.campaign} --rollback {res.run_id})")
    for r in res.entries:
        print(f"  {r.status} {r.kind}:{r.video_id} -> {r.dest}"
              + (f" sha1={r.sha1}" if r.sha1 else ""))
    return {
        "campanha": str(root),
        "dry_run": False,
        "plan_sha1": res.plan_sha1,
        "run_id": res.run_id,
        "journal": str(res.journal_path),
        "entradas": [
            {"kind": r.kind, "video_id": r.video_id, "dest": r.dest,
             "status": r.status, "sha1": r.sha1, "bytes": r.bytes}
            for r in res.entries
        ],
    }


def cmd_credentials_check(a, *, provider=None, config_path=None) -> dict:
    """Status da credencial do serviço (F8): só status, nunca segredo/username.

    Lê os ids de ``settings/credentials.yaml`` (sem flag de diretório) e busca
    o item via ``CredentialProvider`` injetável (real: ``bw`` com a sessão do
    ambiente). Imprime apenas ``ok`` com o sufixo mascarado do item, ou o
    código nomeado (``vault_locked``/``nao_configurado``/``item_id_invalido``/
    ``bw_falhou_<rc>``...). Provider/config injetados são costura de teste.
    """
    from scraper.credentials import (
        BitwardenCliProvider,
        CredentialUnavailable,
        item_id_for,
        load_credential_config,
        mascarar_item_id,
    )

    servico = str(getattr(a, "service", "") or "")
    rotulo = f"scraper credentials check: {servico}"
    try:
        item_id = item_id_for(load_credential_config(config_path), servico)
    except CredentialUnavailable as exc:
        print(f"{rotulo} {exc.code}")
        return {"service": servico, "status": exc.code, "item": None}

    prov = provider or BitwardenCliProvider()
    try:
        prov.get(item_id)
    except CredentialUnavailable as exc:
        print(f"{rotulo} {exc.code}")
        return {"service": servico, "status": exc.code, "item": None}

    mascarado = mascarar_item_id(item_id)
    print(f"{rotulo} ok item={mascarado}")
    return {"service": servico, "status": "ok", "item": mascarado}


def _external_id_da_campanha(root: Path) -> str | None:
    """``external_id`` de documentos/campanha.yaml; ausente/ilegível = None."""
    p = root / "documentos" / "campanha.yaml"
    if not p.is_file():
        return None
    try:
        import yaml

        dados = yaml.safe_load(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    if isinstance(dados, dict):
        valor = dados.get("external_id")
        if isinstance(valor, str) and valor.strip():
            return valor.strip()
    return None


def cmd_metrics(a, *, provider=None, clock=None) -> dict:
    """F9: sync de envios/metricas (RF14/RF15) ou intake de print (RF16).

    Sync: ``campaign_id`` de ``--campaign-id`` ou de
    ``documentos/campanha.yaml:external_id``; sem nenhum dos dois recusa
    antes de navegar. ``provider`` (porta ``BrowserProvider``) é a costura
    do smoke/teste — não há adaptador browse live no repo ainda, então
    sem provider o comando recusa sem escrever (nunca finge que coletou).
    Print: arquiva a evidência e registra ``origin: print`` com os valores
    confirmados do chamador; sem ``--confirmed`` recusa.
    """
    from core.paths import Campaign

    campanha = Campaign.find(a.campaign)
    root = campanha.root

    print_path = getattr(a, "print", None)
    if print_path:
        from scraper.submissions_sync import PrintMetricError, register_print_metric

        try:
            resultado = register_print_metric(
                root,
                getattr(a, "clip_ref", None) or "",
                print_path,
                views=getattr(a, "views", None),
                likes=getattr(a, "likes", None),
                comments=getattr(a, "comments", None),
                status=getattr(a, "status", None) or "",
                confirmed=bool(getattr(a, "confirmed", False)),
                submission_id=getattr(a, "submission_id", None),
                platform=getattr(a, "platform", None),
                post_url=getattr(a, "post_url", None) or "",
                clock=clock,
            )
        except PrintMetricError as exc:
            raise SystemExit(f"scraper metrics --print: {exc.code}: {exc}") from exc
        print(f"=== scraper metrics: print {resultado.line['clip_ref']} ===")
        print(f"  campanha: {root}")
        print(f"  origin=print evidence={resultado.evidence}")
        print(f"  metricas: {resultado.metricas_path}")
        return {
            "campanha": str(root),
            "origin": "print",
            "clip_ref": resultado.line["clip_ref"],
            "evidence": resultado.evidence,
            "path": str(resultado.path),
            "metricas_path": str(resultado.metricas_path),
            "line": resultado.line,
        }

    campaign_id = (getattr(a, "campaign_id", None) or "").strip() or _external_id_da_campanha(root)
    if not campaign_id:
        raise SystemExit(
            "scraper metrics: --campaign-id é obrigatório quando "
            "documentos/campanha.yaml não traz external_id"
        )
    if provider is None:
        raise SystemExit(
            "scraper metrics: BrowserProvider live indisponível nesta chamada "
            "(adaptador browse pendente — smoke/F10); nenhum arquivo escrito"
        )

    from scraper.submissions_sync import summarize_campaign_metrics, sync_submissions

    resultado = sync_submissions(provider, root, campaign_id=campaign_id, clock=clock)
    resumo = summarize_campaign_metrics(root)
    print(f"=== scraper metrics: {campaign_id} ===")
    print(f"  campanha: {root}")
    print(
        f"  sync: extraidos={resultado.records_extracted} "
        f"filtrados={resultado.records_filtered} "
        f"envios+{resultado.envios_appended} metricas+{resultado.metricas_appended}"
    )
    if resultado.counts is not None:
        c = resultado.counts
        print(
            f"  counts: approved={c.approved} deleted={c.deleted} "
            f"pending={c.pending} rejected={c.rejected} total={c.total}"
        )
    if resultado.pagination_partial:
        print("  AVISO: pagination_partial (pendings extraídos < counts.pending)")
    for codigo in resultado.warnings:
        print(f"  warning_sync: {codigo}")
    print(f"  submissions: {resumo.submissions_total}")
    for status in sorted(resumo.counts_by_status):
        print(f"  status[{status}]: {resumo.counts_by_status[status]}")
    for sid in resumo.mvr_hits:
        print(f"  mvr_hit: {sid}")
    for sid in resumo.missing_print:
        print(f"  missing_print: {sid}")
    return {
        "campanha": str(root),
        "campaign_id": campaign_id,
        "sync": resultado.to_dict(),
        "resumo": resumo.to_dict(),
    }


def cmd_tick(a, *, provider=None, fetcher=None, clock=None, shelf_root=None, config_path=None) -> dict:
    """F10: tick horário da prateleira (§7.12.2) — manutenção local sempre,
    coleta (refresh+descoberta) só com provider injetável.

    Sem provider concreto (adaptador browse live pendente do smoke, como no
    ``metrics``) o tick faz só a parte local e reporta
    ``skipped_browser_unavailable`` — nunca finge que coletou. A raiz vem de
    ``roots.prateleira`` em ``settings/paths.yaml`` (relativo = raiz do repo);
    nenhuma flag muda diretório. ``--dry-run`` = zero escrita (nem cadeado).
    """
    from core.paths import prateleira_root
    from core.settings import SETTINGS_ROOT
    from scraper.config import ScraperConfigError, load_scraper_config
    from scraper.tick import run_tick

    raiz = Path(shelf_root) if shelf_root is not None else prateleira_root()
    caminho_cfg = Path(config_path) if config_path is not None else SETTINGS_ROOT / "scraper.yaml"
    try:
        config = load_scraper_config(caminho_cfg)
    except ScraperConfigError as exc:
        raise SystemExit(f"scraper tick: {exc}") from exc
    dry_run = bool(getattr(a, "dry_run", False))
    resultado = run_tick(raiz, config, provider=provider, fetcher=fetcher,
                         clock=clock, dry_run=dry_run)
    prefixo = "[dry-run] " if dry_run else ""
    print(f"=== scraper tick: {resultado.status} run={resultado.run_id} ===")
    print(f"  {prefixo}prateleira: {raiz}")
    if resultado.run_log_path is not None:
        print(f"  {prefixo}log: {resultado.run_log_path}")
    c = resultado.counters
    print(
        f"  {prefixo}descobertas={c.get('discovered', 0)} criadas={c.get('created', 0)} "
        f"atualizadas={c.get('refreshed', 0)} falhas={c.get('coleta_falhou', 0) + c.get('refresh_failed', 0)} "
        f"detalhes={c.get('detail_fetches', 0)} refresh={c.get('refresh_fetches', 0)}"
    )
    motivos = [
        nome for nome in ("cpm_abaixo_piso", "orcamento_restante_baixo", "progresso_alto",
                          "status_inativo", "budget_missing", "skip_tombstone",
                          "skip_promovida", "skip_existente", "teto_detalhe_excedido",
                          "teto_novas_pastas_excedido")
        if c.get(nome)
    ]
    for nome in motivos:
        print(f"  {prefixo}{nome}={c[nome]}")
    if c.get("purged"):
        print(f"  {prefixo}expurgos={c['purged']} ({', '.join(resultado.purged)})")
    if resultado.index_changed:
        rotulo_indice = "mudaria" if dry_run else "regenerado"
        print(f"  {prefixo}index.yaml {rotulo_indice}")
    for aviso in resultado.warnings:
        print(f"  AVISO: {aviso}")
    return {"prateleira": str(raiz), **resultado.to_dict()}


def _segmento_destino(destino: dict, campo: str) -> str:
    """Segmento de caminho do destino: texto sem separador/``..``, senão erro nomeado."""
    valor = destino.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise SystemExit(
            f"scraper promote: decisao.destino.{campo} é obrigatório "
            "(tipo/influenciador/campanha); nada foi escrito"
        )
    limpo = valor.strip()
    if limpo in {".", ".."} or any(c in limpo for c in '/\\:*?"<>|'):
        raise SystemExit(
            f"scraper promote: decisao.destino.{campo} inválido: {valor!r}; nada foi escrito"
        )
    return limpo


def cmd_promote(a, *, shelf_root=None, saida_root=None, clock=None) -> dict:
    """F11: promove a pasta aprovada da prateleira p/ campanha real (§7.12.4).

    O destino vem do ``decisao.yaml`` da pasta (``status: aprovada`` +
    ``destino.{tipo,influenciador,campanha}`` obrigatórios — ausente é erro
    nomeado antes de escrever) sob ``roots.saida``; a prateleira vem de
    ``roots.prateleira`` via ``prateleira_root()``. Sem ``--confirm`` só
    imprime plano + ``plan_sha1`` (zero escrita); com ``--rollback <run_id>``
    desfaz pelo journal. ``shelf_root``/``saida_root`` injetáveis são costura
    de teste, não flag.
    """
    from core.paths import prateleira_root, roots
    from scraper.shelf import ShelfError, pasta_da_campanha
    from scraper.writers.promote import PromoteError, apply_promotion, plan_promotion, rollback_promotion

    raiz = Path(shelf_root) if shelf_root is not None else prateleira_root()
    external_id = str(getattr(a, "external_id", "") or "")

    rollback = getattr(a, "rollback", None)
    if rollback:
        try:
            resultado = rollback_promotion(raiz, str(rollback))
        except PromoteError as exc:
            raise SystemExit(f"scraper promote --rollback: {exc.code}: {exc}") from exc
        print(f"=== scraper promote --rollback {resultado.run_id} ===")
        print(f"  prateleira: {raiz}")
        for rel in resultado.removidos:
            print(f"  removido (destino do run): {rel}")
        for rel in resultado.restaurados:
            print(f"  restaurado (prateleira): {rel}")
        return {"prateleira": str(raiz), "rollback": resultado.run_id, **resultado.to_dict()}

    try:
        pasta = pasta_da_campanha(raiz, external_id)
    except ShelfError as exc:
        raise SystemExit(f"scraper promote: {exc.code}: {exc}") from exc
    caminho_decisao = pasta / "decisao.yaml"
    if not caminho_decisao.is_file():
        raise SystemExit(
            f"scraper promote: decisao.yaml ausente em {pasta} — destino "
            "tipo/influenciador/campanha é obrigatório p/ aprovar; nada foi escrito"
        )
    try:
        import yaml

        decisao = yaml.safe_load(caminho_decisao.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise SystemExit(f"scraper promote: decisao_ilegivel em {caminho_decisao}: {exc}") from exc
    if not isinstance(decisao, dict):
        raise SystemExit(f"scraper promote: decisao_ilegivel em {caminho_decisao}: esperado mapa")
    status = str(decisao.get("status") or "").strip().lower()
    if status != "aprovada":
        raise SystemExit(
            f"scraper promote: decisao.status={status or None!r} não é 'aprovada' — "
            "promoção exige aprovada com destino preenchido; nada foi escrito"
        )
    destino = decisao.get("destino")
    if not isinstance(destino, dict):
        raise SystemExit(
            "scraper promote: decisao.destino ausente — tipo/influenciador/campanha "
            "obrigatórios p/ aprovar; nada foi escrito"
        )
    segmentos = [_segmento_destino(destino, campo)
                 for campo in ("tipo", "influenciador", "campanha")]
    saida = Path(saida_root) if saida_root is not None else roots()[0]
    dest_root = saida.joinpath(*segmentos)

    try:
        plan = plan_promotion(raiz, external_id, dest_root)
    except PromoteError as exc:
        raise SystemExit(f"scraper promote: {exc.code}: {exc}") from exc
    print("=== scraper promote: plano ===")
    print(f"  prateleira: {raiz}")
    print(f"  origem: {plan.source}")
    print(f"  destino: {plan.dest_root}")
    for entry in plan.entries:
        print(f"  {entry.origem} -> {entry.destino} sha1={entry.sha1}")
    print(f"  plan_sha1: {plan.plan_sha1}")

    confirm = getattr(a, "confirm", None)
    if not confirm:
        print("  [dry-run] nenhuma pasta movida; confirme com "
              f"--confirm {plan.plan_sha1} para promover")
        return {
            "prateleira": str(raiz),
            "external_id": plan.external_id,
            "dry_run": True,
            "plan_sha1": plan.plan_sha1,
            "destino": str(plan.dest_root),
            "entradas": [e.to_dict() for e in plan.entries],
            "run_id": None,
        }
    try:
        resultado = apply_promotion(raiz, external_id, dest_root,
                                    confirm_sha1=str(confirm), clock=clock)
    except PromoteError as exc:
        detalhe = f"{exc.code}: {exc}"
        if exc.run_id:
            detalhe += f" run_id={exc.run_id} journal={exc.journal_path}"
        raise SystemExit(f"scraper promote: {detalhe}") from exc
    print(f"  journal: {resultado.journal_path} (rollback: clippia scraper promote "
          f"{resultado.external_id} --rollback {resultado.run_id})")
    print(f"  promovido: {resultado.dest_root} (index_changed={resultado.index_changed})")
    for aviso in resultado.warnings:
        print(f"  AVISO: {aviso}")
    return {
        "prateleira": str(raiz),
        "external_id": resultado.external_id,
        "dry_run": False,
        "plan_sha1": resultado.plan_sha1,
        "run_id": resultado.run_id,
        "journal": str(resultado.journal_path),
        "destino": str(resultado.dest_root),
        "moved_at": resultado.moved_at,
        "index_changed": resultado.index_changed,
        "entradas": [e.to_dict() for e in resultado.entries],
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
    pp.add_argument(
        "--postiz",
        action="store_true",
        help="sugere canais Postiz do grupo da campanha (leitura via CLI postiz; nunca escreve postiz na config)",
    )
    pp.add_argument(
        "--folder-art",
        action="store_true",
        help="aplica capa/folder.ico/desktop.ini na pasta (exige --cover-file; desligado em --dry-run)",
    )
    pp.add_argument(
        "--cover-file",
        metavar="PATH",
        default=None,
        help="arquivo de capa jpeg/png/webp >=640px para --folder-art",
    )
    pp.set_defaults(fn=cmd_project)
    pd = subs.add_parser(
        "download",
        help="plano de download dos episódios do snapshot p/ bruto/ (só baixa com --confirm <plan_sha1>)",
    )
    pd.add_argument("--campaign", required=True, help="apelido da campanha em settings/campaigns.yaml")
    pd.add_argument(
        "--snapshot",
        required=False,
        default=None,
        help="JSON do collector com briefs (obrigatório, exceto com --rollback)",
    )
    pd.add_argument(
        "--confirm",
        metavar="SHA1",
        default=None,
        help="aplica o plano SOMENTE se for o plan_sha1 impresso no dry-run",
    )
    pd.add_argument(
        "--rollback",
        metavar="RUN_ID",
        default=None,
        help="apaga só os arquivos criados pelo run (diário em .clippia/scraper/runs/<run_id>/)",
    )
    pd.set_defaults(fn=cmd_download)
    pc = subs.add_parser(
        "credentials",
        help="credenciais Bitwarden por serviço (só ids em settings/credentials.yaml; valores nunca)",
    )
    csubs = pc.add_subparsers(dest="credentials_cmd", required=True)
    pcheck = csubs.add_parser(
        "check",
        help="status da credencial do serviço (ok mascarado / vault_locked / nao_configurado / código)",
    )
    pcheck.add_argument(
        "--service",
        required=True,
        help="nome do serviço em settings/credentials.yaml (ex.: google, contentrewards)",
    )
    pcheck.set_defaults(fn=cmd_credentials_check)
    pm = subs.add_parser(
        "metrics",
        help="sync /c/submissions -> envios/metricas jsonl + resumo (F9) ou intake de print (RF16)",
    )
    pm.add_argument("--campaign", required=True, help="apelido da campanha em settings/campaigns.yaml")
    pm.add_argument(
        "--campaign-id",
        metavar="UUID",
        default=None,
        help="id CR da campanha (default: external_id de documentos/campanha.yaml)",
    )
    pm.add_argument(
        "--print",
        metavar="PATH",
        default=None,
        help="print de analytics p/ intake RF16 (sem OCR; exige --clip-ref e --confirmed)",
    )
    pm.add_argument("--clip-ref", metavar="C##", default=None, help="clip do print (ex.: C001)")
    pm.add_argument("--views", type=int, default=None, help="views confirmadas do print")
    pm.add_argument("--likes", type=int, default=None, help="likes confirmados do print")
    pm.add_argument("--comments", type=int, default=None, help="comments confirmados do print")
    pm.add_argument("--status", default=None, help="status confirmado (pending|approved|rejected|deleted)")
    pm.add_argument("--confirmed", action="store_true", help="confirma que os valores do print são do chamador")
    pm.add_argument("--submission-id", default=None, help="submission CR ligado ao print (tira do missing_print)")
    pm.add_argument("--platform", default=None, help="plataforma do post do print")
    pm.add_argument("--post-url", default=None, help="URL do post ligado ao print")
    pm.set_defaults(fn=cmd_metrics)
    pprom = subs.add_parser(
        "promote",
        help="move a pasta aprovada da prateleira p/ a campanha real (só aplica com --confirm <plan_sha1>)",
    )
    pprom.add_argument("external_id", help="id CR da pasta na prateleira (nome da pasta)")
    pprom.add_argument(
        "--confirm",
        metavar="SHA1",
        default=None,
        help="aplica SOMENTE se for o plan_sha1 impresso no plano (sem ele = só o plano)",
    )
    pprom.add_argument(
        "--rollback",
        metavar="RUN_ID",
        default=None,
        help="desfaz a promoção do run pelo journal (restaura a pasta, remove o destino)",
    )
    pprom.set_defaults(fn=cmd_promote)
    ptick = subs.add_parser(
        "tick",
        help="tick horário da prateleira: manutenção local + refresh/descoberta (F10; sem provider live = só local)",
    )
    ptick.add_argument("--dry-run", action="store_true", help="zero escrita (nem cadeado/índice/pastas); só o plano pelos contadores")
    ptick.set_defaults(fn=cmd_tick)
