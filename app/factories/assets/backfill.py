"""Backfill de visão para manifestos de EPISÓDIO (`assets/<ep>/_manifest/manifesto.json`,
episode-assets/2) — o irmão de episódio do `assets-describe` (que só cobre imagens/** da
biblioteca global).

Reaproveita `describe.describe_image` sobre a folha `<arquivo>.frames.jpg` (cache L1 por
sha1 da folha via params image_sha1): item magro/pendente (visual vazio, ou
description == note digitada, ou tags vazias, ou read_by vazio — ver `eh_magro`) é
re-descrito SEM tocar no mp4; folha ausente é gerada de `sheet()` (ffmpeg fps=1 tile) a
partir do vídeo antes de descrever. Falha de VISÃO (exceção de rede/cliente ou resposta
inválida) PARA o lote na hora — nada de loopar queimando cota: o que já foi gravado fica
gravado (manifesto salvo a cada sucesso da adoção; no backfill, salvo no fim do trecho
processado e também antes de parar), o resto fica pendente explícito
(`describe_status="pending"`, visual sem read_by/tags) para rodar de novo.

`adotar_orfaos_episodio`: vídeos órfãos (mp4/webm/mov sem entrada no manifesto do episódio)
ganham folha + visão + item com `origem_legada` explícita. URL/source só vêm de sidecar
`.meta.json` legado quando ele existe ao lado — nunca se inventa URL. Duplicata por sha1
(ou por nome de arquivo já no manifesto) é pulada: idempotente, sem duplicar item e sem
sobrescrever visual rico existente.

Backup: antes da primeira escrita num manifesto EXISTENTE, cópia datada
`manifesto.bak-<YYYYMMDD-HHMMSS>.json` na mesma pasta `_manifest/` (o nome não casa com
`manifesto.json`, então o catálogo não o lê como fonte). Toda escrita de manifesto é a
atômica existente (`save_episode_manifest` -> `core.atomicio.write_json`).
"""
from __future__ import annotations

import re
import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

from core.hashing import sha1_file
from core.llm_client import mask
from . import describe as assets_describe
from . import manifest as assets_manifest
from . import meta as assets_meta

VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv"}


def eh_magro(item: dict | None) -> bool:
    """Item de episódio pendente/magro: visual inválido pelo portão estrito OU
    description == note (nota digitada vestida de descrição) OU tags vazias/read_by vazio
    (já cobertos pelo portão). Item rico de stock (tags+read_by Nemotron, description da
    folha) NÃO é magro — a menos que description==note, quando conta como magro."""
    it = item or {}
    v = assets_meta.normalize_visual(it.get("visual") or {})
    desc = str(v.get("description") or "")
    note = str(it.get("note") or "")
    if desc.strip() and desc == note:
        return True
    return bool(assets_describe.visual_erros(v))


def _resolver_describer(describer: Callable | None, client: Any | None, model: str):
    """-> (funcao folha -> (bloco, erro, requisicoes_rede), contador de requisições).

    Injetado: `describer` no protocolo do download (`folha -> (bloco, erro)`) ou `client`
    LLM (caminho real via `describe_image`, com contagem de requisições). Sem nenhum dos
    dois: monta o cliente NVIDIA padrão (mesma porta do `assets-describe`)."""
    stats = {"requisicoes": 0}

    if describer is not None:
        def via_describer(folha: Path):
            bloco, err = describer(folha)
            return bloco, err, 0
        return via_describer, stats

    if client is None:
        client, _catalogo, _chave = assets_describe.make_client(model)
    from core import prompt_store
    prompt = prompt_store.load(assets_describe.PROMPT_ID, assets_describe.PROMPT_VERSION)
    today = date.today().isoformat()

    def via_cliente(folha: Path):
        try:
            bloco, err, reqs = assets_describe.describe_image_with_fallback(
                client, folha, model=model, prompt=prompt, today=today)
        except Exception as e:
            # Sem isto a exceção zerava a conta (relatório dizia "0 requisições" com 8 gastas).
            stats["requisicoes"] += int(getattr(e, "requests_rede", 0) or 0)
            raise
        stats["requisicoes"] += int(reqs or 0)
        return bloco, err, int(reqs or 0)
    return via_cliente, stats


