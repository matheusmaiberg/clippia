"""Porta `tracking`: `documentos/tracking.md` (`tracking/1`) e `avaliacao/publicados.csv` legado."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from core.paths import Campaign

from .base import Aviso, Leitura, aviso, falha, ok

SCHEMAS = ("", "tracking/1")


@dataclass(frozen=True)
class PostPublicado:
    clip_id: str
    plataforma: str
    status: str
    url: str
    data: str
    seq: int


@dataclass(frozen=True)
class TrackingValor:
    posts: tuple[PostPublicado, ...]
    tem_tracking: bool
    tem_legado_csv: bool


def _frontmatter(texto: str) -> tuple[dict, str]:
    if not texto.startswith("---"):
        return {}, texto
    fim = texto.find("\n---", 3)
    if fim < 0:
        return {}, texto
    bloco = texto[3:fim].strip()
    try:
        dados = yaml.safe_load(bloco)
    except yaml.YAMLError:
        dados = {}
    return (dados if isinstance(dados, dict) else {}), texto[fim + 4 :]


def _secoes(corpo: str) -> list[PostPublicado]:
    posts: list[PostPublicado] = []
    clip_id = ""
    col_status = col_plat = None
    cabecalho = False
    for linha in corpo.splitlines():
        m = re.match(r"^##\s+(C\d+)\b", linha.strip())
        if m:
            clip_id = m.group(1)
            cabecalho = False
            col_status = col_plat = None
            continue
        if not clip_id:
            continue
        if linha.strip().startswith("|"):
            celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
            if not cabecalho:
                baixas = [c.lower() for c in celulas]
                if "status" in baixas and "plataforma" in baixas:
                    col_status = baixas.index("status")
                    col_plat = baixas.index("plataforma")
                    cabecalho = True
                continue
            if all(set(c) <= {"-", ":", " "} for c in celulas):
                continue
            if col_status is None or len(celulas) <= col_status:
                continue
            status = celulas[col_status].lower()
            plataforma = celulas[col_plat].lower() if col_plat is not None and len(celulas) > col_plat else ""
            url = celulas[2] if len(celulas) > 2 else ""
            data = celulas[3] if len(celulas) > 3 else ""
            posts.append(PostPublicado(clip_id, plataforma, status, url, data, 0))
    return posts


def _legado_csv(p: Path) -> tuple[PostPublicado, ...]:
    try:
        texto = p.read_text(encoding="utf-8-sig")
        leitor = csv.DictReader(io.StringIO(texto))
        saida: list[PostPublicado] = []
        for row in leitor:
            clip = str(row.get("clip_id") or "").strip()
            if not clip:
                continue
            saida.append(
                PostPublicado(
                    clip_id=clip,
                    plataforma=str(row.get("plataforma") or "").strip().lower(),
                    status="posted",
                    url="",
                    data=str(row.get("data_post") or "").strip(),
                    seq=0,
                )
            )
        return tuple(saida)
    except (OSError, UnicodeError, csv.Error):
        return ()


def ler(campanha: Campaign) -> Leitura[TrackingValor]:
    p = campanha.tracking_path
    csv_p = campanha.avaliacao / "publicados.csv"
    posts: list[PostPublicado] = []
    avisos: list[Aviso] = []
    schemas: tuple[str, ...] = ()
    tem = p.is_file()

    if tem:
        try:
            texto = p.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as e:
            return falha("json_ilegivel", p, str(e))
        dados, corpo = _frontmatter(texto)
        schema = str(dados.get("schema") or "")
        schemas = (schema,) if schema else ()
        if schema and schema not in SCHEMAS:
            return Leitura(False, None, schemas, (aviso("formato_desconhecido", p, f"schema {schema!r} não aceito"),))
        posts = _secoes(corpo)

    legado = _legado_csv(csv_p) if csv_p.is_file() else ()
    if legado:
        posts.extend(legado)

    # tracking.md e publicados.csv podem descrever o mesmo post: mantém um só.
    unicos: dict[tuple[str, str, str, str, str], PostPublicado] = {}
    for post in posts:
        unicos.setdefault((post.clip_id, post.plataforma, post.status, post.url, post.data), post)
    posts = list(unicos.values())

    posts.sort(key=lambda x: (x.clip_id, x.plataforma, x.status))
    return ok(TrackingValor(tuple(posts), tem, csv_p.is_file()), schemas, tuple(avisos))
