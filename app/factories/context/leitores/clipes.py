"""Porta `clipes`: pastas de clipe via `core.cliplayout` (novo e legado), `saida/1`, pré-voo e segmentos."""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from pathlib import Path

from core.cliplayout import scan_clips
from core.hashing import sha1_file
from core.paths import Campaign

from .base import Aviso, Leitura, aviso, falha, ler_json, ok

SCHEMAS = ("clip/1", "saida/1", "clip-ai-draft/1")
_ERRO_RE = re.compile(r"^- \*\*(ERRO|AVISO)\*\* `(\w+)`", re.MULTILINE)


@dataclass(frozen=True)
class SaidaInfo:
    version: str
    recipe: str
    mp4_sha1: str
    clip_json_sha1: str
    promoted_at: str
    promovida: bool
    caminho: Path
    mp4: Path | None


@dataclass(frozen=True)
class PreflightInfo:
    caminho: Path
    erros: tuple[str, ...]
    avisos: tuple[str, ...]
    ilegivel: bool


@dataclass(frozen=True)
class ClipeInfo:
    numero: int
    titulo: str
    layout: str
    pasta: Path
    mp4s: tuple[Path, ...]
    saidas: tuple[SaidaInfo, ...]
    final: SaidaInfo | None
    final_por_mtime: bool
    preflight: PreflightInfo | None
    tem_score: bool
    tem_review: bool
    estado: str
    segments: tuple[tuple[float, float], ...]
    clip_json: Path | None


@dataclass(frozen=True)
class ClipesValor:
    clipes: tuple[ClipeInfo, ...]
    avisos: tuple[Aviso, ...]


def _mp4_do_saida(d: dict, pasta: Path, mp4s: tuple[Path, ...]) -> Path | None:
    """MP4 da saída: casa pelo sha1 gravado; senão pelo nome (`<recipe>*.mp4`)."""
    alvo = str(d.get("mp4_sha1") or "")
    if alvo:
        for p in mp4s:
            try:
                if sha1_file(p) == alvo:
                    return p
            except OSError:
                continue
    recipe = str(d.get("recipe") or "")
    if recipe:
        for base in (pasta / f"{recipe}.mp4", pasta):
            if base.is_file():
                return base
        achados = sorted(pasta.glob(f"{recipe}*.mp4"))
        if achados:
            return achados[0]
    return None


def _saida(p: Path, pasta: Path, mp4s: tuple[Path, ...]) -> SaidaInfo | None:
    leitura = ler_json(p, ("saida/1",))
    if not leitura.ok:
        return None
    d = leitura.valor or {}
    return SaidaInfo(
        version=str(d.get("version") or d.get("versao") or p.parent.name),
        recipe=str(d.get("recipe") or ""),
        mp4_sha1=str(d.get("mp4_sha1") or ""),
        clip_json_sha1=str(d.get("clip_json_sha1") or ""),
        promoted_at=str(d.get("promoted_at") or ""),
        promovida=bool(d.get("promovida")),
        caminho=p,
        mp4=_mp4_do_saida(d, pasta, mp4s),
    )


def _preflight(p: Path) -> PreflightInfo:
    try:
        texto = p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return PreflightInfo(p, (), (), True)
    inicio = texto.find("Achados determin")
    if inicio < 0:
        return PreflightInfo(p, (), (), True)
    secao = texto[inicio:]
    erros = tuple(codigo for nivel, codigo in _ERRO_RE.findall(secao) if nivel == "ERRO")
    avisos = tuple(codigo for nivel, codigo in _ERRO_RE.findall(secao) if nivel == "AVISO")
    return PreflightInfo(p, erros, avisos, False)


def _reviews_por_versao(pasta: Path, mp4s: tuple[Path, ...]) -> dict[str, tuple[str, str, str]]:
    """versão -> (estado, em, clip_json_sha1) do review mais recente daquela versão."""
    saida: dict[str, tuple[str, str, str]] = {}
    for p in sorted(set(pasta.rglob("review.json")) | set(pasta.rglob("*.review.json"))):
        leitura = ler_json(p, ("clip-review/1",))
        if not leitura.ok:
            continue
        d = leitura.valor or {}
        atual = d.get("atual") if isinstance(d.get("atual"), dict) else {}
        versao = str(d.get("versao") or d.get("version") or (p.parent.name if p.parent.name != "_fontes" else ""))
        em = str(atual.get("em") or "")
        estado = str(atual.get("estado") or "")
        mp4_sha1 = str(d.get("mp4_sha1") or "")
        if mp4_sha1:
            mp4 = _mp4_do_saida({"mp4_sha1": mp4_sha1, "recipe": str(d.get("saida") or "")}, pasta, mp4s)
            if mp4 is not None:
                try:
                    if sha1_file(mp4) != mp4_sha1:
                        estado = "desatualizado"
                except OSError:
                    pass
        atual_chave = saida.get(versao)
        if atual_chave is None or em >= atual_chave[1]:
            saida[versao] = (estado, em, str(d.get("clip_json_sha1") or ""))
    return saida


def _final(
    saidas: tuple[SaidaInfo, ...],
    mp4s: tuple[Path, ...],
    reviews: dict[str, tuple[str, str, str]],
) -> tuple[SaidaInfo | None, bool]:
    """Versão final (§7.5): promovida -> review aprovado mais recente -> promoted_at -> MP4 mais novo."""
    if saidas:
        promovidas = [s for s in saidas if s.promovida]
        if promovidas:
            return max(promovidas, key=lambda s: (s.promoted_at, s.version)), False
        aprovadas = [s for s in saidas if (reviews.get(s.version) or ("", "", ""))[0] == "aprovado"]
        if aprovadas:
            return max(aprovadas, key=lambda s: ((reviews.get(s.version) or ("",))[1], s.promoted_at, s.version)), False
        return max(saidas, key=lambda s: (s.promoted_at, s.version)), False
    if mp4s:
        return None, True
    return None, False


