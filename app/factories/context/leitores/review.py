"""Porta `review`: `review.json` (`clip-review/1`) dos clipes, com estado e `desatualizado`."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from core.hashing import sha1_file
from core.paths import Campaign

from .base import Aviso, Leitura, aviso, ler_json, ok
from . import tracking as _tracking

SCHEMAS = ("clip-review/1",)


@dataclass(frozen=True)
class ReviewInfo:
    clip_numero: int
    pasta: Path
    versao: str
    saida: str
    estado: str
    mp4_sha1: str
    clip_json_sha1: str
    em: str
    desatualizado: bool
    caminho: Path


@dataclass(frozen=True)
class ReviewValor:
    reviews: tuple[ReviewInfo, ...]


def _numero(pasta: Path) -> int:
    m = re.match(r"^(?:C|0*)?(\d+)", pasta.name)
    return int(m.group(1)) if m else 0


def _pasta_do_clipe(p: Path) -> Path:
    """Sobe até a pasta do clipe: a que tem nome de layout (`NNN ...` ou `C##`)."""
    for pai in p.parents:
        if re.match(r"^\d{3} .+", pai.name) or re.match(r"^C\d+$", pai.name):
            return pai
    return p.parent


def _mp4_da_review(pasta_clipe: Path, saida: str, versao: str) -> Path | None:
    """MP4 da versão: raiz promovida, `_fontes/<v>/<saida>-<v>.mp4` ou qualquer `<saida>*.mp4`."""
    if saida:
        for cand in (pasta_clipe / f"{saida}.mp4", pasta_clipe / "_fontes" / versao / f"{saida}-{versao}.mp4"):
            if cand.is_file():
                return cand
        diretos = sorted(pasta_clipe.glob(f"{saida}*.mp4"))
        if diretos:
            return diretos[0]
        achados = sorted(pasta_clipe.rglob(f"{saida}*.mp4"))
        if achados:
            return achados[0]
    return None


def ler(campanha: Campaign) -> Leitura[ReviewValor]:
    raiz = campanha.cortes
    if not raiz.exists():
        return ok(ReviewValor(()), ())
    arquivos = sorted(set(raiz.rglob("review.json")) | set(raiz.rglob("*.review.json")))
    postados: set[str] = set()
    leitura_tracking = _tracking.ler(campanha)
    if leitura_tracking.ok and leitura_tracking.valor is not None:
        postados = {p.clip_id for p in leitura_tracking.valor.posts if p.status == "posted"}
    reviews: list[ReviewInfo] = []
    avisos: list[Aviso] = []
    schemas: list[str] = []
    for p in arquivos:
        leitura = ler_json(p, SCHEMAS)
        schemas.extend(leitura.schemas_vistos)
        if not leitura.ok:
            avisos.extend(leitura.avisos)
            continue
        d = leitura.valor or {}
        atual = d.get("atual") if isinstance(d.get("atual"), dict) else {}
        estado = str(atual.get("estado") or d.get("estado") or "")
        mp4_sha1 = str(d.get("mp4_sha1") or "")
        versao = str(d.get("versao") or d.get("version") or (p.parent.name if p.parent.name != "_fontes" else ""))
        pasta = _pasta_do_clipe(p)
        clip_id = f"C{_numero(pasta):02d}"
        desatualizado = False
        if clip_id in postados:
            # dono (`edit.review.gerar_revisoes`): postado tem precedência sobre desatualizado
            estado = "postado"
        elif mp4_sha1:
            mp4 = _mp4_da_review(pasta, str(d.get("saida") or ""), versao)
            if mp4 is not None:
                try:
                    desatualizado = sha1_file(mp4) != mp4_sha1
                except OSError:
                    desatualizado = False
                if desatualizado:
                    estado = "desatualizado"
        reviews.append(
            ReviewInfo(
                clip_numero=_numero(pasta),
                pasta=pasta,
                versao=versao,
                saida=str(d.get("saida") or ""),
                estado=estado,
                mp4_sha1=mp4_sha1,
                clip_json_sha1=str(d.get("clip_json_sha1") or ""),
                em=str(atual.get("em") or ""),
                desatualizado=desatualizado,
                caminho=p,
            )
        )
    if arquivos and not reviews and schemas:
        return Leitura(False, None, tuple(sorted(set(schemas))), (aviso("formato_desconhecido", raiz, "nenhum review.json com schema conhecido"),))
    reviews.sort(key=lambda r: (r.clip_numero, r.versao, str(r.caminho)))
    return ok(ReviewValor(tuple(reviews)), tuple(sorted(set(schemas))), tuple(avisos))
