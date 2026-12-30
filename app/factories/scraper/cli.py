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

F12: ``tick`` monta o provider live standalone (Playwright, perfil dedicado
``browser.profile_dir``) quando o perfil existe e o pacote é importável —
com fallback p/ o Edge pareado (F1) e, sem nenhum dos dois, só a manutenção
local (``skipped_browser_unavailable``, exit 0); live, o tick recebe o
``HttpFetcher`` concreto p/ briefs/capa. ``login`` abre o perfil dedicado
headed em ``https://contentrewards.com/login``, espera o Enter do usuário
(nunca digita credencial), fecha e imprime o próximo passo.

Rodada guillaume (P3): ``collect <url>`` coleta UMA URL explícita do usuário
p/ a prateleira reusando o provider live do tick + collector + persistência
da prateleira — URL explícita é intenção do usuário, então sem filtro RF20
de descoberta (nem teto de pastas novas); pasta existente = relatório
``ja_existente``, zero escrita.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from core.atomicio import write_bytes
from core.ids import new_run_id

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
    # Rodada guillaume: entradas `null` dentro da lista (ex.: [null] em
    # submissions/summary/campaign) são ruído do collector, não erro — filtrar
    # None (lista que só tinha null vira lista vazia) sem rejeitar o snapshot.
    normalizadas: dict[str, list] = {}
    for chave, valor in consultas.items():
        if isinstance(valor, dict):
            normalizadas[chave] = [valor]
        elif isinstance(valor, list) and all(item is None or isinstance(item, dict) for item in valor):
            normalizadas[chave] = [item for item in valor if item is not None]
        else:
            tipo = type(valor).__name__
            raise SystemExit(
                f"scraper project: snapshot.queries[{chave!r}] deve ser objeto ou "
                f"lista de objetos (veio {tipo}); nada foi escrito"
            )
    dados["queries"] = normalizadas
    return dados


def _escrever_bytes_atomico(path: Path, dados: bytes) -> None:
    write_bytes(path, dados, unique=True, fsync=True)


def _runs_dir(root: Path) -> Path:
    return root / ".clippia" / "scraper" / "runs"


