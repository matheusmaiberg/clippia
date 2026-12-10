"""Porta `post`: `_fontes/post.json` (`post/1`) e `post.md` legado."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from core.hashing import sha1_file
from core.paths import Campaign

from .base import Aviso, Leitura, aviso, falha, ler_json, ok

SCHEMAS = ("post/1",)


@dataclass(frozen=True)
class PostInfo:
    clip_numero: int
    pasta: Path
    versao: str
    tem_post_json: bool
    post_ok: bool
    post_md: bool
    clip_json_sha1: str
    caminho: Path | None


@dataclass(frozen=True)
class PostValor:
    posts: tuple[PostInfo, ...]


def _numero(pasta: Path) -> int:
    m = re.match(r"^(?:C|0*)?(\d+)", pasta.name)
    return int(m.group(1)) if m else 0


def _clipe(p: Path) -> Path:
    for pai in p.parents:
        if re.match(r"^\d{3} .+", pai.name) or re.match(r"^C\d+$", pai.name):
            return pai
    return p.parent


def _sha_clip_json(clip_pasta: Path, preferido: Path) -> str:
    candidato = preferido / "clip.json"
    if not candidato.is_file():
        achados = sorted(clip_pasta.rglob("clip.json"))
        if not achados:
            return ""
        candidato = max(achados, key=lambda x: x.stat().st_mtime)
    try:
        return sha1_file(candidato)
    except OSError:
        return ""


def ler(campanha: Campaign) -> Leitura[PostValor]:
    raiz = campanha.cortes
    if not raiz.exists():
        return ok(PostValor(()), ())
    posts: list[PostInfo] = []
    avisos: list[Aviso] = []
    schemas: list[str] = []
    vistos: set[Path] = set()

    for p in sorted(raiz.rglob("post.json")):
        leitura = ler_json(p, SCHEMAS)
        schemas.extend(leitura.schemas_vistos)
        clip_pasta = _clipe(p)
        vistos.add(clip_pasta)
        if leitura.ok:
            d = leitura.valor or {}
            base = d.get("base") if isinstance(d.get("base"), dict) else {}
            esperado = str(base.get("clip_json_sha1") or "")
            atual = _sha_clip_json(clip_pasta, p.parent)
            posts.append(
                PostInfo(
                    clip_numero=_numero(clip_pasta),
                    pasta=clip_pasta,
                    versao=p.parent.name,
                    tem_post_json=True,
                    post_ok=bool(esperado and atual and esperado == atual),
                    post_md=any(clip_pasta.glob("post.md")),
                    clip_json_sha1=esperado,
                    caminho=p,
                )
            )
        else:
            avisos.extend(leitura.avisos)

    # Clipes com só post.md (legado) e nenhum post.json
    for p in sorted(raiz.rglob("post.md")):
        clip_pasta = _clipe(p)
        if clip_pasta in vistos:
            continue
        vistos.add(clip_pasta)
        posts.append(
            PostInfo(
                clip_numero=_numero(clip_pasta),
                pasta=clip_pasta,
                versao="",
                tem_post_json=False,
                post_ok=False,
                post_md=True,
                clip_json_sha1="",
                caminho=None,
            )
        )

    posts.sort(key=lambda x: (x.clip_numero, str(x.caminho)))
    if vistos and not posts and schemas:
        return Leitura(False, None, tuple(sorted(set(schemas))), (aviso("formato_desconhecido", raiz, "post.json com schema desconhecido"),))
    return ok(PostValor(tuple(posts)), tuple(sorted(set(schemas))), tuple(avisos))
