"""Diagnóstico determinístico de B-roll por slot (PRD broll-integracao-fluxo, Fase 1; fechamento Task 6).

Cruza broll.md x manifesto/arquivo x preflight e classifica cada slot.
Sem LLM. Sem escrita. Sem inventar asset.

Status por slot (enum fechado):
  ok_limpo | pendente | asset_faltando | nao_revisado | nao_confirmado | ia | sensivel | logo_nao_conferido

"nao_confirmado" (Task 6): asset baixado e descrito pela visão, gates automáticos ok, mas sem
confirmação humana (`human_reviewed`/`logo_ok`) — a visão sozinha nunca libera `ok_limpo`.
"logo_nao_conferido" segue para item com `read_by` vazio (descrito à mão, sem olhar a folha).
Evidência (frames.jpg/credit) é sempre apontada. `ok_limpo` só é emitido com confirmação
explícita `logo_ok: true` ou `human_reviewed` no item do manifesto (marca humana; nunca
auto-atribuída). Por slot o diagnóstico expõe `confirmado`, `candidatos` e `proxima_acao`
determinística (interino: download manual via `download-asset`; nunca `broll-discover`
enquanto as Tasks 4-5 do plano seguirem adiadas).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.asset_schema import normalize_human_reviewed
from core.cliplayout import episode_manifest_dir, read_spec, spec_path, version_dir
from core.paths import Campaign
from core.settings import load as settings

from . import broll_plan, recipe as recipe_mod
from . import broll_resolve

SCHEMA = "broll-diagnostico/1"
STATUS = ("ok_limpo", "pendente", "asset_faltando", "nao_revisado", "nao_confirmado", "ia", "sensivel", "logo_nao_conferido")


def _raw_manifest_item(c: Campaign, episode: str, arquivo_nome: str) -> tuple[dict | None, Path | None]:
    """Item cru do manifesto do episódio cujo `file` bate com o nome do vídeo + caminho do manifesto.
    Lê JSON cru (não normalizado) para preservar marcas humanas fora do schema normalizado (ex.: logo_ok).
    Retorna (None, None) se ausente/ilegível/sem match."""
    if not episode or not arquivo_nome:
        return None, None
    mf = episode_manifest_dir(c.root, episode) / "manifesto.json"
    if not mf.is_file():
        return None, mf
    try:
        raw = json.loads(mf.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, mf
    items = raw.get("items") or {}
    if not isinstance(items, dict):
        return None, mf
    # chave = sha1; valor tem "file"
    for it in items.values():
        if isinstance(it, dict) and str(it.get("file") or "") == str(arquivo_nome):
            return it, mf
    # fallback: alguns manifests antigos podem usar outra estrutura
    return None, mf


def _raw_manifest_item_by_path(video: Path, campaign_root: Path | None = None) -> tuple[dict | None, Path | None]:
    """Busca item cru do manifesto dono de `video` (layouts legado e download-asset)."""
    video = Path(video)
    nome = video.name
    man = settings().naming.clipes["manifesto"]
    cands = [video.parent / man / "manifesto.json"]
    if video.parent.name == "broll":
        cands.insert(0, video.parent.parent / man / "manifesto.json")
    ultimo_mf: Path | None = None
    for mf in cands:
        if not mf.is_file():
            continue
        ultimo_mf = mf
        try:
            raw = json.loads(mf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None, mf
        items = (raw or {}).get("items") or {}
        if isinstance(items, dict):
            for it in items.values():
                if isinstance(it, dict) and str(it.get("file") or "") == nome:
                    return it, mf
    return None, ultimo_mf


def _as_dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def _num(v: Any) -> float | None:
    try:
        if v is None or isinstance(v, bool):
            return None
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n != n or n in (float("inf"), float("-inf")):
        return None
    return n


def _duracao_item(it: dict) -> float | None:
    for k in ("duration_s",):
        n = _num(it.get(k))
        if n is not None and n > 0:
            return n
    tech = _as_dict(it.get("technical"))
    n = _num(tech.get("duration_s"))
    if n is not None and n > 0:
        return n
    return None


def _coerencia_src(row: dict, it: dict | None) -> tuple[bool, str | None]:
    """(coerente, motivo). Só avalia quando há item/manifesto com duração conhecida."""
    src_start = _num(row.get("src_start"))
    inicio = _num(row.get("inicio"))
    fim = _num(row.get("fim"))
    if src_start is None:
        return False, "src_start_ausente"
    if src_start < 0:
        return False, "src_start_negativo"
    if inicio is None or fim is None or fim <= inicio:
        return False, "janela_slot_invalida"
    dur_slot = fim - inicio
    if it is None:
        return True, None  # sem manifesto não dá para aferir duração do asset; outro check acusa
    dur_asset = _duracao_item(it)
    if dur_asset is None:
        # sem duração conhecida: não afirmar incoerência; avisar via motivo separado
        return True, "duracao_asset_desconhecida"
    # tolerância pequena para arredondamento/ffprobe
    if src_start + dur_slot > dur_asset + 0.05:
        return False, f"src_incoerente: src_start({src_start:g})+dur_slot({dur_slot:g})>{dur_asset:g}s do asset"
    return True, None


def _logo_confirmado(it: dict) -> bool:
    """Confirmação humana explícita de logo/terceiros. Nunca auto-atribuída.
    Procura marcador manual no item cru: `logo_ok` (top-level) ou `visual.logo_ok`.
    Schema atual não normaliza esse campo — leitura é do JSON cru."""
    if bool(it.get("logo_ok")) is True:
        return True
    visual = _as_dict(it.get("visual"))
    return bool(visual.get("logo_ok")) is True


def _human_confirmado(it: dict | None) -> bool:
    """Confirmação humana registrada: `human_reviewed` {by, at} (Task 2) ou o `logo_ok` legado."""
    if not isinstance(it, dict):
        return False
    if normalize_human_reviewed(it.get("human_reviewed")) is not None:
        return True
    return _logo_confirmado(it)


def _candidatos_do_manifesto(c: Campaign | None, episode: str) -> list[dict]:
    """Itens do manifesto do episódio como candidatos do slot (arquivo/flags) — leitura crua,
    sem escrita. Sem manifesto/sem episódio = []."""
    if c is None or not episode:
        return []
    mf = episode_manifest_dir(c.root, episode) / "manifesto.json"
    if not mf.is_file():
        return []
    try:
        raw = json.loads(mf.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = raw.get("items") or {}
    if not isinstance(items, dict):
        return []
    out = []
    for it in items.values():
        if not isinstance(it, dict) or not it.get("file"):
            continue
        visual = _as_dict(it.get("visual"))
        defaults = _as_dict(it.get("defaults"))
        out.append({
            "arquivo": it.get("file"),
            "sha1": it.get("sha1"),
            "confirmado": _human_confirmado(it),
            "flags": {
                "revisado_humano": normalize_human_reviewed(it.get("human_reviewed")) is not None,
                "descrito_visao": bool(str(visual.get("read_by") or "").strip()),
                "sensitive": bool(str(visual.get("sensitive") or "").strip()),
                "ai_generated": defaults.get("ai_generated"),
                "licenca": defaults.get("license"),
                "duration_s": _duracao_item(it),
            },
        })
    return out


def _proxima_acao(classificacao: str, *, confirmado: bool, candidatos: list[dict],
                  campanha: str, clip_nome: str, dur_slot: float | None) -> str:
    """Próxima ação única e determinística por slot. Interino (Tasks 4-5 adiadas):
    slot sem asset confirmado aponta o download MANUAL via `download-asset` — nunca
    `broll-discover` (comando inexistente)."""
    if classificacao == "ok_limpo":
        return "ok"
    if classificacao == "nao_confirmado":
        cand = next((x for x in candidatos if x.get("arquivo")), candidatos[0] if candidatos else None)
        sha = str((cand or {}).get("sha1") or "")[:12]
        return (f"confirmar {sha} (asset:{sha} — confira folha/credit e registre a confirmação humana)"
                if sha else "confirmar asset (confira folha/credit e registre a confirmação humana)")
    if classificacao == "pendente" and not confirmado:
        janela = dur_slot if dur_slot and dur_slot > 0 else 2.0
        return (f"download-asset --campaign {campanha or '<campanha>'} --clip {clip_nome or '<clip>'} "
                f"--url <link> --start <s> --dur {janela:g} --note \"<o que aparece>\"")
    if not confirmado and candidatos:
        return "confirmar asset (confira folha/credit e registre a confirmação humana)"
    if confirmado:
        return "encaixar (arquivo/src_start/status=ok na linha do slot, após o gate)"
    return "resolver slot (ver motivo)"


def _evidencia(it: dict | None, manifest_path: Path | None, clip_folder: Path, episode: str, arquivo_resolvido: Path | None) -> dict:
    frames = None
    credit = ""
    note = ""
    manifest = str(manifest_path) if manifest_path else None
    if isinstance(it, dict):
        note = str(it.get("note") or "")
        credit = str(it.get("credit") or "")
        fr = str(it.get("frames") or "")
        if fr and manifest_path:
            cand = manifest_path.parent / fr
            frames = str(cand)
        elif arquivo_resolvido is not None:
            # convenção: <manifest_dir>/<nome>.frames.jpg
            cands = []
            man = settings().naming.clipes["manifesto"]
            if arquivo_resolvido.parent.name == "broll":
                cands.append(arquivo_resolvido.parent.parent / man / f"{arquivo_resolvido.name}.frames.jpg")
            cands.append(arquivo_resolvido.parent / man / f"{arquivo_resolvido.name}.frames.jpg")
            for cand in cands:
                if cand.exists():
                    frames = str(cand)
                    break
            if frames is None and cands:
                frames = str(cands[0])  # caminho esperado (pode não existir)
    return {"frames_jpg": frames, "credit": credit, "note": note, "manifesto": manifest}


def _frames_existe(evidencia: dict) -> bool:
    p = evidencia.get("frames_jpg")
    return bool(p) and Path(p).is_file()


def _match_preflight(achados: list[dict] | None, row: dict, arquivo_nome: str | None) -> list[dict]:
    if not achados:
        return []
    out = []
    n = row.get("n")
    inicio = _num(row.get("inicio"))
    arq = str(arquivo_nome or row.get("arquivo") or "")
    for a in achados:
        if not isinstance(a, dict):
            continue
        cod = str(a.get("codigo") or "")
        if not cod.startswith("broll_"):
            continue
        msg = str(a.get("msg") or "")
        t = _num(a.get("t"))
        hit = False
        # match por menção explícita ao ponto/arquivo
        if arq and arq in msg:
            hit = True
        if n is not None and (f"ponto {n} " in msg or f"ponto {n}:" in msg or f"ponto {n}(" in msg):
            hit = True
        # achados globais/de-gap (não pertencem a 1 slot): nunca atribuir por tempo
        global_cod = cod in {"broll_obrigatorio", "broll_plano_invalido", "broll_receita_sem_suporte", "broll_plano_ignorado", "broll_lacuna"}
        # match por tempo (t do achado ~ inicio do slot)
        if not hit and not global_cod and inicio is not None and t is not None and abs(t - inicio) <= 0.06:
            hit = True
        # achados globais/de-gap sem match explícito: não atribuir
        if global_cod and not hit:
            continue
        if hit:
            out.append({"nivel": a.get("nivel"), "codigo": cod, "t": a.get("t"), "msg": msg, "fonte": a.get("fonte") or "preflight.md"})
    return out


def diagnosticar_slot(
    row: dict,
    *,
    c: Campaign | None,
    clip_folder: Path,
    episode: str,
    preflight_achados: list[dict] | None = None,
) -> dict:
    """Classifica 1 slot do broll.md. Determinístico, sem LLM, sem escrita."""
    status_plano = str(row.get("status") or "")
    arquivo = row.get("arquivo")
    arquivo_nome = str(arquivo) if arquivo else None
    inicio = row.get("inicio")
    fim = row.get("fim")
    palavra = row.get("palavra")
    busca = row.get("busca")
    n = row.get("n")

    base: dict[str, Any] = {
        "n": n,
        "inicio": inicio,
        "fim": fim,
        "palavra": palavra,
        "busca": busca,
        "arquivo": arquivo,
        "src_start": row.get("src_start"),
        "status_plano": status_plano,
    }
    _dur_slot = (_num(fim) - _num(inicio)) if (_num(inicio) is not None and _num(fim) is not None) else None
    _campanha = getattr(c, "name", "") if c is not None else ""
    _cands_todos = _candidatos_do_manifesto(c, episode)

    def _res(classificacao: str, motivo: str, *, arquivo_resolvido: Path | None = None,
             manifest_item: dict | None = None, manifest_path: Path | None = None,
             checks: dict | None = None, extra: dict | None = None) -> dict:
        ev = _evidencia(manifest_item, manifest_path, clip_folder, episode, arquivo_resolvido)
        if checks is None:
            checks = {}
        checks.setdefault("frames_existe", _frames_existe(ev))
        logo_ok = _logo_confirmado(manifest_item) if isinstance(manifest_item, dict) else False
        confirmado_item = _human_confirmado(manifest_item)
        checks.setdefault("logo_confirmado", logo_ok)
        checks.setdefault("confirmado", confirmado_item)
        if arquivo_nome and manifest_item is not None:
            cands = [{"arquivo": arquivo_nome, "sha1": (manifest_item.get("sha1") if isinstance(manifest_item, dict) else None),
                      "confirmado": confirmado_item,
                      "flags": {"revisado_humano": normalize_human_reviewed(
                                    manifest_item.get("human_reviewed")) is not None,
                                "descrito_visao": bool(str(_as_dict(manifest_item.get("visual")).get("read_by") or "").strip()),
                                "sensitive": bool(str(_as_dict(manifest_item.get("visual")).get("sensitive") or "").strip()),
                                "ai_generated": _as_dict(manifest_item.get("defaults")).get("ai_generated"),
                                "licenca": _as_dict(manifest_item.get("defaults")).get("license"),
                                "duration_s": _duracao_item(manifest_item)}}]
        else:
            cands = _cands_todos
        confirmado = confirmado_item or any(x.get("confirmado") for x in cands)
        out = {
            **base,
            "classificacao": classificacao,
            "motivo": motivo,
            "arquivo_resolvido": str(arquivo_resolvido) if arquivo_resolvido else None,
            "manifesto": str(manifest_path) if manifest_path else None,
            "manifest_item": _resumo_item(manifest_item),
            "evidencia": ev,
            "checks": checks,
            "achados_preflight": _match_preflight(preflight_achados, row, arquivo_nome),
            "confirmado": confirmado,
            "candidatos": cands,
            "proxima_acao": _proxima_acao(classificacao, confirmado=confirmado, candidatos=cands,
                                         campanha=_campanha, clip_nome=Path(clip_folder).name,
                                         dur_slot=_dur_slot),
        }
        if extra:
            out.update(extra)
        return out

    if status_plano == "pendente":
        return _res("pendente", "slot pendente: arquivo/src_start não preenchidos (status pendente no broll.md)",
                    checks={"arquivo_existe": False, "manifesto_presente": False, "read_by_preenchido": False,
                            "ai_nao": False, "sem_sensivel": False, "src_coerente": False})

    if status_plano == "sem_material":
        return _res("pendente", "sem_material: slot marcado como sem material (não há B-roll utilizável)",
                    checks={"arquivo_existe": False, "manifesto_presente": False, "read_by_preenchido": False,
                            "ai_nao": False, "sem_sensivel": False, "src_coerente": False})

    if status_plano != "ok":
        return _res("pendente", f"status_plano desconhecido: {status_plano!r}",
                    checks={"arquivo_existe": False, "manifesto_presente": False, "read_by_preenchido": False,
                            "ai_nao": False, "sem_sensivel": False, "src_coerente": False})

    # status ok: precisa ter arquivo e ele precisa existir
    if not arquivo_nome:
        return _res("asset_faltando", "status ok mas arquivo vazio/ausente na linha",
                    checks={"arquivo_existe": False, "manifesto_presente": False, "read_by_preenchido": False,
                            "ai_nao": False, "sem_sensivel": False, "src_coerente": False})

    arquivo_resolvido: Path | None = None
    resolve_err = None
    if c is not None:
        try:
            arquivo_resolvido = broll_resolve.resolve_broll_file(arquivo_nome, c, clip_folder, episode)
        except SystemExit as e:
            resolve_err = str(e)
    else:
        # sem Campaign: resolve só caminhos locais simples
        p = Path(arquivo_nome)
        if p.is_absolute():
            arquivo_resolvido = p
        else:
            arquivo_resolvido = clip_folder / settings().naming.clipes["assets"] / arquivo_nome

    if resolve_err is not None:
        return _res("asset_faltando", f"arquivo não resolvido: {resolve_err}",
                    checks={"arquivo_existe": False, "manifesto_presente": False, "read_by_preenchido": False,
                            "ai_nao": False, "sem_sensivel": False, "src_coerente": False})

    assert arquivo_resolvido is not None
    if not arquivo_resolvido.exists():
        return _res("asset_faltando", f"arquivo de B-roll não existe: {arquivo_resolvido}",
                    arquivo_resolvido=arquivo_resolvido,
                    checks={"arquivo_existe": False, "manifesto_presente": False, "read_by_preenchido": False,
                            "ai_nao": False, "sem_sensivel": False, "src_coerente": False})

    # arquivo existe: cruza manifesto
    item, manifest_path = _raw_manifest_item_by_path(arquivo_resolvido)
    if item is None and c is not None:
        # fallback: busca por nome no manifesto do episódio declarado
        item, manifest_path = _raw_manifest_item(c, episode, arquivo_resolvido.name)
    if item is None:
        # arquivo existe mas sem item de manifesto
        return _res("nao_revisado", "arquivo existe mas sem metadados no manifesto do episódio (sem_manifesto)",
                    arquivo_resolvido=arquivo_resolvido, manifest_path=manifest_path,
                    checks={"arquivo_existe": True, "manifesto_presente": False, "read_by_preenchido": False,
                            "ai_nao": False, "sem_sensivel": False, "src_coerente": False})

    visual = _as_dict(item.get("visual"))
    defaults = _as_dict(item.get("defaults"))
    read_by = str(visual.get("read_by") or "").strip()
    ai_generated = defaults.get("ai_generated")
    sensitive = str(visual.get("sensitive") or "").strip()
    src_coerente, src_motivo = _coerencia_src(row, item)
    src_nota = src_motivo if (src_coerente and src_motivo) else None

    checks = {
        "arquivo_existe": True,
        "manifesto_presente": True,
        "read_by_preenchido": bool(read_by),
        "ai_nao": ai_generated is False,
        "sem_sensivel": not bool(sensitive),
        "src_coerente": bool(src_coerente),
    }

    # Prioridade de classificação (problemas primeiro)
    if ai_generated is True:
        return _res("ia", "asset marcado como gerado por IA (ai_generated=true): proibido",
                    arquivo_resolvido=arquivo_resolvido, manifest_item=item, manifest_path=manifest_path,
                    checks=checks)

    if sensitive:
        return _res("sensivel", f"asset marcado como sensível: {sensitive}",
                    arquivo_resolvido=arquivo_resolvido, manifest_item=item, manifest_path=manifest_path,
                    checks=checks)

    if ai_generated is None or not read_by:
        faltas = []
        if ai_generated is None:
            faltas.append("ai_generated não confirmado")
        if not read_by:
            faltas.append("read_by vazio")
        # sem_manifesto já tratado acima; aqui é manifesto presente porém não revisado
        return _res("nao_revisado", "asset não revisado: " + ", ".join(faltas),
                    arquivo_resolvido=arquivo_resolvido, manifest_item=item, manifest_path=manifest_path,
                    checks=checks)

    if not src_coerente:
        return _res("pendente", f"slot ok mas src/duração incoerentes: {src_motivo}",
                    arquivo_resolvido=arquivo_resolvido, manifest_item=item, manifest_path=manifest_path,
                    checks=checks)

    # Passou gates automáticos. Logo/terceiros: sem detector automático.
    frames_ok = _frames_existe(_evidencia(item, manifest_path, clip_folder, episode, arquivo_resolvido))
    logo_ok = _logo_confirmado(item)
    checks["frames_existe"] = frames_ok
    checks["logo_confirmado"] = logo_ok
    checks["confirmado"] = _human_confirmado(item)

    if not checks["confirmado"] and read_by:
        # Baixado e descrito pela visão, gates ok, MAS sem confirmação humana (Task 6/Spec §6.4):
        # a visão sozinha nunca vira ok_limpo — falta o ato humano de confirmar.
        evid = _evidencia(item, manifest_path, clip_folder, episode, arquivo_resolvido)
        partes = ["asset baixado e descrito por visão (read_by), gates automáticos ok, "
                  "MAS sem confirmação humana (human_reviewed/logo_ok)"]
        if src_nota:
            partes[0] += f" (aviso: {src_nota})"
        if not frames_ok:
            partes.append("frames.jpg ausente (gere/rebaixe para evidência)")
        else:
            partes.append("frames.jpg disponível para revisão humana")
        if evid.get("credit"):
            partes.append(f"credit={evid['credit']!r}")
        partes.append("confirme o asset (folha + credit) antes do ok")
        return _res("nao_confirmado", "; ".join(partes),
                    arquivo_resolvido=arquivo_resolvido, manifest_item=item, manifest_path=manifest_path,
                    checks=checks)

    if logo_ok or checks["confirmado"]:
        # Confirmação humana explícita presente (logo_ok legado ou human_reviewed)
        motivo = "asset validado (auto gates ok + confirmação humana)"
        if not frames_ok:
            motivo += "; aviso: frames.jpg não encontrado (evidência ausente)"
        if src_nota:
            motivo += f"; aviso: {src_nota}"
        return _res("ok_limpo", motivo,
                    arquivo_resolvido=arquivo_resolvido, manifest_item=item, manifest_path=manifest_path,
                    checks=checks)

    # Auto gates ok, mas logo não confirmado (estado padrão/honesto)
    evid = _evidencia(item, manifest_path, clip_folder, episode, arquivo_resolvido)
    partes = ["auto gates ok (arquivo+manifesto+read_by+nao_IA+sem_sensivel+src coerente)"]
    if src_nota:
        partes[0] += f" (aviso: {src_nota})"
    if not frames_ok:
        partes.append("frames.jpg ausente (gere/rebaixe para evidência)")
    else:
        partes.append("frames.jpg disponível para revisão humana")
    if evid.get("credit"):
        partes.append(f"credit={evid['credit']!r}")
    partes.append("logo/terceiros NÃO confirmado automaticamente — revisão humana obrigatória")
    return _res("logo_nao_conferido", "; ".join(partes),
                arquivo_resolvido=arquivo_resolvido, manifest_item=item, manifest_path=manifest_path,
                checks=checks)


def _resumo_item(it: dict | None) -> dict | None:
    if not isinstance(it, dict):
        return None
    visual = _as_dict(it.get("visual"))
    defaults = _as_dict(it.get("defaults"))
    return {
        "file": it.get("file"),
        "sha1": it.get("sha1"),
        "duration_s": _duracao_item(it),
        "read_by": str(visual.get("read_by") or "") or None,
        "ai_generated": defaults.get("ai_generated"),
        "sensitive": str(visual.get("sensitive") or "") or None,
        "frames": it.get("frames"),
        "credit": str(it.get("credit") or "") or None,
        "note": str(it.get("note") or "") or None,
        "url": it.get("url"),
        "logo_ok": bool(it.get("logo_ok")) is True or bool(visual.get("logo_ok")) is True,
        "human_reviewed": normalize_human_reviewed(it.get("human_reviewed")),
    }


def diagnosticar_slots(
    *,
    c: Campaign | None,
    clip_folder: Path,
    spec: dict,
    rows: list[dict],
    preflight_achados: list[dict] | None = None,
) -> dict:
    """Diagnóstico por slot. Não carrega nada do disco além de resolver arquivos/manifestos."""
    episode = str(spec.get("episode") or "")
    if c is not None and episode:
        episode = c.episode_id(episode)
    slots = [diagnosticar_slot(row, c=c, clip_folder=clip_folder, episode=episode, preflight_achados=preflight_achados)
             for row in rows]
    resumo = {k: 0 for k in STATUS}
    for s in slots:
        k = s.get("classificacao")
        if k in resumo:
            resumo[k] += 1
    resumo["total"] = len(slots)
    pendencias = [s for s in slots if s.get("classificacao") != "ok_limpo"]
    return {"schema": SCHEMA, "episode": episode, "slots": slots, "resumo": resumo, "pendencias": pendencias}


def _ler_preflight_achados(p: Path | None) -> list[dict]:
    if p is None or not Path(p).is_file():
        return []
    try:
        txt = Path(p).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    # parser local mínimo (evita depender de pendencias para não criar ciclo)
    achados = []
    in_section = False
    for raw in txt.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw.startswith("## "):
            in_section = raw.strip() == "## Achados determinísticos"
            continue
        if not in_section:
            continue
        # - **NIVEL** `codigo` [categoria] (t): msg
        # categoria opcional
        import re
        m = re.match(
            r"^- \*\*(?P<nivel>ERRO|AVISO|INFO)\*\* `(?P<codigo>[^`]+)`(?: \[(?P<categoria>[^\]]+)\])?"
            r" \((?P<t>[-0-9.]+)s\): (?P<msg>.*)$",
            raw.strip(),
        )
        if m:
            achados.append({
                "nivel": m.group("nivel"),
                "codigo": m.group("codigo"),
                "categoria": m.group("categoria") or "",
                "t": float(m.group("t")),
                "msg": m.group("msg"),
                "fonte": str(p),
            })
    return achados


def diagnosticar(
    *,
    c: Campaign,
    clip_folder: Path,
    version: str = "",
    spec_path_in: Path | None = None,
    broll_md: Path | None = None,
    preflight_md: Path | None = None,
    recipe_obj: dict | None = None,
) -> dict:
    """Diagnóstico completo por clipe/versão. Carrega spec/broll.md/preflight.md do disco."""
    clip_folder = Path(clip_folder)
    if spec_path_in is not None:
        sp = Path(spec_path_in)
        vdir = sp.parent
    else:
        vdir = version_dir(clip_folder, version)
        sp = spec_path(vdir)
    if not sp.is_file():
        raise SystemExit(f"spec não encontrado para diagnóstico broll: {sp}")

    spec = read_spec(sp)
    recipe_nome = spec.get("recipe")
    if recipe_obj:
        rec = recipe_obj
    elif recipe_nome:
        rec = recipe_mod.load(recipe_nome, spec.get("overrides"))
    else:
        rec = {}

    if broll_md is None:
        cand = vdir / broll_plan.NOME
        broll_md = cand if cand.is_file() else None
    if preflight_md is None:
        cand = sp.parent / "preflight.md"
        preflight_md = cand if cand.is_file() else None

    preflight_achados = _ler_preflight_achados(preflight_md)

    out: dict[str, Any] = {
        "schema": SCHEMA,
        "clip": clip_folder.name,
        "version": version or ("" if vdir.parent == clip_folder else vdir.name),
        "spec": str(sp),
        "recipe": rec.get("name") or spec.get("recipe"),
        "broll_md": str(broll_md) if broll_md and Path(broll_md).is_file() else None,
        "preflight_md": str(preflight_md) if preflight_md and Path(preflight_md).is_file() else None,
        "broll_enabled": bool((rec.get("broll") or {}).get("enabled")),
        "plano_existe": False,
        "plano_invalido": None,
        "slots": [],
        "resumo": {k: 0 for k in STATUS} | {"total": 0},
        "pendencias": [],
        "achados_preflight_broll": [a for a in preflight_achados if str(a.get("codigo", "")).startswith("broll_")],
    }

    if not broll_md or not Path(broll_md).is_file():
        # sem broll.md: nada a classificar por slot; mas deixa estado explícito
        out["plano_existe"] = False
        return out

    try:
        raw = Path(broll_md).read_text(encoding="utf-8")
        _, rows = broll_plan.parse_doc(raw)
    except broll_plan.PlanoInvalido as e:
        out["plano_existe"] = True
        out["plano_invalido"] = {"msg": str(e), "linha": e.linha}
        return out

    out["plano_existe"] = True
    diag = diagnosticar_slots(c=c, clip_folder=clip_folder, spec=spec, rows=rows, preflight_achados=preflight_achados)
    out["episode"] = diag.get("episode")
    out["slots"] = diag["slots"]
    out["resumo"] = diag["resumo"]
    out["pendencias"] = diag["pendencias"]
    return out


def render_md(diag: dict) -> str:
    """Resumo humano determinístico (derivado do diagnóstico)."""
    linhas = []
    linhas.append(f"# B-roll diagnóstico — {diag.get('clip', '?')} v{diag.get('version', '?')}")
    linhas.append("")
    linhas.append(f"- schema: `{diag.get('schema')}`")
    linhas.append(f"- spec: `{diag.get('spec')}`")
    linhas.append(f"- broll_md: `{diag.get('broll_md') or '(ausente)'}`")
    linhas.append(f"- preflight_md: `{diag.get('preflight_md') or '(ausente)'}`")
    linhas.append(f"- broll_enabled: {'sim' if diag.get('broll_enabled') else 'nao'}")
    inv = diag.get("plano_invalido")
    if inv:
        linhas.append(f"- plano_invalido: {inv.get('msg')}")
    r = diag.get("resumo") or {}
    linhas.append(f"- resumo: total={r.get('total', 0)} ok_limpo={r.get('ok_limpo', 0)} logo_nao_conferido={r.get('logo_nao_conferido', 0)} pendente={r.get('pendente', 0)} asset_faltando={r.get('asset_faltando', 0)} nao_revisado={r.get('nao_revisado', 0)} nao_confirmado={r.get('nao_confirmado', 0)} ia={r.get('ia', 0)} sensivel={r.get('sensivel', 0)}")
    linhas.append("")
    slots = diag.get("slots") or []
    if not slots:
        linhas.append("## Slots")
        if not diag.get("plano_existe"):
            linhas.append("- (sem broll.md / sem slots)")
        else:
            linhas.append("- (nenhum slot)")
        linhas.append("")
        return "\n".join(linhas)
    linhas.append("## Slots")
    for s in slots:
        checks = s.get("checks") or {}
        evid = s.get("evidencia") or {}
        flags = []
        for k in ("arquivo_existe", "manifesto_presente", "read_by_preenchido", "ai_nao", "sem_sensivel", "src_coerente", "frames_existe", "logo_confirmado", "confirmado"):
            if k in checks:
                flags.append(f"{k}={'sim' if checks[k] else 'nao'}")
        linhas.append(f"- n={s.get('n')} {s.get('inicio')}-{s.get('fim')}s palavra=\"{s.get('palavra', '')}\" plano={s.get('status_plano')} => **{s.get('classificacao')}**")
        linhas.append(f"  - motivo: {s.get('motivo')}")
        linhas.append(f"  - arquivo: {s.get('arquivo') or '-'} | resolvido: `{s.get('arquivo_resolvido') or '-'}`")
        linhas.append(f"  - manifesto: `{s.get('manifesto') or '-'}` | frames: `{evid.get('frames_jpg') or '-'}` | credit: {evid.get('credit') or '-'}")
        linhas.append(f"  - confirmado: {'sim' if s.get('confirmado') else 'nao'} | proxima_acao: {s.get('proxima_acao') or '-'}")
        for cand in s.get("candidatos") or []:
            cf = cand.get("flags") or {}
            linhas.append(f"  - candidato: {cand.get('arquivo')} sha={str(cand.get('sha1') or '')[:12]} "
                          f"confirmado={'sim' if cand.get('confirmado') else 'nao'} "
                          f"descrito_visao={'sim' if cf.get('descrito_visao') else 'nao'} "
                          f"sensitive={'sim' if cf.get('sensitive') else 'nao'} "
                          f"ai_generated={cf.get('ai_generated')} licenca={cf.get('licenca')} duration_s={cf.get('duration_s')}")
        if flags:
            linhas.append(f"  - checks: {', '.join(flags)}")
        for a in s.get("achados_preflight") or []:
            linhas.append(f"  - preflight: **{a.get('nivel')}** `{a.get('codigo')}` ({a.get('t')}s): {a.get('msg')}")
    linhas.append("")
    return "\n".join(linhas)