def _folha(video: Path, out: Path, sheet_fn: Callable | None) -> bool:
    """Gera a folha `out` a partir do vídeo (nunca sobrescreve folha existente).

    Sondeia a duração (probe tolerante, já usado no fluxo) e passa `dur_s` à folha:
    sem duração a grade antiga caía no teto fixo (asset curto ganhava grade 6x4 preta,
    órfão longo era truncado). `sheet_fn` injetada sem o parâmetro `dur_s` (chamadores
    antigos/testes) é chamada com 2 args como antes."""
    if out.is_file():
        return True
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        dur_s = assets_manifest.probe(video).get("duration_s")
    except Exception:
        dur_s = None
    if sheet_fn is not None:
        import inspect
        try:
            params = inspect.signature(sheet_fn).parameters
        except (TypeError, ValueError):
            params = {}
        if "dur_s" in params or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
            return bool(sheet_fn(video, out, dur_s=dur_s))
        return bool(sheet_fn(video, out))
    from factories.download.asset import sheet as sheet_padrao
    return bool(sheet_padrao(video, out, dur_s=dur_s))


def _backup(manifest_path: Path) -> Path | None:
    if not manifest_path.is_file():
        return None
    dest = manifest_path.with_name(
        f"{manifest_path.stem}.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json")
    shutil.copy2(manifest_path, dest)
    return dest


def mensagem_acionavel_falha(*, erro: str, folha: Path | None, manifesto: Path | None,
                            sha1: str = "", arquivo: str = "", duracao_s=None,
                            largura=None, altura=None, termo: str = "") -> str:
    """Mensagem única e autocontida de falha de visão (pending NUNCA silencioso).

    O agente/IA da sessão seguinte copia isto e preenche o item à mão lendo a
    folha — sem procurar caminho, manifesto nem schema. O erro vai mascarado/
    truncado (sem segredo); nunca inventa proveniência."""
    folha_s = str(folha) if folha else "(folha nao informada)"
    man_s = str(manifesto) if manifesto else "(manifesto nao informado)"
    sha_s = str(sha1 or "")
    dim = ""
    if duracao_s is not None or largura is not None or altura is not None:
        dim = f"duracao_s={duracao_s}, width={largura}, height={altura}; "
    termo_s = str(termo or "").strip()
    prova = ("prova: `clippia assets-find --video" + (f" {termo_s}" if termo_s else " <termo>") + "`")
    return (
        f"FALHA DE VISAO (pending acionavel): erro={mask(str(erro or ''))[:200]!r} | "
        f"arquivo={arquivo or '?'} | sha1={sha_s} | folha={folha_s} | manifesto_global={man_s} | "
        f"INSTRUCOES p/ a sessao seguinte: abra a folha {folha_s} e leia-a voce mesmo; "
        f"no manifesto {man_s}, item sha1={sha_s}: ponha describe_status=\"manual\" "
        f"(NUNCA read_by de visao), visual.read_by=[\"manual:framesheet <agora ISO> (humano/agente)\"], "
        f"visual.tags/scene/description/sensitive SO do visivel na folha (pessoa/violencia/marca -> sensitive); "
        f"{dim}duration_s/width/height do probe ja gravado; preserve describe_error anterior verbatim; "
        f"rode `clippia assets-catalog build` e {prova}.")


def _log_falha_acionavel(msg: str, *, folha: Path | None = None, manifesto: Path | None = None,
                         sha1: str = "", arquivo: str = "", log=None) -> None:
    """Grava a mensagem acionável no log centralizado (.cache/clippia/*.jsonl) E no `log`
    do chamador (resumo do comando) — falha de visão nunca termina em pending silencioso."""
    try:
        from core import log as clog
        clog.error(msg, folha=str(folha) if folha else "", manifesto=str(manifesto) if manifesto else "",
                   sha1=str(sha1 or ""), arquivo=str(arquivo or ""))
    except Exception:
        pass
    try:
        (log or print)(msg)
    except Exception:
        pass


