"""Registro de aprovação de clipe (`clip-review/1`).

`clippia clip-review` é comando do USUÁRIO (GR.7): a IA nunca roda este comando.
Grava `_fontes/<versão>/review.json` (layout novo) ou `<rn>.review.json` (legado),
preso ao sha1 do MP4 e do `clip.json`, com estado, motivo, rótulos por efeito e
histórico. O índice da campanha (`.clippia/avaliacao/revisoes.jsonl`) é derivado
e regenerável com `--reindex`.

Estados: rascunho (implícito, sem review.json), aprovado, rejeitado,
desatualizado (mp4_sha1 mudou), postado (derivado do tracking.md).
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from core.atomicio import append_jsonl, read_json, write_json, write_text
from core.hashing import sha1_file
from core.cliplayout import parse_clip_ref, scan_clips, version_dir, layout_of
from core.paths import Campaign

SCHEMA = "clip-review/1"

# Motivos de rejeição fechados (PRD §12.3). `outro` exige nota.
MOTIVOS_FECHADOS = {
    "compreensao", "gancho", "corte_emenda",
    "efeito_fora_de_hora", "efeito_errado", "efeito_generico",
    "efeito_excesso", "efeito_faltando",
    "audio", "compliance_marca", "imagem_negativa", "outro",
}

# Motivos que são "de efeito" (afetam o rótulo do efeito na avaliação)
MOTIVOS_EFEITO = {
    "efeito_fora_de_hora", "efeito_errado", "efeito_generico",
    "efeito_excesso", "efeito_faltando",
}


def _ts() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _historico_entrada(estado: str, motivos: list[str], nota: str, mp4_sha1: str) -> dict[str, Any]:
    return {
        "estado": estado,
        "em": _ts(),
        "mp4_sha1": mp4_sha1,
        "motivos": list(motivos),
        "nota": nota or "",
    }


def _parse_fx(valor: str) -> tuple[str, dict[str, str]]:
    """fxNN=aceito|rejeitado:motivo -> (fx, {rotulo, motivo?}) ou SystemExit."""
    m = re.fullmatch(r"(fx\d+)\=(aceito|rejeitado)(?:\:(.+))?", valor)
    if not m:
        raise SystemExit(f"--fx {valor!r} inválido: use fxNN=aceito ou fxNN=rejeitado:motivo")
    fx, rotulo, motivo = m.group(1), m.group(2), m.group(3)
    if rotulo == "rejeitado" and not motivo:
        raise SystemExit(f"--fx {valor!r}: rejeitado requer motivo (fxNN=rejeitado:motivo)")
    rot = {"rotulo": rotulo}
    if motivo:
        rot["motivo"] = motivo
    return fx, rot


def _parse_faltou(valor: str) -> dict[str, str]:
    """unit:palavra:familia -> dict ou SystemExit."""
    partes = valor.split(":")
    if len(partes) != 3 or not all(partes):
        raise SystemExit(f"--faltou {valor!r} inválido: use unit:palavra:familia")
    return {"unit": partes[0], "word": partes[1], "familia": partes[2]}


def _review_path(clip_folder: Path, version: str, saida: str) -> Path:
    """Caminho do review.json: novo=`_fontes/<v>/review.json`, legado=`_fontes/<rn>.review.json`."""
    from core.settings import load as settings
    metadados = settings().naming.clipes["metadados"]
    if layout_of(clip_folder) == "novo":
        return version_dir(clip_folder, version) / "review.json"
    return clip_folder / metadados / f"{saida}.review.json"


def _saida_mp4_path(clip_folder: Path, saida: str, version: str, layout: str) -> Path:
    """Caminho do MP4 de saída: promovido na raiz (<saida>.mp4) ou em _fontes/<v>/<saida>-<v>.mp4."""
    if layout == "novo":
        promovido = clip_folder / f"{saida}.mp4"
        if promovido.exists():
            return promovido
        return version_dir(clip_folder, version) / f"{saida}-{version}.mp4"
    return clip_folder / f"{saida}.mp4"


def _saida_clip_json_path(clip_folder: Path, version: str, saida: str, layout: str) -> Path:
    """Spec exato usado no render (congelado na versão): `clip.yaml` novo OU `clip.json` legado."""
    from core.cliplayout import spec_path as _sp
    if layout == "novo":
        return _sp(version_dir(clip_folder, version))
    from core.settings import load as settings
    metadados = settings().naming.clipes["metadados"]
    return _sp(clip_folder / metadados)


def _versao_saida(clip_folder: Path, saida: str, layout: str) -> str:
    """Infere a versão da saída: saida.json da versão mais recente, senão 'a'."""
    if layout == "novo":
        fontes_parent = clip_folder / "_fontes"
        if fontes_parent.exists():
            for v in sorted([d.name for d in fontes_parent.iterdir() if d.is_dir()], reverse=True):
                sj = version_dir(clip_folder, v) / "saida.json"
                if sj.exists():
                    try:
                        if read_json(sj).get("recipe") == saida:
                            return v
                    except Exception:
                        pass
        import re as _re
        for f in sorted(clip_folder.glob(f"{saida}-*.mp4")):
            m = _re.fullmatch(rf"{_re.escape(saida)}-([a-z0-9]+)\.mp4", f.name)
            if m:
                return m.group(1)
        return "a"
    # Legado: letra do <rn>-<v>.mp4, ou "a"
    import re as _re
    if (clip_folder / f"{saida}.mp4").exists():
        return "a"
    for f in clip_folder.glob(f"{saida}-*.mp4"):
        m = _re.fullmatch(rf"{_re.escape(saida)}-([a-z0-9]+)\.mp4", f.name)
        if m:
            return m.group(1)
    return "a"


def _ler_review(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return read_json(path)


def avaliar_estado(
    c: Campaign,
    ref: str,
    saida: str,
    estado: str,
    motivos: list[str],
    nota: str,
    efeitos: dict[str, dict[str, str]],
    faltou: list[dict[str, str]],
) -> dict[str, Any]:
    """Lê/cria o review.json da saída, anexa ao histórico, grava e devolve o review."""
    cr = parse_clip_ref(c.root, ref)
    clip_folder = cr.folder
    layout = cr.layout
    version = _versao_saida(clip_folder, saida, layout)

    mp4_path = _saida_mp4_path(clip_folder, saida, version, layout)
    if not mp4_path.exists():
        raise SystemExit(f"MP4 da saída não encontrado: {mp4_path} (rode `clippia render` primeiro)")
    mp4_sha1 = sha1_file(mp4_path)

    clip_json_path = _saida_clip_json_path(clip_folder, version, saida, layout)
    from core.cliplayout import spec_sha1 as _spec_sha1
    clip_json_sha1 = _spec_sha1(clip_json_path) if clip_json_path.exists() else ""

    review_path = _review_path(clip_folder, version, saida)
    existente = _ler_review(review_path)

    # Derivar estado: se mp4_sha1 mudou em relação ao gravado -> desatualizado (GR.1)
    estado_efetivo = estado
    if existente:
        gravado = existente.get("mp4_sha1")
        if gravado and gravado != mp4_sha1:
            if estado in ("aprovado", "rejeitado"):
                estado_efetivo = "desatualizado"

    historico = list(existente.get("historico", [])) if existente else []
    historico.append(_historico_entrada(estado_efetivo, motivos, nota, mp4_sha1))

    dados = {
        "schema": SCHEMA,
        "clip": f"C{cr.number:02d}",
        "saida": saida,
        "versao": version,
        "mp4_sha1": mp4_sha1,
        "clip_json_sha1": clip_json_sha1,
        "atual": {
            "estado": estado_efetivo,
            "em": _ts(),
            "motivos": list(motivos),
            "nota": nota or "",
        },
        "efeitos": efeitos if efeitos else (existente.get("efeitos", {}) if existente else {}),
        "faltou": faltou if faltou else (existente.get("faltou", []) if existente else []),
        "historico": historico,
        "origem": "clippia clip-review",
    }
    write_json(review_path, dados, indent=1)
    dados["_cr"] = cr
    dados["_layout"] = layout
    return dados


# ──────────────────────────────────────────────────────────────────────────────
# Índice derivado (.clippia/avaliacao/revisoes.jsonl)
# ──────────────────────────────────────────────────────────────────────────────

def _iter_reviews(c: Campaign):
    """Varre todos os review.json nos dois layouts."""
    for cr in scan_clips(c.root):
        layout = cr.layout
        if layout == "novo":
            fontes_parent = cr.folder / "_fontes"
            if not fontes_parent.exists():
                continue
            for vdir in sorted([d for d in fontes_parent.iterdir() if d.is_dir()]):
                rp = vdir / "review.json"
                if rp.exists():
                    yield cr, vdir.name, rp
        else:
            from core.settings import load as settings
            metadados = settings().naming.clipes["metadados"]
            meta_dir = cr.folder / metadados
            if not meta_dir.exists():
                continue
            for rp in sorted(meta_dir.glob("*.review.json")):
                yield cr, rp.stem[: -len(".review")], rp


def gerar_revisoes(c: Campaign) -> list[dict[str, Any]]:
    """Gera a lista de entradas do índice a partir de todos os review.json."""
    entradas: list[dict[str, Any]] = []
    for cr, version, rp in _iter_reviews(c):
        try:
            dados = read_json(rp)
        except Exception:
            continue
        atual = dados.get("atual", {})
        estado = atual.get("estado", "rascunho")
        postado = _saida_postada(c, cr.number, dados.get("saida", ""))
        if postado:
            estado = "postado"
        elif dados.get("mp4_sha1"):
            mp4_path = _saida_mp4_path(cr.folder, dados.get("saida", ""), version, cr.layout)
            if mp4_path.exists() and sha1_file(mp4_path) != dados.get("mp4_sha1"):
                estado = "desatualizado"
        entradas.append(
            {
                "clip": f"C{cr.number:02d}",
                "saida": dados.get("saida"),
                "versao": version,
                "estado": estado,
                "mp4_sha1": dados.get("mp4_sha1"),
                "clip_json_sha1": dados.get("clip_json_sha1"),
                "review": str(rp),
                "origem": dados.get("origem"),
            }
        )
    entradas.sort(key=lambda e: (e["clip"], e["saida"] or ""))
    return entradas


def _saida_postada(c: Campaign, clip_numero: int, saida: str) -> bool:
    """postado: derivado do tracking.md (status: posted para a saída do clipe)."""
    tp = c.tracking_path
    if not tp.exists():
        return False
    try:
        from factories.campaign.tracking import TrackingFile
    except Exception:
        return False
    tf = TrackingFile(c)
    try:
        data = tf.load()
    except Exception:
        return False
    clip_id = f"C{clip_numero:02d}"
    for clip in data.clips:
        if clip.clip_id != clip_id:
            continue
        for pub in clip.publicacoes:
            if pub.status == "posted":
                arq = clip.arquivos.get("MP4", "")
                if saida and saida in arq:
                    return True
                return True
    return False


def gravar_revisoes(c: Campaign) -> str:
    """Regenera `.clippia/avaliacao/revisoes.jsonl` a partir dos review.json."""
    entradas = gerar_revisoes(c)
    idx_path = c.avaliacao / "revisoes.jsonl"
    linhas = "\n".join(
        json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in entradas
    )
    if linhas:
        linhas += "\n"
    write_text(idx_path, linhas)
    return str(idx_path)


# ──────────────────────────────────────────────────────────────────────────────
# Promoção ao aprovar (GR.6)
# ──────────────────────────────────────────────────────────────────────────────

def _promover(c: Campaign, cr: Any, dados: dict[str, Any]) -> None:
    """Aprovar promove a versão para a raiz (GR.6): MP4 da versão -> <receita>.mp4.

    Promoção ÚNICA (mesmo caminho do render): a anterior rebaixada sai da raiz para o cache
    recuperável por sha1 (`.clippia/cache/mp4/<sha>.mp4`, sem TTL) e o .md volta para
    `_fontes/<v_ant>/` — com guarda anti-sobrescrita `.anterior`, NUNCA `replace` silencioso
    sobre arquivo existente. O registro (previous_version/sha/cache) vai no saida.json da promovente.
    """
    if cr.layout != "novo":
        return
    from core.cliplayout import move_mp4_to_cache
    clip_folder = cr.folder
    saida = dados["saida"]
    version = dados["versao"]
    vdir = version_dir(clip_folder, version)

    mp4_versao = vdir / f"{saida}-{version}.mp4"
    if not mp4_versao.exists():
        cand = clip_folder / f"{saida}-{version}.mp4"
        if cand.exists():
            mp4_versao = cand
    raiz_mp4 = clip_folder / f"{saida}.mp4"
    raiz_md = clip_folder / f"{saida}.md"

    # Dono atual da raiz: saida promovida da mesma receita OU saida cujo mp4 aponta para a raiz
    # (o render não marca `promovida`; considerar só a flag deixaria a anterior ser sobrescrita).
    prev_version, prev_sha1, prev_cache = "", "", ""
    if raiz_mp4.exists() and not (mp4_versao.exists() and mp4_versao.resolve() == raiz_mp4.resolve()):
        owner_sj: Path | None = None
        owner_sd: dict = {}
        fontes = clip_folder / "_fontes"
        if fontes.exists():
            for vd in sorted([d for d in fontes.iterdir() if d.is_dir()]):
                sj = vd / "saida.json"
                if not sj.exists():
                    continue
                try:
                    sd = read_json(sj)
                except Exception:
                    continue
                rec = str(sd.get("recipe") or "")
                if rec != saida and not rec.startswith(saida + "-"):
                    continue
                if sd.get("promovida") or Path(str(sd.get("mp4") or "")).resolve() == raiz_mp4.resolve():
                    owner_sj, owner_sd = sj, sd
                    prev_version = str(sd.get("version") or vd.name)
                    break
        # Rebaixa a anterior pelo caminho único de demote/cache (mesmo destino do render).
        prev_sha1, prev_rel = move_mp4_to_cache(raiz_mp4, c.root)
        prev_cache = prev_rel
        if owner_sj is not None:
            if not prev_version:
                prev_version = str(owner_sd.get("version") or "")
            cache_abs = c.root / prev_rel
            # .md da anterior volta para a sua pasta durável, com guarda .anterior (nunca sobrescreve)
            if prev_version and prev_version != version:
                vdir_ant = version_dir(clip_folder, prev_version)
                vdir_ant.mkdir(parents=True, exist_ok=True)
                md_ant = vdir_ant / f"{saida}-{prev_version}.md"
                if raiz_md.exists():
                    if md_ant.exists():
                        md_ant = vdir_ant / f"{saida}-{prev_version}.anterior.md"
                    raiz_md.replace(md_ant)
            owner_sd["promovida"] = False
            owner_sd["mp4"] = str(cache_abs)
            owner_sd["mp4_cache"] = prev_rel
            write_json(owner_sj, owner_sd, indent=1)

    # Promover nova versão para raiz (a anterior já saiu: replace aqui não apaga nada vivo)
    if mp4_versao.exists() and mp4_versao.resolve() != raiz_mp4.resolve():
        if raiz_mp4.exists():                      # defensivo: nunca sobrescrever em silêncio
            _s, _r = move_mp4_to_cache(raiz_mp4, c.root)
            prev_sha1, prev_cache = prev_sha1 or _s, prev_cache or _r
        mp4_versao.replace(raiz_mp4)
    # saida.json: marcar promovida + registro da anterior rebaixada
    sj = vdir / "saida.json"
    if sj.exists():
        sd = read_json(sj)
        sd["promovida"] = True
        sd["mp4"] = str(raiz_mp4)
        if prev_sha1 or prev_cache or prev_version:
            sd["previous_version"] = prev_version
            sd["previous_mp4_sha1"] = prev_sha1
            sd["previous_mp4_cache"] = prev_cache
        write_json(sj, sd, indent=1)


# ──────────────────────────────────────────────────────────────────────────────
# Erros: rejeição com motivo de efeito -> runs/erros.jsonl (errors/1) (GR.5)
# ──────────────────────────────────────────────────────────────────────────────

def _gravar_erro(c: Campaign, cr: Any, dados: dict[str, Any], motivos: list[str]) -> None:
    c.runs.mkdir(parents=True, exist_ok=True)
    erros_path = c.runs / "erros.jsonl"
    linha = {
        "schema": "errors/1",
        "codigo": "clip_review_rejeitado_efeito",
        "clip": dados["clip"],
        "saida": dados["saida"],
        "motivos": [m for m in motivos if m in MOTIVOS_EFEITO],
        "estado": dados["atual"]["estado"],
        "mp4_sha1": dados["mp4_sha1"],
        "clip_json_sha1": dados["clip_json_sha1"],
        "em": dados["atual"]["em"],
        "origem": "clippia clip-review",
    }
    append_jsonl(erros_path, linha)


# ──────────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────────

def cmd_clip_review(a) -> None:
    """Registra aprovação/rejeição de uma saída de clipe (somente usuário)."""
    c = Campaign.find(a.campaign)

    if getattr(a, "reindex", False):
        idx_path = gravar_revisoes(c)
        total = len(gerar_revisoes(c))
        print(f"reindex: {total} revisão(ões) em {idx_path}")
        return {"reindex": True, "total": total, "arquivo": idx_path}

    estado = getattr(a, "estado", None)
    if estado not in ("aprovado", "rejeitado"):
        raise SystemExit("--estado é obrigatório: aprovado | rejeitado")

    motivos: list[str] = list(getattr(a, "motivo", []) or [])
    if estado == "rejeitado" and not motivos:
        raise SystemExit("--estado rejeitado requer --motivo <motivo> (GR.2)")

    invalidos = [m for m in motivos if m not in MOTIVOS_FECHADOS]
    if invalidos:
        raise SystemExit(
            f"motivo(s) inválido(s): {', '.join(invalidos)}. Use: "
            + ", ".join(sorted(MOTIVOS_FECHADOS))
        )

    if "outro" in motivos and not getattr(a, "nota", ""):
        raise SystemExit("motivo 'outro' requer --nota")

    nota = getattr(a, "nota", "") or ""

    efeitos: dict[str, dict[str, str]] = {}
    for fx_val in list(getattr(a, "fx", []) or []):
        fx, rot = _parse_fx(fx_val)
        efeitos[fx] = rot

    faltou: list[dict[str, str]] = []
    for f_val in list(getattr(a, "faltou", []) or []):
        faltou.append(_parse_faltou(f_val))

    dados = avaliar_estado(
        c=c,
        ref=a.clip,
        saida=a.saida,
        estado=estado,
        motivos=motivos,
        nota=nota,
        efeitos=efeitos,
        faltou=faltou,
    )

    cr = dados["_cr"]
    layout = dados["_layout"]

    # Promoção ao aprovar (GR.6)
    if estado == "aprovado" and layout == "novo":
        _promover(c, cr, dados)

    # Rejeição com motivo de efeito -> runs/erros.jsonl (GR.5)
    if estado == "rejeitado" and any(m in MOTIVOS_EFEITO for m in motivos):
        _gravar_erro(c, cr, dados, motivos)

    print(
        f"clip-review: {dados['clip']} / {dados['saida']} = {dados['atual']['estado']} "
        f"(mp4_sha1={dados['mp4_sha1'][:8]} clip_json_sha1={dados['clip_json_sha1'][:8]})"
    )
    review_path = _review_path(cr.folder, dados["versao"], dados["saida"])
    print(f"  review.json: {review_path}")
    return {
        "clip": dados["clip"],
        "saida": dados["saida"],
        "estado": dados["atual"]["estado"],
        "versao": dados["versao"],
    }
