"""Porta `assets`: manifesto do episódio (`episode-assets/1`), `*.meta.json` (`video-meta/1`)
e `usado_em` recalculado por `asset:[0-9a-f]{12}` nos `*clip*.json`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from core.paths import Campaign
from core.settings import load as _settings

from .base import Aviso, Leitura, aviso, falha, ler_json, ok

SCHEMAS = ("episode-assets/1", "video-meta/1")
_ASSET_RE = re.compile(r"asset:([0-9a-f]{12})")


@dataclass(frozen=True)
class AssetInfo:
    id: str
    sha1: str
    episode: str
    arquivo: str
    acao: str
    logos: tuple[str, ...]
    ia_gerado: bool
    tem_meta: bool
    usado_em_manifesto: tuple[str, ...]
    usado_em_clip: tuple[int, ...]


@dataclass(frozen=True)
class AssetsValor:
    assets: tuple[AssetInfo, ...]
    metas_orfaos: tuple[Path, ...]


def _num_clip(p: Path) -> int:
    for pai in [p.parent, *p.parents]:
        m = re.match(r"^(?:C|0*)?(\d+)", pai.name)
        if m:
            return int(m.group(1))
    return 0


def _uso_nos_clipes(campanha: Campaign) -> dict[str, set[int]]:
    uso: dict[str, set[int]] = {}
    raiz = campanha.cortes
    if not raiz.exists():
        return uso
    for p in sorted(raiz.rglob("*clip*.json")):
        try:
            texto = p.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for sha12 in _ASSET_RE.findall(texto):
            uso.setdefault(sha12, set()).add(_num_clip(p))
    return uso


def ler(campanha: Campaign) -> Leitura[AssetsValor]:
    pasta_assets = campanha.root / _settings().paths.pastas["assets"]
    if not pasta_assets.exists():
        return ok(AssetsValor((), ()), ())
    manifestos = sorted(pasta_assets.rglob("manifesto.json"))
    uso = _uso_nos_clipes(campanha)
    assets: list[AssetInfo] = []
    avisos: list[Aviso] = []
    schemas: list[str] = []
    referenciados: set[Path] = set()
    algum_aceito = False

    for mp in manifestos:
        leitura = ler_json(mp, ("episode-assets/1",))
        schemas.extend(leitura.schemas_vistos)
        if not leitura.ok:
            avisos.extend(leitura.avisos)
            continue
        algum_aceito = True
        d = leitura.valor or {}
        episode = str(d.get("episode") or mp.parent.parent.name)
        itens = d.get("itens") if isinstance(d.get("itens"), dict) else {}
        for sha1, item in sorted(itens.items()):
            if not isinstance(item, dict):
                continue
            sha1 = str(item.get("sha1") or sha1)
            sha12 = sha1[:12]
            arquivo = str(item.get("arquivo") or "")
            sidecar = item.get("sidecar") or f"{arquivo}.meta.json"
            meta_p = mp.parent / str(sidecar)
            meta = None
            if meta_p.is_file():
                m_leitura = ler_json(meta_p, ("video-meta/1",))
                schemas.extend(m_leitura.schemas_vistos)
                if m_leitura.ok:
                    meta = m_leitura.valor
                    referenciados.add(meta_p)
            visual = (meta or {}).get("visual") if isinstance((meta or {}).get("visual"), dict) else {}
            defaults = (meta or {}).get("defaults") if isinstance((meta or {}).get("defaults"), dict) else {}
            logos = visual.get("logos") if isinstance(visual.get("logos"), list) else []
            assets.append(
                AssetInfo(
                    id=f"asset:{sha12}",
                    sha1=sha1,
                    episode=episode,
                    arquivo=arquivo,
                    acao=str(visual.get("acao") or ""),
                    logos=tuple(str(x) for x in logos),
                    ia_gerado=bool(defaults.get("ia_gerado")),
                    tem_meta=meta is not None,
                    usado_em_manifesto=tuple(str(x) for x in item.get("usado_em") or ()),
                    usado_em_clip=tuple(sorted(uso.get(sha12, set()))),
                )
            )

    orfaos: list[Path] = []
    for mp in pasta_assets.rglob("*.meta.json"):
        if mp not in referenciados:
            orfaos.append(mp)
    for mc in campanha.cortes.rglob("*.meta.json") if campanha.cortes.exists() else ():
        orfaos.append(mc)
    orfaos = sorted(set(orfaos))

    assets.sort(key=lambda a: (a.episode, a.sha1))
    if manifestos and not algum_aceito and schemas:
        return Leitura(False, None, tuple(sorted(set(schemas))), (aviso("formato_desconhecido", pasta_assets, "manifesto com schema desconhecido"),))
    return ok(AssetsValor(tuple(assets), tuple(orfaos)), tuple(sorted(set(schemas))), tuple(avisos))