def _segmentos(clip_json: Path | None) -> tuple[tuple[float, float], ...]:
    if clip_json is None:
        return ()
    leitura = ler_json(clip_json)
    if not leitura.ok:
        return ()
    saida: list[tuple[float, float]] = []
    for seg in (leitura.valor or {}).get("segments") or ():
        if isinstance(seg, (list, tuple)) and len(seg) >= 2:
            try:
                saida.append((float(seg[0]), float(seg[1])))
            except (TypeError, ValueError):
                continue
        elif isinstance(seg, dict):
            try:
                saida.append((float(seg["start"]), float(seg["end"])))
            except (KeyError, TypeError, ValueError):
                continue
    return tuple(saida)


def _estado(
    tem_review: bool,
    estado_review: str,
    tem_score: bool,
    mp4s: tuple[Path, ...],
    preflight: PreflightInfo | None,
    clip_json: Path | None,
    tem_draft: bool,
) -> str:
    if tem_review and estado_review:
        return estado_review
    if tem_score:
        return "medido"
    if mp4s:
        return "renderizado"
    if preflight is not None:
        return "preflight_erro" if preflight.erros else "preflight_ok"
    if clip_json is not None:
        return "spec"
    if tem_draft:
        return "rascunho_ia"
    return "vazio"


def ler(campanha: Campaign) -> Leitura[ClipesValor]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            refs = scan_clips(campanha.root)
    except SystemExit as e:
        return falha("leitor_falhou", campanha.root, str(e))

    clipes: list[ClipeInfo] = []
    avisos: list[Aviso] = []
    schemas_vistos: list[str] = []
    algum_aceito = False
    houve_json = False

    for cr in refs:
        folder = cr.folder
        mp4s = tuple(sorted(p for p in folder.rglob("*.mp4") if p.is_file()))
        saidas: list[SaidaInfo] = []
        for p in sorted(folder.rglob("saida.json")):
            leitura = ler_json(p, ("saida/1",))
            schemas_vistos.extend(leitura.schemas_vistos)
            houve_json = True
            if leitura.ok:
                algum_aceito = True
                s = _saida(p, folder, mp4s)
                if s:
                    saidas.append(s)

        reviews = _reviews_por_versao(folder, mp4s)
        review_estado = ""
        if reviews:
            # estado da versão final provisória (maior `em`)
            review_estado = max(reviews.values(), key=lambda r: r[1])[0]

        scores = sorted(folder.rglob("score.json")) + sorted(folder.rglob("*.score.json"))

        preflights = sorted(folder.rglob("preflight.md"), key=lambda p: p.stat().st_mtime if p.exists() else 0.0)
        preflight = _preflight(preflights[-1]) if preflights else None
        if preflight is not None and preflight.ilegivel:
            avisos.append(aviso("preflight_ilegivel", preflight.caminho, "preflight.md sem a seção de achados"))

        # spec vigente: o `clip.json` que casa com o `clip_json_sha1` da saída final; senão o mais novo.
        specs = sorted(folder.rglob("clip.json"))
        drafts = sorted(folder.rglob("clip-ai-draft.json"))
        for p in specs + drafts:
            leitura = ler_json(p)
            schemas_vistos.extend(leitura.schemas_vistos)
            houve_json = True
            if leitura.ok and str((leitura.valor or {}).get("schema") or "") in SCHEMAS:
                algum_aceito = True

        saidas_t = tuple(saidas)
        final, por_mtime = _final(saidas_t, mp4s, reviews)
        clip_json: Path | None = None
        if final and final.clip_json_sha1:
            for p in specs + drafts:
                try:
                    if sha1_file(p) == final.clip_json_sha1:
                        clip_json = p
                        break
                except OSError:
                    continue
        if clip_json is None and specs:
            clip_json = max(specs, key=lambda p: p.stat().st_mtime)
        if por_mtime:
            avisos.append(aviso("final_por_mtime", folder, "sem saida.json: versão final escolhida pelo MP4 mais novo"))
        if final and (reviews.get(final.version) or ("", "", ""))[0] == "desatualizado":
            review_estado = "desatualizado"

        # §7.5: `rascunho_ia` é o estado de quem só tem `clip-ai-draft.json` (sem `clip.json`).
        tem_draft = not clip_json and bool(drafts)
        segments = _segmentos(clip_json or (drafts[-1] if drafts else None))
        estado = _estado(bool(reviews), review_estado, bool(scores), mp4s, preflight, clip_json, tem_draft)
        clipes.append(
            ClipeInfo(
                numero=cr.number,
                titulo=cr.title,
                layout=cr.layout,
                pasta=folder,
                mp4s=mp4s,
                saidas=saidas_t,
                final=final,
                final_por_mtime=por_mtime,
                preflight=preflight,
                tem_score=bool(scores),
                tem_review=bool(reviews),
                estado=estado,
                segments=segments,
                clip_json=clip_json,
            )
        )

    if houve_json and not algum_aceito:
        return Leitura(
            False,
            None,
            tuple(sorted(set(schemas_vistos))),
            (aviso("formato_desconhecido", campanha.cortes, "nenhum clip.json/saida.json com schema conhecido"),),
        )
    return ok(ClipesValor(tuple(clipes), tuple(avisos)), tuple(sorted(set(schemas_vistos))), tuple(avisos))