def _marca_pendente(item: dict, motivo: str = "") -> None:
    """Falha de visão: pendente EXPLÍCITO e honesto — visual vazio (sem read_by/tags) em vez do
    lixo anterior (nota digitada como description / read_by='campanha'). Nunca parece descrito.
    P8: o motivo (mascarado/truncado, sem segredo) fica em `describe_error` no próprio item —
    ninguém precisava responder 'por que falhou?' lendo log de sessão."""
    item["describe_status"] = "pending"
    item["describe_error"] = mask(str(motivo or ""))[:200]
    item["visual"] = assets_meta.normalize_visual({"description": "", "tags": [], "read_by": ""})


def _dirs(campaign_root: Path, episode: str):
    """(broll legado, _manifest legado) — leitura/fallback. A escrita nova vai
    p/ os destinos primários em `_destinos` (global quando o broll está ativo)."""
    from core.cliplayout import episode_assets_dir, episode_manifest_dir
    return episode_assets_dir(campaign_root, episode), episode_manifest_dir(campaign_root, episode)


def _destinos(campaign_root: Path, episode: str):
    """(frames_dir primário, manifest_path primário) do episódio: `.metadata/frames/` +
    manifesto global quando o broll está ativo p/ a campanha; senão o `_manifest/` legado.
    A folha legada existente continua legível como folha do item (fallback na leitura)."""
    from core.cliplayout import episode_manifest_dir, episode_manifest_path
    from core.paths import broll_para_campanha, broll_subdir
    br = broll_para_campanha(Path(campaign_root))
    frames_dir = broll_subdir("frames", br) if br is not None else None
    if frames_dir is None:
        frames_dir = episode_manifest_dir(Path(campaign_root), episode)
    return frames_dir, episode_manifest_path(Path(campaign_root), episode)


def _video_do_item(broll_dir: Path, ep_dir: Path, item: dict) -> Path | None:
    arquivo = str(item.get("file") or "")
    if not arquivo:
        return None
    nome = Path(arquivo).name
    sha = str(item.get("sha1") or "")
    cands: list[Path] = []
    br = None
    try:
        from core.paths import broll_para_campanha
        # broll_dir é legado (<campanha>/assets/<ep>/broll): campanha = bisavô dele quando no layout.
        camp = broll_dir.parent.parent.parent if broll_dir.name == "broll" else None
        br = broll_para_campanha(camp) if camp is not None else None
    except Exception:
        br = None
    if br is not None:
        cands += [br / nome]
        if sha:
            cands.append(br / f"{sha[:12]}-{nome}")
    cands += [broll_dir / nome, ep_dir / nome, broll_dir / arquivo, ep_dir / arquivo]
    for cand in cands:
        if cand.is_file():
            return cand
    return None


def list_episodes(campaign_root: Path) -> list[str]:
    """Episódios com manifesto (legado `<campanha>/assets/<ep>/_manifest/` e/ou
    global `.metadata/manifests/<campanha>-<ep>.json`), ordenado, sem repetir."""
    from core.settings import load as settings
    from core.cliplayout import episodios_globais
    campaign_root = Path(campaign_root)
    man_dir = settings().naming.clipes.get("manifesto", "_manifest")
    assets_dir = campaign_root / settings().paths.pastas.get("assets", "assets")
    eps: set[str] = set(episodios_globais(campaign_root))
    if assets_dir.is_dir():
        eps |= {d.name for d in assets_dir.iterdir()
                if d.is_dir() and (d / man_dir / "manifesto.json").is_file()}
    return sorted(eps)