def _gravar_manifesto(journal: Path, manifesto: dict) -> None:
    from core.atomicio import write_text

    write_text(journal / "manifesto.json", json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n")


def _criar_journal(root: Path) -> tuple[str, Path, dict]:
    """Backup dos alvos (bytes ou ausência) + manifesto, antes de qualquer escrita do run."""
    run_id = new_run_id()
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

    from scraper.writers.campanha_json import merge_hashtags, seed_marca_dagua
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
    # Brief que proíbe logo/watermark semeia marca_dagua=nenhuma (só se ausente).
    marca = seed_marca_dagua(root, campaign.briefing.description, dry_run=dry_run)
    fontes = merge_fontes(root, campaign.episodes, dry_run=dry_run)
    # O brief completo do snapshot (gdoc capturado) vai para o REGRAS.md via
    # `brief_text` — sem isto a projeção saía com o placeholder "Brief externo
    # não incluído" mesmo com o texto no snapshot (caso guillaume).
    projecoes = write_projections(root, campaign, brief_text=_brief_text_do_snapshot(snap), dry_run=dry_run)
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
        "marca_dagua_semeada": marca.semeada,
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


def _brief_text_do_snapshot(snap: dict) -> str | None:
    """Texto do primeiro brief do snapshot com conteúdo; None se não houver.

    É a fonte do `brief_text` do REGRAS.md: o snapshot guarda o brief do gdoc
    em `briefs[].text`, mas o `project` nunca o repassava ao projetor.
    """
    for b in (snap or {}).get("briefs") or []:
        if isinstance(b, dict):
            texto = str(b.get("text") or "").strip()
            if texto:
                return texto
    return None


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
        if getattr(r, "detalhe", ""):
            print(f"    detalhe: {r.detalhe}")
    return {
        "campanha": str(root),
        "dry_run": False,
        "plan_sha1": res.plan_sha1,
        "run_id": res.run_id,
        "journal": str(res.journal_path),
        "entradas": [
            {"kind": r.kind, "video_id": r.video_id, "dest": r.dest,
             "status": r.status, "sha1": r.sha1, "bytes": r.bytes,
             "detalhe": getattr(r, "detalhe", "")}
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


def _construir_provider_edge(config) -> object:
    """F1: Edge via CDP a partir de ``browser:`` em ``settings/scraper.yaml``.

    Anexa à instância já aberta na porta CDP se houver; senão sobe a dedicada
    com ``--user-data-dir`` = ``browser.user_data_dir`` explícito ou, vazio
    ele, o ``browser.profile_dir`` (ver ``construir_provider_edge``). Levanta a
    exceção nomeada do adaptador quando nada disso há sessão — o chamador
    degrada para ``provider=None`` (manutenção local + ``skipped_browser_unavailable``).
    """
    from scraper.browser_edge import construir_provider_edge

    return construir_provider_edge(config)


def _construir_provider_live(config) -> object:
    """F12: provider live do tick — Playwright dedicado preferido, Edge F1 de fallback.

    Playwright só é montado quando o perfil dedicado existe em disco e o
    pacote é importável (``construir_provider_playwright`` recusa nomeado sem
    tocar launcher nos dois casos — sem perfil o primeiro acesso é o login
    headed, nunca um contexto headless vazio). Indisponível, tenta o Edge:
    anexa ao CDP já no ar ou sobe a instância dedicada com
    ``--user-data-dir=browser.profile_dir`` (sessão persiste em disco; a
    instância sobida é encerrada no ``close()`` do provider). Se ele também
    recusar, a recusa ``provider_indisponivel`` do Playwright é a que sobe e o
    ``cmd_tick`` degrada p/ manutenção local (``skipped_browser_unavailable``,
    exit 0), nunca traceback cru.

    Fix round 1 (I3): construir é lazy e cego — perfil travado/driver quebrado
    só apareceria no meio do run. A factory sonda com ``garantir_contexto()``
    (probe de abertura que mantém o contexto aberto p/ reuso): falha nomeada
    na probe descarta o provider (com ``close``), declara o fallback no
    relatório e cai p/ o Edge pareado; Edge também falhando = degrada como
    hoje. Sessão expirada NO MEIO do run sem failover segue handoff aceito.
    """
    from scraper.sources.browser_playwright import (
        PlaywrightProviderError,
        construir_provider_playwright,
    )

    try:
        provedor_pw = construir_provider_playwright(config)
    except PlaywrightProviderError as exc_pw:
        if exc_pw.code != "provider_indisponivel":
            raise
        try:
            return _construir_provider_edge(config)
        except Exception as exc_edge:
            raise exc_pw from exc_edge
    try:
        provedor_pw.garantir_contexto()
    except PlaywrightProviderError as exc_probe:
        try:
            provedor_pw.close()
        except Exception:
            pass
        print("  browser: Playwright indisponível na probe de abertura; "
              "fallback p/ Edge pareado")
        try:
            return _construir_provider_edge(config)
        except Exception as exc_edge:
            raise exc_probe from exc_edge
    return provedor_pw


def cmd_tick(a, *, provider=None, fetcher=None, clock=None, shelf_root=None,
             config_path=None, provider_factory=None) -> dict:
    """F10/F1/F12: tick horário da prateleira (§7.12.2) — manutenção local
    sempre, coleta (refresh+descoberta) só com provider live.

    Caminho normal (sem injeção de teste): monta o provider live via
    ``_construir_provider_live`` (Playwright de perfil dedicado quando perfil
    existe + pacote importável; senão o Edge pareado F1). Falha nas duas
    construções degrada — tick só local com ``skipped_browser_unavailable``,
    exit 0, nunca traceback cru nem trava. Provider live montado (pela
    cadeia normal ou por ``provider_factory``) recebe o ``HttpFetcher``
    concreto quando nenhum fetcher foi injetado (precedente postiz/metrics:
    ``provider_factory``/``fetcher`` são costura de teste, não flag). A raiz
    vem de ``roots.prateleira`` em ``settings/paths.yaml`` (relativo = raiz
    do repo); nenhuma flag muda diretório. ``--dry-run`` = zero escrita
    (nem cadeado).
    """
    from core.paths import prateleira_root
    from core.settings import SETTINGS_ROOT
    from scraper.config import ScraperConfigError, load_scraper_config
    from scraper.tick import run_tick

    raiz = Path(shelf_root) if shelf_root is not None else prateleira_root()
    caminho_cfg = Path(config_path) if config_path is not None else SETTINGS_ROOT / "scraper.yaml"
    try:
        config = load_scraper_config(caminho_cfg)
    except (ScraperConfigError, OSError) as exc:
        raise SystemExit(f"scraper tick: {exc}") from exc
    dry_run = bool(getattr(a, "dry_run", False))
    provedor = provider
    proprio = False
    falha_browser = ""
    if provedor is None:
        fabrica = provider_factory or _construir_provider_live
        try:
            provedor = fabrica(config)
        except Exception as exc:
            provedor = None
            falha_browser = str(getattr(exc, "code", "") or type(exc).__name__)
        proprio = provedor is not None
        if proprio and fetcher is None:
            # F12: tick live busca brief/capa pelo HttpFetcher concreto;
            # provider injetado direto (provider=) mantém o fetcher do chamador.
            from scraper.sources.http import HttpFetcher

            fetcher = HttpFetcher()
    try:
        resultado = run_tick(raiz, config, provider=provedor, fetcher=fetcher,
                             clock=clock, dry_run=dry_run)
    finally:
        if proprio:
            fechar = getattr(provedor, "close", None)
            if callable(fechar):
                try:
                    fechar()
                except Exception:
                    pass
    prefixo = "[dry-run] " if dry_run else ""
    print(f"=== scraper tick: {resultado.status} run={resultado.run_id} ===")
    if falha_browser:
        print(f"  {prefixo}browser_indisponivel: {falha_browser} (só manutenção local)")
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
        nome for nome in ("cpm_abaixo_piso", "cpm_desconhecido", "orcamento_restante_baixo", "progresso_alto",
                          "status_inativo", "budget_missing", "orcamento_total_fora_da_faixa",
                          "skip_tombstone",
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


def cmd_collect(a, *, provider=None, fetcher=None, clock=None, shelf_root=None,
                config_path=None, provider_factory=None) -> dict:
    """Rodada guillaume (P3): coleta de UMA URL explícita p/ a prateleira.

    Espelha ``cmd_tick`` no provider: caminho normal monta o provider live via
    ``_construir_provider_live`` (Playwright/Edge) e injeta o ``HttpFetcher``
    concreto p/ brief/capa; ``provider_factory``/``provider``/``fetcher`` são
    costura de teste, não flag. Diferente do tick, coleta EXIGE provider —
    sem nenhum, erro nomeado ``browser_indisponivel`` e nada escrito (nunca
    finge que coletou). URL explícita = intenção do usuário: sem filtro RF20
    nem teto de pastas; pasta existente ⇒ ``ja_existente`` com zero escrita
    (a checagem vem antes de montar o provider). ``--dry-run`` coleta em
    memória e não escreve nada.
    """
    from core.paths import prateleira_root
    from core.settings import SETTINGS_ROOT
    from scraper.config import ScraperConfigError, load_scraper_config
    from scraper.tick import external_id_do_target, run_collect_url

    raiz = Path(shelf_root) if shelf_root is not None else prateleira_root()
    target = str(getattr(a, "url", "") or "").strip()
    try:
        external_id = external_id_do_target(target)
    except ValueError as exc:
        raise SystemExit(f"scraper collect: {exc}") from exc
    from scraper.shelf import pasta_da_campanha

    pasta = pasta_da_campanha(raiz, external_id)
    dry_run = bool(getattr(a, "dry_run", False))
    if pasta.is_dir():
        print(f"=== scraper collect: ja_existente {external_id} ===")
        print(f"  prateleira: {raiz}")
        print(f"  pasta: {pasta} (nada escrito; rode nova coleta só removendo a pasta)")
        return {
            "prateleira": str(raiz),
            "external_id": external_id,
            "status": "ja_existente",
            "pasta": str(pasta),
            "dry_run": dry_run,
            "index_changed": False,
            "warnings": [],
        }
    caminho_cfg = Path(config_path) if config_path is not None else SETTINGS_ROOT / "scraper.yaml"
    try:
        config = load_scraper_config(caminho_cfg)
    except (ScraperConfigError, OSError) as exc:
        raise SystemExit(f"scraper collect: {exc}") from exc
    provedor = provider
    proprio = False
    if provedor is None:
        fabrica = provider_factory or _construir_provider_live
        try:
            provedor = fabrica(config)
        except Exception as exc:
            codigo = str(getattr(exc, "code", "") or type(exc).__name__)
            raise SystemExit(
                f"scraper collect: browser_indisponivel: {codigo} "
                "(Edge dedicado da porta CDP não subiu/anexou; rode `clippia scraper login` "
                "se a sessão do CR expirou); nada foi escrito"
            ) from exc
        proprio = True
        if fetcher is None:
            from scraper.sources.http import HttpFetcher

            fetcher = HttpFetcher()
    try:
        resultado = run_collect_url(
            raiz, target, config=config, provider=provedor, fetcher=fetcher,
            clock=clock, dry_run=dry_run)
    except ValueError as exc:
        raise SystemExit(f"scraper collect: {exc}") from exc
    finally:
        if proprio:
            fechar = getattr(provedor, "close", None)
            if callable(fechar):
                try:
                    fechar()
                except Exception:
                    pass
    prefixo = "[dry-run] " if dry_run else ""
    print(f"=== scraper collect: {resultado['status']} {external_id} ===")
    print(f"  {prefixo}prateleira: {raiz}")
    print(f"  {prefixo}pasta: {resultado['pasta']}")
    print(f"  {prefixo}titulo: {resultado.get('titulo', '')}")
    print(f"  {prefixo}snapshot: {resultado.get('snapshot_ref', '')}")
    if resultado.get("index_changed"):
        print(f"  {prefixo}index.yaml regenerado")
    for aviso in resultado.get("warnings", []):
        print(f"  AVISO: {aviso}")
    print("  próximo passo: clippia scraper decide <external_id> aprovar --destino <tipo/influenciador/campanha>")
    return {"prateleira": str(raiz), **resultado}


def cmd_collect_org(a, *, provider=None, fetcher=None, clock=None, shelf_root=None,
                    config_path=None, provider_factory=None) -> dict:
    """Coleta TODAS as campanhas de uma ou mais organizações p/ a prateleira.

    Irmã do ``cmd_collect`` (uma URL) em escala de organização: argumentos
    são slugs/URLs de organizações do CR (`reach`,
    `https://contentrewards.com/reach`), vários = várias orgs numa chamada.
    Sem argumentos, roda ``collect_org.organizations`` de
    ``settings/scraper.yaml`` (agência nova = 1 linha lá, sem código).
    Provider: o MESMO caminho live do collect/tick via
    ``_construir_provider_live`` (Playwright dedicado/Edge), exigido —
    sem nenhum, erro nomeado ``browser_indisponivel`` e nada escrito.
    Slug/URL inválido é recusado antes do provider (nada escrito). Sem
    filtro RF20 nem tetos: org explícita = intenção, igual ao collect.
    """
    from core.paths import prateleira_root
    from core.settings import SETTINGS_ROOT
    from scraper.config import ScraperConfigError, load_scraper_config
    from scraper.sources.org import resolver_org_target
    from scraper.tick import run_collect_orgs

    raiz = Path(shelf_root) if shelf_root is not None else prateleira_root()
    caminho_cfg = Path(config_path) if config_path is not None else SETTINGS_ROOT / "scraper.yaml"
    try:
        config = load_scraper_config(caminho_cfg)
    except (ScraperConfigError, OSError) as exc:
        raise SystemExit(f"scraper collect-org: {exc}") from exc
    alvos = [str(t).strip() for t in (getattr(a, "orgs", None) or []) if str(t).strip()]
    origem_lista = not alvos
    if origem_lista:
        alvos = list(config.collect_organizations)
    if not alvos:
        raise SystemExit(
            "scraper collect-org: nenhum slug/URL de organização "
            "(passe ex.: `clippia scraper collect-org reach` ou adicione "
            "`- slug: <slug>` em collect_org.organizations em settings/scraper.yaml); "
            "nada foi escrito")
    invalidos: list[str] = []
    for alvo in alvos:
        try:
            resolver_org_target(alvo)
        except ValueError as exc:
            invalidos.append(f"{alvo!r}: {exc}")
    if invalidos:
        raise SystemExit(
            "scraper collect-org: alvo(s) inválido(s) — " + "; ".join(invalidos)
            + "; nada foi escrito")
    dry_run = bool(getattr(a, "dry_run", False))
    provedor = provider
    proprio = False
    if provedor is None:
        fabrica = provider_factory or _construir_provider_live
        try:
            provedor = fabrica(config)
        except Exception as exc:
            codigo = str(getattr(exc, "code", "") or type(exc).__name__)
            raise SystemExit(
                f"scraper collect-org: browser_indisponivel: {codigo} "
                "(Edge dedicado da porta CDP não subiu/anexou; rode `clippia scraper login` "
                "se a sessão do CR expirou); nada foi escrito"
            ) from exc
        proprio = True
        if fetcher is None:
            from scraper.sources.http import HttpFetcher

            fetcher = HttpFetcher()
    try:
        resultado = run_collect_orgs(
            raiz, alvos, config=config, provider=provedor, fetcher=fetcher,
            clock=clock, dry_run=dry_run)
    except ValueError as exc:
        raise SystemExit(f"scraper collect-org: {exc}") from exc
    finally:
        if proprio:
            fechar = getattr(provedor, "close", None)
            if callable(fechar):
                try:
                    fechar()
                except Exception:
                    pass
    prefixo = "[dry-run] " if dry_run else ""
    print(f"=== scraper collect-org: {resultado['status']} ===")
    print(f"  {prefixo}prateleira: {raiz}")
    if origem_lista:
        print(f"  {prefixo}orgs: lista de settings/scraper.yaml (collect_org.organizations)")
    for org in resultado["organizations"]:
        rotulo_org = org.get("slug") or org.get("url") or "?"
        if org.get("falhas") and not org.get("campanhas") and not org.get("total_encontradas"):
            print(f"  {prefixo}org {rotulo_org}: FALHOU "
                  f"{'; '.join(f['erro'] for f in org['falhas'])}")
            continue
        print(
            f"  {prefixo}org {rotulo_org} [{org.get('source') or '?'}"
            f" org_id={org.get('organization_id') or '-'}"
            f"{f' publicas={org['public_total']}' if org.get('public_total') else ''}]: "
            f"encontradas={org['total_encontradas']} criadas={org['criadas']} "
            f"ja_existentes={org['ja_existentes']} falhas={len(org['falhas'])}")
        for camp in org["campanhas"]:
            if camp["resultado"] == "falha":
                print(f"    FALHA {camp['external_id']} {camp['titulo']}: {camp['erro']}")
            else:
                print(f"    {camp['resultado']} {camp['external_id']} "
                      f"{camp['titulo']} [{camp['status'] or '?'}]")
        for aviso in org.get("warnings", []):
            print(f"    AVISO {rotulo_org}: {aviso}")
    print(
        f"  {prefixo}total: encontradas={resultado['total_encontradas']} "
        f"criadas={resultado['total_criadas']} ja_existentes={resultado['total_ja_existentes']} "
        f"falhas={resultado['total_falhas']}")
    if resultado.get("index_changed"):
        print(f"  {prefixo}index.yaml regenerado")
    for aviso in resultado.get("warnings", []):
        print(f"  AVISO: {aviso}")
    print("  próximo passo: clippia scraper decide <external_id> aprovar --destino <tipo/influenciador/campanha>")
    return {"prateleira": str(raiz), "origem_lista_config": origem_lista, **resultado}


def cmd_submit(a, *, provider=None, config_path=None, provider_factory=None) -> dict:
    """Rodada guillaume (P1): submete UM link público no Content Rewards.

    `external_id` vem de `documentos/campanha.yaml` da campanha resolvida por
    `--campaign`. Sessão do browser via contrato `crsubmit` (auto/extension/cdp/profile):
    `--browser auto` (padrão) prefere extensão browse conectada (navegador real); sem ela,
    cai no provider live CDP/Edge dedicado (`_construir_provider_live`).
    `provider`/`provider_factory` são costura de teste, não flag. Sem provider utilizável =
    erro nomeado `browser_indisponivel` (nunca finge envio). Sucesso só com "Clipe enviado"
    no DOM; janela de 30 min/conta barrada = códigos nomeados do `scraper.submit`. TikTok
    upload direto continua manual (app Postiz não aprovado) — aqui só o link entra.
    """
    from core.paths import Campaign
    from core.settings import SETTINGS_ROOT
    from scraper.config import ScraperConfigError, load_scraper_config
    from scraper.submit import SubmitError, run_submit

    campanha = Campaign.find(a.campaign)
    root = campanha.root
    external_id = _external_id_da_campanha(root)
    if not external_id:
        raise SystemExit(
            "scraper submit: external_id ausente em documentos/campanha.yaml "
            f"({root}); rode `clippia scraper project` antes; nada foi enviado"
        )
    url_post = str(getattr(a, "url", "") or "").strip()
    if not url_post.lower().startswith(("http://", "https://")):
        raise SystemExit(
            f"scraper submit: --url deve ser o link público do post (veio {url_post!r}); "
            "nada foi enviado"
        )
    browser_modo = str(getattr(a, "browser", "auto") or "auto").strip().lower()
    provedor = provider
    proprio = False
    modo_resolvido = browser_modo
    if provedor is None:
        if provider_factory is not None:
            fabrica = provider_factory
            caminho_cfg = Path(config_path) if config_path is not None else SETTINGS_ROOT / "scraper.yaml"
            try:
                config = load_scraper_config(caminho_cfg)
            except (ScraperConfigError, OSError) as exc:
                raise SystemExit(f"scraper submit: {exc}") from exc
            try:
                provedor = fabrica(config)
            except Exception as exc:
                codigo = str(getattr(exc, "code", "") or type(exc).__name__)
                raise SystemExit(f"scraper submit: browser_indisponivel: {codigo}") from exc
            proprio = True
        else:
            from factories.campaign.crsubmit import browse_conectado, BrowseSessao
            if browser_modo in ("extension", "browse"):
                modo_resolvido = "extension"
            elif browser_modo == "auto" and browse_conectado():
                modo_resolvido = "extension"
            elif browser_modo == "auto":
                modo_resolvido = "cdp"
            else:
                modo_resolvido = browser_modo
            if modo_resolvido == "extension":
                try:
                    provedor = BrowseSessao()
                except Exception as exc:
                    codigo = str(getattr(exc, "code", "") or type(exc).__name__)
                    raise SystemExit(
                        f"scraper submit: browser_indisponivel: {codigo} "
                        "(extensão browse não conectada; abra o Edge com a extensão browse ativa ou use --browser cdp/profile)") from exc
                proprio = True
            else:
                caminho_cfg = Path(config_path) if config_path is not None else SETTINGS_ROOT / "scraper.yaml"
                try:
                    config = load_scraper_config(caminho_cfg)
                except (ScraperConfigError, OSError) as exc:
                    raise SystemExit(f"scraper submit: {exc}") from exc
                fabrica = _construir_provider_live
                try:
                    provedor = fabrica(config)
                except Exception as exc:
                    codigo = str(getattr(exc, "code", "") or type(exc).__name__)
                    raise SystemExit(
                        f"scraper submit: browser_indisponivel: {codigo} "
                        "(Edge dedicado da porta CDP não subiu/anexou; rode `clippia scraper login` "
                        "se a sessão do CR expirou); nada foi enviado"
                    ) from exc
                proprio = True
    try:
        resultado = run_submit(provedor, external_id, url_post)
    except SubmitError as exc:
        raise SystemExit(f"scraper submit: {exc.code}: {exc}") from exc
    finally:
        if proprio:
            fechar = getattr(provedor, "close", None)
            if callable(fechar):
                try:
                    fechar()
                except Exception:
                    pass
    print(f"=== scraper submit: {resultado['status']} {external_id} ===")
    print(f"  campanha: {root}")
    print(f"  url: {url_post}")
    print(f"  página: {resultado['pagina']}")
    print(f"  confirmação: {resultado['confirmacao']}")
    print(f"  modo_browser: {modo_resolvido}")
    return {
        "campanha": str(root),
        "external_id": external_id,
        "url": url_post,
        "modo_browser": modo_resolvido,
        **resultado,
    }


def _provider_login_padrao(profile_dir, *, headless, channel) -> object:
    """F12: contexto headed do perfil dedicado (login manual, nunca auto-login)."""
    from scraper.sources.browser_playwright import (
        PlaywrightBrowserProvider,
        resolver_profile_dir,
    )

    # Mesma resolução da factory do tick: relativo → raiz do repo; caminhos
    # perigosos recusados nomeados antes de abrir (cmd_login traduz p/ SystemExit).
    return PlaywrightBrowserProvider(
        resolver_profile_dir(profile_dir), headless=headless, channel=channel)


def cmd_login(a, *, provider=None, input_fn=None, config_path=None,
              provider_factory=None) -> dict:
    """F12: login manual no perfil dedicado standalone (D13).

    Abre o contexto **headed** (``headless=False`` sempre, independente do
    ``browser.headless`` do tick) no ``browser.profile_dir`` configurado,
    navega p/ ``https://contentrewards.com/login`` e espera o Enter no stdin
    (``input_fn`` injetável em teste) — o usuário loga na janela; este código
    nunca digita usuário/senha nem lê cookie. Fecha o contexto (só se o
    provider foi construído aqui) e imprime o próximo passo (``scraper tick``).
    Pacote ``playwright`` ausente/perfil travado na abertura = erro nomeado
    (``provider_indisponivel``), sem prompt e sem traceback.
    ``provider_factory(profile_dir, *, headless, channel)`` e ``provider``
    direto são costura de teste (precedente metrics/postiz), não flag.
    """
    from core.settings import SETTINGS_ROOT
    from scraper.config import (
        DEFAULT_BROWSER_PROFILE_DIR,
        ScraperConfigError,
        load_scraper_config,
    )
    from scraper.sources.browser_playwright import (
        LOGIN_URL,
        PlaywrightProviderError,
    )

    caminho_cfg = Path(config_path) if config_path is not None else SETTINGS_ROOT / "scraper.yaml"
    try:
        config = load_scraper_config(caminho_cfg)
    except (ScraperConfigError, OSError) as exc:
        raise SystemExit(f"scraper login: {exc}") from exc
    profile_dir = str(config.browser_profile_dir or "").strip() or DEFAULT_BROWSER_PROFILE_DIR
    channel = str(config.browser_channel or "msedge")

    provedor = provider
    proprio = False
    if provedor is None:
        fabrica = provider_factory or _provider_login_padrao
        try:
            provedor = fabrica(profile_dir, headless=False, channel=channel)
        except PlaywrightProviderError as exc:
            raise SystemExit(f"scraper login: {exc}") from exc
        proprio = True
    perguntar = input_fn or input
    try:
        try:
            provedor.navigate(LOGIN_URL)
        except PlaywrightProviderError as exc:
            raise SystemExit(f"scraper login: {exc}") from exc
        print(f"=== scraper login: perfil dedicado {profile_dir} ===")
        print("  Faça login na janela do Edge que abriu (nenhuma credencial é")
        print("  digitada por este comando; a sessão fica só neste perfil).")
        try:
            perguntar("Enter quando terminar o login: ")
        except EOFError as exc:
            raise SystemExit(
                "scraper login: entrada encerrada (EOF) antes do Enter — "
                "perfil pode estar incompleto; rode o login de novo") from exc
    finally:
        if proprio:
            fechar = getattr(provedor, "close", None)
            if callable(fechar):
                try:
                    fechar()
                except Exception:
                    pass
    print(f"  login salvo no perfil dedicado: {profile_dir}")
    print("  próximo passo: clippia scraper tick")
    return {
        "perfil": profile_dir,
        "url": LOGIN_URL,
        "headless": False,
        "canal": channel,
        "proximo_passo": "clippia scraper tick",
    }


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


_MAPA_DECIDE = {"aprovar": "aprovada", "rejeitar": "rejeitada"}


def _destino_de_texto(texto: str) -> dict:
    """``tipo/influenciador/campanha`` -> mapa validado por ``_segmento_destino``."""
    partes = str(texto).split("/")
    if len(partes) != 3:
        raise SystemExit(
            f"scraper decide: destino_invalido: {texto!r} "
            "(esperado tipo/influenciador/campanha); nada foi escrito"
        )
    mapa = dict(zip(("tipo", "influenciador", "campanha"), partes))
    try:
        return {campo: _segmento_destino(mapa, campo)
                for campo in ("tipo", "influenciador", "campanha")}
    except SystemExit as exc:
        raise SystemExit(
            str(exc).replace("scraper promote:", "scraper decide: destino_invalido:")) from exc


def cmd_decide(a, *, shelf_root=None, clock=None, config=None) -> dict:
    """F2: ``decide <external_id> aprovar|rejeitar [--destino t/i/c]`` (D2/RF9).

    Escreve ``decisao.yaml`` da pasta na prateleira via
    ``shelf.aplicar_decisao`` (cria se ausente; idempotente = mesma
    decisão não toca o arquivo nem ``decided_at``). Pasta inexistente,
    id inválido, destino inválido ou ``decisao.yaml`` ilegível = erro
    nomeado, zero escrita. Cadeado fresco do tick
    (``runs/.tick.lock``, mesma regra de idade do tick) = erro nomeado
    ``tick_em_execucao``, zero escrita; velho = takeover (prossegue).
    ``OSError`` cru da escrita (e da carga da config do cadeado) vira
    ``falha_io`` nomeado (padrão do ``promote``), nunca traceback.
    ``--dry-run`` = zero escrita.
    Nenhuma flag muda diretório: a raiz vem de ``roots.prateleira``.
    ``config`` injetável é costura de teste, não flag.
    """
    from datetime import datetime

    from core.paths import prateleira_root
    from scraper.shelf import ShelfError, aplicar_decisao, pasta_da_campanha

    raiz = Path(shelf_root) if shelf_root is not None else prateleira_root()
    external_id = str(getattr(a, "external_id", "") or "")
    verbo = str(getattr(a, "decisao", "") or "").strip().lower()
    if verbo not in _MAPA_DECIDE:
        raise SystemExit(
            f"scraper decide: decisao_invalida: {verbo!r} (use aprovar|rejeitar); "
            "nada foi escrito"
        )
    destino_texto = getattr(a, "destino", None)
    destino = _destino_de_texto(destino_texto) if destino_texto is not None else None
    try:
        pasta = pasta_da_campanha(raiz, external_id)
    except ShelfError as exc:
        raise SystemExit(f"scraper decide: {exc.code}: {exc}") from exc
    if not pasta.is_dir():
        raise SystemExit(
            f"scraper decide: pasta_inexistente: {pasta} "
            f"(external_id={external_id!r}); nada foi escrito"
        )
    relogio = clock or (lambda: datetime.now().astimezone())
    momento = relogio()
    decided_at = momento.isoformat(timespec="seconds") if hasattr(momento, "isoformat") else str(momento)
    dry_run = bool(getattr(a, "dry_run", False))
    if isinstance(momento, datetime):
        # Respeita o cadeado do tick (mesmo ``runs/.tick.lock`` e mesma
        # janela de takeover por idade, via helpers de ``scraper.tick``):
        # fresco = erro nomeado sem esperar/bloquear; velho/ausente =
        # prossegue. O decide NÃO adquire o cadeado (aquisição completa
        # segue acoplada ao run_id do tick — risco residual, ver progresso).
        from core.settings import SETTINGS_ROOT
        from scraper.config import ScraperConfigError, load_scraper_config
        from scraper.tick import lock_fresco

        cfg = config
        if cfg is None:
            try:
                cfg = load_scraper_config(SETTINGS_ROOT / "scraper.yaml")
            except ScraperConfigError as exc:
                raise SystemExit(f"scraper decide: {exc}") from exc
            except OSError as exc:
                raise SystemExit(f"scraper decide: falha_io: {exc}") from exc
        if lock_fresco(raiz, cfg, relogio):
            raise SystemExit(
                "scraper decide: tick_em_execucao: cadeado runs/.tick.lock "
                f"fresco na prateleira {raiz}; nada foi escrito")
    try:
        resultado = aplicar_decisao(
            pasta, _MAPA_DECIDE[verbo], destino=destino,
            decided_at=decided_at, dry_run=dry_run)
    except ShelfError as exc:
        raise SystemExit(f"scraper decide: {exc.code}: {exc}") from exc
    except OSError as exc:
        raise SystemExit(f"scraper decide: falha_io: {exc}") from exc
    prefixo = "[dry-run] " if dry_run else ""
    print(f"=== scraper decide: {resultado.decisao.get('status')} {external_id} ===")
    print(f"  {prefixo}prateleira: {raiz}")
    print(f"  {prefixo}decisao: {resultado.path} changed={resultado.changed} "
          f"created={resultado.created}")
    print(f"  {prefixo}status={resultado.decisao.get('status')} "
          f"decided_at={resultado.decisao.get('decided_at')} "
          f"destino={resultado.decisao.get('destino')}")
    return {
        "prateleira": str(raiz),
        "external_id": external_id,
        "dry_run": dry_run,
        "changed": resultado.changed,
        "created": resultado.created,
        "path": str(resultado.path),
        "decisao": resultado.decisao,
    }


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


def _warmup_erro(codigo: str, **extra) -> None:
    """Erro nomeado do warmup: JSON ``{erro: <code>}`` no stdout + exit 1."""
    print(json.dumps({"erro": codigo, **extra}, ensure_ascii=False))
    raise SystemExit(1)


def _warmup_parse_dt(valor) -> datetime | None:
    if isinstance(valor, datetime):
        dt = valor
    elif isinstance(valor, date):
        dt = datetime.combine(valor, time.min)
    elif isinstance(valor, str) and valor.strip():
        texto = valor.strip()
        if texto.endswith(("Z", "z")):
            texto = texto[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(texto)
        except ValueError:
            try:
                dt = datetime.combine(date.fromisoformat(texto), time.min)
            except ValueError:
                return None
    else:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _warmup_contexto(a, *, config_path=None, warmup_root=None):
    """Carrega config+estado do warmup (só leitura); erro vira JSON nomeado."""
    from core.settings import SETTINGS_ROOT
    from scraper.config import ScraperConfigError, load_scraper_config
    from scraper.warmup.state import WarmupStateError, carregar_estado

    conta_id = str(getattr(a, "account", "") or "").strip()
    if not conta_id:
        _warmup_erro("conta_nao_encontrada")
    caminho_cfg = Path(config_path) if config_path is not None else SETTINGS_ROOT / "scraper.yaml"
    try:
        config = load_scraper_config(caminho_cfg)
    except ScraperConfigError as exc:
        _warmup_erro("scraper_config_invalido", campo=getattr(exc, "campo", "raiz"))
    except OSError:
        _warmup_erro("config_ilegivel")
    data_txt = getattr(a, "date", None)
    if data_txt:
        try:
            data_ref = date.fromisoformat(str(data_txt))
        except ValueError:
            _warmup_erro("data_invalida")
    else:
        data_ref = date.today()
    try:
        estado = carregar_estado(conta_id, warmup_root)
    except WarmupStateError as exc:
        _warmup_erro(exc.code or "estado_ilegivel")
    return config, estado, conta_id, data_ref


def cmd_warmup_plan(a, *, config_path=None, warmup_root=None) -> dict:
    """F1 (RF5): imprime o plano ``warmup-plan/1`` + ``plan_sha1`` em JSON.

    Zero escrita (nem estado, nem log) e zero sessão: só config + estado são
    lidos. A seed é derivada de data+conta (mesma data = mesmo plano, como o
    replanejamento conferido por sha1 da F2). Sem subcomando ``run`` na F1.
    """
    from scraper.warmup.models import plan_sha1
    from scraper.warmup.planner import WarmupPlanError, planejar

    config, estado, conta_id, data_ref = _warmup_contexto(
        a, config_path=config_path, warmup_root=warmup_root)
    seed = f"{data_ref.isoformat()}:{conta_id}"
    try:
        plano = planejar(conta_id, config, estado, data=data_ref, seed=seed)
    except WarmupPlanError as exc:
        _warmup_erro(exc.code)
    saida = {**plano, "plan_sha1": plan_sha1(plano)}
    print(json.dumps(saida, ensure_ascii=False))
    return saida


def cmd_warmup_status(a, *, config_path=None, warmup_root=None, clock=None) -> dict:
    """F1 (RF12): próximo horário elegível, tetos de hoje e cooldowns, em JSON.

    Lê só config+estado (zero escrita, sem browser). ``hoje`` vem de ``--date``
    quando dado, senão do relógio injetado/``now`` local.
    """
    config, estado, conta_id, data_ref = _warmup_contexto(
        a, config_path=config_path, warmup_root=warmup_root)
    contas = config.warmup.contas if isinstance(config.warmup.contas, dict) else {}
    if conta_id not in contas:
        _warmup_erro("conta_nao_encontrada")
    if getattr(a, "date", None):
        hoje = data_ref
        referencia = datetime.combine(hoje, time.min, tzinfo=timezone.utc)
    elif clock is not None:
        agora = clock()
        referencia = _warmup_parse_dt(agora) or datetime.now(timezone.utc)
        hoje = referencia.date()
    else:
        referencia = datetime.now().astimezone()
        hoje = referencia.date()
    tetos = config.warmup.tetos_globais
    sessoes_hoje = estado.sessoes_por_dia.get(hoje.isoformat(), 0)
    cooldown_h = {
        "like": tetos.cooldown_like_h,
        "follow": tetos.cooldown_follow_h,
        "comment": config.warmup.comentarios.cooldown_alvo_h,
    }
    cooldowns: list[dict] = []
    for chave, entrada in (estado.acoes or {}).items():
        if "|" not in str(chave):
            continue
        alvo, tipo = str(chave).rsplit("|", 1)
        horas = cooldown_h.get(tipo)
        if horas is None:
            continue
        bruto = entrada.get("ultima_vez") if isinstance(entrada, dict) else entrada
        ultima_dt = _warmup_parse_dt(bruto)
        if ultima_dt is None:
            continue
        libera = ultima_dt + timedelta(hours=float(horas))
        if libera > referencia:
            cooldowns.append({
                "alvo": alvo,
                "tipo": tipo,
                "ultima_vez": ultima_dt.isoformat(),
                "cooldown_h": horas,
                "libera_em": libera.isoformat(),
            })
    cooldowns.sort(key=lambda c: c["libera_em"])
    ultima_dt = _warmup_parse_dt(estado.ultima_sessao_at)
    proxima = (
        (ultima_dt + timedelta(hours=float(tetos.gap_min_horas_entre_sessoes))).isoformat()
        if ultima_dt is not None else None)
    saida = {
        "conta": conta_id,
        "data": hoje.isoformat(),
        "sessoes_hoje": sessoes_hoje,
        "teto_diario": tetos.max_sessoes_dia,
        "teto_restante": max(0, tetos.max_sessoes_dia - sessoes_hoje),
        "ultima_sessao_at": estado.ultima_sessao_at,
        "proxima_sessao_elegivel": proxima,
        "gap_min_horas_entre_sessoes": tetos.gap_min_horas_entre_sessoes,
        "comentarios_hoje": estado.comentarios_por_dia.get(hoje.isoformat(), 0),
        "cooldowns": cooldowns,
    }
    print(json.dumps(saida, ensure_ascii=False))
    return saida


def cmd_warmup_run(a, *, config_path=None, warmup_root=None, sessao_factory=None,
                   dormir=None, clock=None) -> dict:
    """F2 (RF6): re-planeja com a mesma seed do ``plan`` e executa só com
    ``--confirm <plan_sha1>`` batendo — sem/divergente = erro nomeado em
    JSON + exit 1 com ZERO sessões (comando de ação real, default off).
    ``sessao_factory``/``dormir``/``clock`` são costura de teste, não flag.
    Com o sha batendo, delega ao executor (1-4 abas no browser declarado)
    e imprime o dict do run (``warmup-run/1``) em JSON. ``ok``/``parcial``/
    ``recusado`` do executor são DADO do run (exit 0); erro nomeado +
    exit 1 fica reservado às recusas pré-execução acima.
    """
    from factories.campaign.warmup import WarmupExecError, executar_warmup
    from scraper.warmup.models import plan_sha1
    from scraper.warmup.planner import WarmupPlanError, planejar

    config, estado, conta_id, data_ref = _warmup_contexto(
        a, config_path=config_path, warmup_root=warmup_root)
    seed = f"{data_ref.isoformat()}:{conta_id}"
    try:
        plano = planejar(conta_id, config, estado, data=data_ref, seed=seed)
    except WarmupPlanError as exc:
        _warmup_erro(exc.code)
    sha1 = plan_sha1(plano)
    confirm = str(getattr(a, "confirm", "") or "").strip()
    if not confirm:
        _warmup_erro("confirmacao_ausente", plan_sha1=sha1)
    if confirm != sha1:
        _warmup_erro("confirmacao_divergente", plan_sha1=sha1)
    abas_bruto = getattr(a, "tabs", 1)
    try:
        abas = int(abas_bruto) if abas_bruto is not None else 1
    except (TypeError, ValueError):
        _warmup_erro("plano_invalido")
    try:
        resultado = executar_warmup(
            conta_id=conta_id, config=config, estado=estado, plano=plano,
            warmup_root=warmup_root, abas=abas, sessao_factory=sessao_factory,
            dormir=dormir, clock=clock)
    except WarmupExecError as exc:
        _warmup_erro(exc.code)
    except OSError:
        _warmup_erro("erro_execucao")
    print(json.dumps(resultado, ensure_ascii=False))
    return resultado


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
        help="tick horário da prateleira: manutenção local + refresh/descoberta (F10; live = Playwright dedicado/Edge pareado, sem provider = só local)",
    )
    ptick.add_argument("--dry-run", action="store_true", help="zero escrita (nem cadeado/índice/pastas); só o plano pelos contadores")
    ptick.set_defaults(fn=cmd_tick)
    pcollect = subs.add_parser(
        "collect",
        help="coleta UMA URL explícita do usuário p/ a prateleira (P3; sem filtro RF20 — URL explícita é intenção; pasta existente = ja_existente, zero escrita)",
    )
    pcollect.add_argument("url", help="URL CR da campanha (ou UUID puro)")
    pcollect.add_argument("--dry-run", action="store_true",
                          help="coleta em memória; zero escrita na prateleira")
    pcollect.set_defaults(fn=cmd_collect)
    pcollect_org = subs.add_parser(
        "collect-org",
        help="baixa TODAS as campanhas de uma ou mais organizações (slug/URL) p/ a prateleira "
             "(sem filtro RF20/tetos — org explícita é intenção; pasta existente = ja_existente; "
             "sem argumentos usa collect_org.organizations de settings/scraper.yaml)",
    )
    pcollect_org.add_argument(
        "orgs", nargs="*", metavar="ORG",
        help="slug ou URL da organização (ex.: reach, https://contentrewards.com/reach); "
             "vários orgs = várias baixadas numa chamada; nenhum = lista do settings/scraper.yaml")
    pcollect_org.add_argument("--dry-run", action="store_true",
                              help="coleta em memória; zero escrita na prateleira")
    pcollect_org.set_defaults(fn=cmd_collect_org)
    psubmit = subs.add_parser(
        "submit",
        help="submete UM link público no Content Rewards da campanha (abre a página, cola o link, envia e confirma 'Clipe enviado')",
    )
    psubmit.add_argument("--campaign", required=True, help="apelido da campanha em settings/campaigns.yaml (external_id de documentos/campanha.yaml)")
    psubmit.add_argument("--url", required=True, help="link público do post já publicado (YouTube/TikTok/...)")
    psubmit.add_argument("--browser", choices=("auto", "extension", "cdp", "profile"), default="auto",
                         help="sessão do browser: auto (padrão, prefere extensão browse conectada; senão CDP/Edge dedicado) | extension (navegador real via browse) | cdp/profile (Edge dedicado/CDP)")
    psubmit.set_defaults(fn=cmd_submit)
    plogin = subs.add_parser(
        "login",
        help="login manual no perfil dedicado (F12): abre headed em contentrewards.com/login, espera Enter, nunca digita credencial",
    )
    plogin.set_defaults(fn=cmd_login)
    pdec = subs.add_parser(
        "decide",
        help="aprova/rejeita a campanha na prateleira (decisao.yaml idempotente; F2/D2)",
    )
    pdec.add_argument("external_id", help="id CR da pasta na prateleira (nome da pasta)")
    pdec.add_argument("decisao", choices=("aprovar", "rejeitar"),
                      help="decisão a registrar")
    pdec.add_argument(
        "--destino",
        metavar="TIPO/INFLUENCIADOR/CAMPANHA",
        default=None,
        help="destino tipo/influenciador/campanha (segmentos sem separador/..)",
    )
    pdec.add_argument("--dry-run", action="store_true",
                      help="mostra o que mudaria; zero escrita")
    pdec.set_defaults(fn=cmd_decide)
    pwarm = subs.add_parser(
        "warmup",
        help="aquecimento de contas (plan/status puros; run = ação real só com --confirm <plan_sha1>)",
    )
    wsubs = pwarm.add_subparsers(dest="warmup_cmd", required=True)
    pwplan = wsubs.add_parser(
        "plan",
        help="imprime o plano warmup-plan/1 + plan_sha1 em JSON (zero escrita, zero navegação)",
    )
    pwplan.add_argument("--account", required=True, help="id da conta em warmup.contas (settings/scraper.yaml)")
    pwplan.add_argument("--date", metavar="AAAA-MM-DD", default=None,
                        help="data do plano (default: hoje)")
    pwplan.set_defaults(fn=cmd_warmup_plan)
    pwstatus = wsubs.add_parser(
        "status",
        help="próximo horário elegível, tetos de hoje e cooldowns em JSON (sem browser)",
    )
    pwstatus.add_argument("--account", required=True, help="id da conta em warmup.contas (settings/scraper.yaml)")
    pwstatus.add_argument("--date", metavar="AAAA-MM-DD", default=None,
                          help="data de referência de hoje (default: hoje)")
    pwstatus.set_defaults(fn=cmd_warmup_status)
    pwrun = wsubs.add_parser(
        "run",
        help="executa o plano re-planejado (mesma seed do plan) em 1-4 abas no browser declarado; "
             "exige --confirm <plan_sha1> (sem ele = recusa nomeada, zero sessões)",
    )
    pwrun.add_argument("--account", required=True, help="id da conta em warmup.contas (settings/scraper.yaml)")
    pwrun.add_argument("--confirm", metavar="SHA1", default=None,
                       help="plan_sha1 impresso pelo `warmup plan`; sem ele NADA executa")
    pwrun.add_argument("--date", metavar="AAAA-MM-DD", default=None,
                       help="data do plano (default: hoje)")
    pwrun.add_argument("--tabs", type=int, choices=(1, 2, 3, 4), default=1,
                       help="abas paralelas no mesmo browser declarado (default 1)")
    pwrun.set_defaults(fn=cmd_warmup_run)