def backfill_episode(campaign_root: Path, episode: str, *, describer: Callable | None = None,
                     client: Any | None = None, model: str = assets_describe.DEFAULT_MODEL,
                     force: bool = False, limit: int = 0, dry_run: bool = False,
                     sheet_fn: Callable | None = None, log=print) -> dict:
    """Re-descreve os itens magros de UM episódio a partir da folha (sem tocar no mp4).

    -> {episode, total, alvos, descritas, ja_estavam, erros [(arquivo, msg)],
        parou_em_erro, chamadas, requisicoes_rede, backup, dry_run}
    Falha de visão (exceção do describer/cliente ou bloco inválido) PARA o lote: os
    sucessos anteriores já estão salvos e o restante fica pendente rastreável."""
    from core.cliplayout import load_episode_manifest, save_episode_manifest
    campaign_root = Path(campaign_root)
    broll_dir, manifest_dir = _dirs(campaign_root, episode)
    frames_dir, manifest_path = _destinos(campaign_root, episode)
    manifesto = load_episode_manifest(campaign_root, episode)
    itens: dict = manifesto.get("items") or {}
    alvos = [sha for sha in sorted(itens) if force or eh_magro(itens[sha])]
    if limit and limit > 0:
        alvos = alvos[:limit]
    res = {"episode": episode, "total": len(itens), "alvos": len(alvos), "descritas": 0,
           "ja_estavam": len(itens) - len(alvos), "erros": [], "parou_em_erro": False,
           "chamadas": 0, "requisicoes_rede": 0, "backup": None, "dry_run": dry_run}
    if dry_run:
        for sha in alvos:
            log(f"  [dry-run] descreveria a folha de: {itens[sha].get('file') or sha[:12]}")
        log(f"episódio {episode}: {res['alvos']} magro(s) de {res['total']} item(ns); "
            f"{res['ja_estavam']} já rico(s) intocado(s) [dry-run, nada escrito]")
        return res

    descrever, stats = _resolver_describer(describer, client, model)
    ep_dir = manifest_dir.parent
    mudou = False
    backup_feito = False

    def _salvar():
        nonlocal mudou, backup_feito
        if not mudou:
            return
        if not backup_feito:
            res["backup"] = _backup(manifest_path)
            backup_feito = True
        save_episode_manifest(campaign_root, episode, manifesto)
        mudou = False

    for sha in alvos:
        item = itens[sha]
        arquivo = str(item.get("file") or sha[:12])
        frames_nome = Path(str(item.get("frames") or f"{arquivo}.frames.jpg")).name
        folha_legada = manifest_dir / frames_nome
        folha = frames_dir / frames_nome
        if not folha.is_file() and folha_legada.is_file():
            folha = folha_legada          # folha legada existente é a folha do item (leitura)
        if not folha.is_file():
            video = _video_do_item(broll_dir, ep_dir, item)
            if video is None or not _folha(video, folha, sheet_fn):
                _motivo = f"folha ausente e geração falhou: {folha}"
                res["erros"].append((arquivo, _motivo))
                _marca_pendente(item, _motivo)
                _log_falha_acionavel(mensagem_acionavel_falha(
                    erro=_motivo, folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arquivo,
                    duracao_s=item.get("duration_s"), largura=item.get("width"), altura=item.get("height")),
                    folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arquivo, log=log)
                mudou = True
                continue
        res["chamadas"] += 1
        try:
            bloco, err, _reqs = descrever(folha)
        except Exception as e:                      # rede/cliente/quota (ex.: 503): PARA, não boucle
            _motivo = f"{type(e).__name__}: {e}"
            res["erros"].append((arquivo, f"{type(e).__name__}: {mask(str(e))[:200]}"))
            res["parou_em_erro"] = True
            _marca_pendente(item, _motivo)          # falha explícita e rastreável, nunca sucesso
            _log_falha_acionavel(mensagem_acionavel_falha(
                erro=_motivo, folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arquivo,
                duracao_s=item.get("duration_s"), largura=item.get("width"), altura=item.get("height")),
                folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arquivo, log=log)
            mudou = True
            _salvar()
            break
        if err or not bloco:
            _motivo = str(err or "describer não devolveu bloco visual")
            res["erros"].append((arquivo, _motivo))
            res["parou_em_erro"] = True
            _marca_pendente(item, _motivo)
            _log_falha_acionavel(mensagem_acionavel_falha(
                erro=_motivo, folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arquivo,
                duracao_s=item.get("duration_s"), largura=item.get("width"), altura=item.get("height")),
                folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arquivo, log=log)
            mudou = True
            _salvar()
            break
        bloco = assets_meta.normalize_visual(bloco)
        erros_v = assets_describe.visual_erros(bloco)
        if erros_v:                                 # inválido: PARA sem sobrescrever com lixo
            _motivo = "visual inválido: " + "; ".join(erros_v)
            res["erros"].append((arquivo, _motivo))
            res["parou_em_erro"] = True
            _marca_pendente(item, _motivo)
            _log_falha_acionavel(mensagem_acionavel_falha(
                erro=_motivo, folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arquivo,
                duracao_s=item.get("duration_s"), largura=item.get("width"), altura=item.get("height")),
                folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arquivo, log=log)
            mudou = True
            _salvar()
            break
        item["visual"] = bloco
        item["describe_status"] = "described"
        item["describe_error"] = ""
        res["descritas"] += 1
        mudou = True
        _salvar()
        log(f"  descrita: {arquivo}  [{bloco.get('scene')}/{bloco.get('framing')}, "
            f"tags: {', '.join(bloco['tags'][:6])}]")
    _salvar()
    res["requisicoes_rede"] = int(stats["requisicoes"])
    log(f"episódio {episode}: descritas {res['descritas']}, já estavam {res['ja_estavam']}, "
        f"erros {len(res['erros'])} | alvos {res['alvos']} de {res['total']} | "
        f"chamadas {res['chamadas']}, requisições de rede novas: {res['requisicoes_rede']}"
        + (" | PAROU na 1ª falha de visão (sem loop)" if res["parou_em_erro"] else ""))
    for arquivo, msg in res["erros"]:
        log(f"  ERRO {arquivo}: {msg}")
    if res["backup"]:
        log(f"  backup do manifesto: {res['backup']}")
    return res


def _video_id_do_nome(nome: str) -> str:
    """ID de vídeo (11 chars) embutido no nome de arquivo de download manual
    (`<slug>-<id11>.mp4` / `<slug>-<id11>-<t>s.mp4`); vazio quando não há token id."""
    m = re.search(r"-([A-Za-z0-9_-]{11})(?:-|$)", Path(nome).stem)
    return m.group(1) if m else ""


def _sidecar_video(manifest_dir: Path, fonte_dir: Path, arquivo: str) -> dict | None:
    """Sidecar legado `<arquivo>.meta.json` (video-meta v1 ou v2) ao lado do manifesto ou
    do vídeo -> normalize_video_meta; ausente/ilegível -> None (nunca inventa proveniência)."""
    for cand in (manifest_dir / f"{arquivo}.meta.json", fonte_dir / f"{arquivo}.meta.json"):
        if cand.is_file():
            try:
                from core.atomicio import read_json
                bruto = read_json(cand)
            except (OSError, ValueError):
                continue
            if isinstance(bruto, dict) and bruto:
                from . import schema as S
                return S.normalize_video_meta(bruto)
    return None


def adotar_orfaos_episodio(campaign_root: Path, episode: str, fonte_dir: Path, *,
                           describer: Callable | None = None, client: Any | None = None,
                           model: str = assets_describe.DEFAULT_MODEL, limit: int = 0,
                           dry_run: bool = False, sheet_fn: Callable | None = None,
                           log=print) -> dict:
    """Adota vídeos órfãos de `fonte_dir` (pasta do episódio: `broll/` no layout oficial ou
    a pasta plana legada) no manifesto do episódio — SEM mover o arquivo, SEM inventar URL.

    Cada órfão novo: probe + sha1 -> folha no `_manifest/` -> visão -> item com
    `origem_legada` explícita e `describe_status`. Quem já está no manifesto (por sha1 ou
    por nome de arquivo — cópia duplicada física) é pulado: rodar de novo não duplica item
    nem sobrescreve visual rico. Exceção de visão (rede/quota/cliente) PARA o lote;
    bloco inválido vira item pendente e o lote segue para o próximo arquivo.
    -> {episode, fonte_dir, adotados, pulados [(arquivo, motivo)], erros, parou_em_erro,
        chamadas, requisicoes_rede, backup, dry_run}"""
    from core.cliplayout import load_episode_manifest, save_episode_manifest
    campaign_root = Path(campaign_root)
    fonte_dir = Path(fonte_dir)
    if not fonte_dir.resolve().is_relative_to(campaign_root.resolve()):
        raise SystemExit(f"--episode/fonte fora da campanha: {fonte_dir}")
    if any(p in (".clippia", "bruto") for p in fonte_dir.parts):
        raise SystemExit(f"fonte de adoção em pasta somente-leitura: {fonte_dir}")
    _broll_dir, manifest_dir = _dirs(campaign_root, episode)
    frames_dir, manifest_path = _destinos(campaign_root, episode)
    manifesto = load_episode_manifest(campaign_root, episode)
    itens: dict = manifesto.get("items") or {}
    conhecidos_sha = {str(s).lower() for s in itens}
    conhecidos_nome = {Path(str(it.get("file") or "")).name.lower() for it in itens.values()}
    res = {"episode": episode, "fonte_dir": str(fonte_dir), "adotados": 0, "pulados": [],
           "erros": [], "parou_em_erro": False, "chamadas": 0, "requisicoes_rede": 0,
           "backup": None, "dry_run": dry_run}
    arquivos = sorted(p for p in fonte_dir.iterdir()
                      if p.is_file() and p.suffix.lower() in VIDEO_EXTS) if fonte_dir.is_dir() else []
    if dry_run:
        for arq in arquivos:
            sha = sha1_file(arq)
            motivo = ("sha1 já no manifesto" if sha.lower() in conhecidos_sha
                      else "arquivo já no manifesto" if arq.name.lower() in conhecidos_nome else "")
            if motivo:
                res["pulados"].append((arq.name, motivo))
            else:
                res["adotados"] += 1
                conhecidos_sha.add(sha.lower())
                log(f"  [dry-run] adotaria: {arq.name} (sha1 {sha[:12]})")
                if limit and res["adotados"] >= limit:
                    break
        log(f"episódio {episode}: {res['adotados']} órfão(s) adotável(is) em {fonte_dir}, "
            f"{len(res['pulados'])} pulado(s) [dry-run, nada escrito]")
        return res

    descrever, stats = _resolver_describer(describer, client, model)
    backup_feito = False

    def _salvar():
        nonlocal backup_feito
        if not backup_feito:
            res["backup"] = _backup(manifest_path)
            backup_feito = True
        save_episode_manifest(campaign_root, episode, manifesto)

    for arq in arquivos:
        if limit and res["adotados"] >= limit:
            break
        sha = sha1_file(arq)
        if sha.lower() in conhecidos_sha:
            res["pulados"].append((arq.name, f"duplicata física por sha1 {sha[:12]} (já adotado)"))
            continue
        if arq.name.lower() in conhecidos_nome:
            res["pulados"].append((arq.name, "arquivo já no manifesto"))
            continue
        folha = frames_dir / f"{arq.name}.frames.jpg"
        if not _folha(arq, folha, sheet_fn):
            _motivo = f"geração da folha falhou: {folha}"
            res["erros"].append((arq.name, _motivo))
            _log_falha_acionavel(mensagem_acionavel_falha(
                erro=_motivo, folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arq.name),
                folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arq.name, log=log)
            continue
        res["chamadas"] += 1
        visual = None
        falha = ""
        try:
            bloco, err, _reqs = descrever(folha)
        except Exception as e:                      # rede/quota/cliente: PARA, não boucle
            _motivo = f"{type(e).__name__}: {e}"
            res["erros"].append((arq.name, f"{type(e).__name__}: {mask(str(e))[:200]}"))
            res["parou_em_erro"] = True
            _log_falha_acionavel(mensagem_acionavel_falha(
                erro=_motivo, folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arq.name),
                folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arq.name, log=log)
            break
        if err or not bloco:
            falha = str(err or "describer não devolveu bloco visual")
        else:
            bloco = assets_meta.normalize_visual(bloco)
            erros_v = assets_describe.visual_erros(bloco)
            if erros_v:
                falha = "visual inválido: " + "; ".join(erros_v)
            else:
                visual = bloco
        probe = assets_manifest.probe(arq)
        sc = _sidecar_video(manifest_dir, fonte_dir, arq.name)
        src_sc = (sc or {}).get("source") if isinstance((sc or {}).get("source"), dict) else {}
        url = str(src_sc.get("page") or "")
        video_id = str(src_sc.get("video_id") or "") or _video_id_do_nome(arq.name)
        if not url and video_id:
            m = re.search(r"(?:v=|shorts/|youtu\.be/|embed/)([A-Za-z0-9_-]{6,20})", url or "")
            video_id = m.group(1) if m else video_id
        title = str(src_sc.get("title") or "")
        rel_camp = arq.relative_to(campaign_root).as_posix() if arq.is_relative_to(campaign_root) else arq.as_posix()
        item = {
            "file": arq.name,
            "sha1": sha,
            "duration_s": probe.get("duration_s"),
            "width": probe.get("width"),
            "height": probe.get("height"),
            "frames": folha.name,
            "used_in": [],
            "downloaded_at": str(src_sc.get("downloaded_at") or ""),
            "note": "",
            "url": url,
            "video_id": video_id,
            "title": title,
            "source": {"site": src_sc.get("site", ""), "page": url, "title": title,
                       "channel": src_sc.get("channel", ""), "upload_date": src_sc.get("upload_date", ""),
                       "downloaded_at": str(src_sc.get("downloaded_at") or "")},
            "defaults": (dict(sc["defaults"]) if sc and isinstance(sc.get("defaults"), dict)
                         and sc["defaults"].get("license") else
                         {"license": "unknown", "ai_generated": False}),
            "credit": str((sc or {}).get("credit") or ""),
            "visual": visual if visual else assets_meta.normalize_visual(
                {"description": "", "tags": [], "read_by": ""}),
            "origem_legada": ("órfão adotado por assets-describe-episode --adopt-orphans "
                              "(2026-12-20); sem manifesto anterior — url/source só do sidecar "
                              "legado quando presente, nunca inventados; "
                              f"arquivo mantido no lugar: {rel_camp}"),
            "origem_path": rel_camp,
            "describe_status": "described" if visual else "pending",
            "describe_error": "" if visual else mask(falha)[:200],
        }
        itens[sha] = item
        manifesto["items"] = itens
        conhecidos_sha.add(sha.lower())
        conhecidos_nome.add(arq.name.lower())
        res["adotados"] += 1
        _salvar()
        if falha:
            res["erros"].append((arq.name, falha + " (item pendente no manifesto)"))
            log(f"  pendente: {arq.name} — {falha}")
            _log_falha_acionavel(mensagem_acionavel_falha(
                erro=falha, folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arq.name,
                duracao_s=item.get("duration_s"), largura=item.get("width"), altura=item.get("height")),
                folha=folha, manifesto=manifest_path, sha1=sha, arquivo=arq.name, log=log)
        else:
            log(f"  adotada: {arq.name} (sha1 {sha[:12]}, tags: {', '.join(visual['tags'][:6])})")
    res["requisicoes_rede"] = int(stats["requisicoes"])
    log(f"episódio {episode}: {res['adotados']} órfão(s) adotado(s), {len(res['pulados'])} pulado(s), "
        f"{len(res['erros'])} erro(s) | chamadas {res['chamadas']}, "
        f"requisições de rede novas: {res['requisicoes_rede']}"
        + (" | PAROU na 1ª falha de visão (sem loop)" if res["parou_em_erro"] else ""))
    for nome, msg in res["erros"]:
        log(f"  ERRO {nome}: {msg}")
    if res["backup"]:
        log(f"  backup do manifesto: {res['backup']}")
    return res
