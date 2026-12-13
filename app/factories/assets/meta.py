"""Manifesto visual de cada imagem: `<arquivo>.meta.json` ao lado do arquivo (fica junto dele no futuro S3).

O schema é `image-meta/2` em inglês (ver `schema.py`): bloco `visual` com `description`, `how_to_use`, `do_not_use`,
`pairs_with`, `hook_lines`, `objects`, `tags` (a transcrição é em inglês: knockout, victory, portrait, belts...),
`scene` (ring|studio|portrait|backstage|training|social), `framing` (close-up|half-body|full-body|group),
`people` (nomes) + `people_count`, `focus` {x,y} (centro do assunto, 0..1, usado no recorte 'cover' do split),
`text_in_image`, `energy` (high|medium|low), `tone`, `color` (color|bw), `sensitive` (nota de risco), `read_by`,
`domains` (subset do enum `schema.DOMAINS`; fora do enum é descartado na normalização) e `not_for` (lista livre
de domínios onde o asset não deve ser sugerido, default []). `domains` NÃO está em REQUIRED: sidecars antigos
sem o campo continuam válidos (o assets-catalog check sinaliza os pendentes).
É preenchido DEPOIS de ler a imagem; uma vez por imagem, a seleção futura não precisa olhar o arquivo.
Arquivos v1 (chaves em português) ainda são lidos — `schema.normalize_image_meta` converte na carga.

`find` ranqueia por palavras-chave de forma determinística (sem LLM) e só devolve imagens liberadas pelo manifesto geral.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any

from core.atomicio import read_json, write_json
from . import schema as S

REQUIRED = ("description", "tags", "scene", "framing", "focus", "energy", "tone", "color", "sensitive", "read_by")
SCENES = ("ring", "studio", "portrait", "backstage", "training", "social")


def sidecar(img: Path) -> Path:
    return Path(str(img) + ".meta.json")


def load(img: Path) -> dict | None:
    """Sidecar normalizado para image-meta/2 (v1 é convertido aqui)."""
    s = sidecar(img)
    raw = read_json(s) if s.exists() else None
    return S.normalize_image_meta(raw) if raw else None


def save(img: Path, meta: dict) -> None:
    write_json(sidecar(img), S.normalize_image_meta(meta), indent=1)


def normalize_visual(v: dict[str, Any]) -> dict:
    return S.normalize_visual(v)


def validate_visual(v: dict[str, Any]) -> list[str]:
    v = S.normalize_visual(v)
    errs = [f"campo ausente: {k}" for k in REQUIRED if not v.get(k) and v.get(k) != ""]
    if errs:
        return errs
    if v["scene"] not in SCENES:
        errs.append(f"scene inválido: {v['scene']}")
    if not v["tags"]:
        errs.append("tags deve ser lista não vazia")
    if not (0 <= v["focus"]["x"] <= 1 and 0 <= v["focus"]["y"] <= 1):
        errs.append("focus x,y fora de 0..1")
    ruins = [d for d in v["domains"] if d not in S.DOMAINS]
    if ruins:
        errs.append(f"domains fora do enum: {ruins}")
    if not all(isinstance(x, str) for x in v["not_for"]):
        errs.append("not_for deve ser lista de strings")
    return errs


def terms(q: str) -> list[str]:
    return [t for t in re.split(r"[\s,]+", q.lower()) if t]


def _norm(txt: Any) -> str:
    s = unicodedata.normalize("NFKD", str(txt or "").lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _join(v: Any) -> str:
    """String, lista ou qualquer outra coisa -> texto normalizado (número vira vazio)."""
    if isinstance(v, str):
        return _norm(v)
    if isinstance(v, (list, tuple)):
        return " ".join(_norm(x) for x in v if isinstance(x, str))
    return ""


def score(meta: dict, query: list[str]) -> float:
    """Ranking determinístico, campos em inglês (a transcrição é em inglês).

    Peso: tag exata 4; prefixo de tag (>= 4 chars) 2; pairs_with/objects/people 3;
    how_to_use 2,5; description/scene/framing/color/tone 1,5.
    """
    v = S.normalize_visual((meta or {}).get("visual"))
    tags = {_norm(t) for t in v["tags"]}
    strong = " ".join([_join(v.get("pairs_with")), _join(v.get("objects")), _join(v.get("people"))])
    how = _join(v.get("how_to_use"))
    text = " ".join([_join(v.get("description")), _join(v.get("scene")), _join(v.get("framing")),
                     _join(v.get("color")), _join(v.get("tone"))])
    s = 0.0
    for t in query:
        t = _norm(t)
        if not t:
            continue
        if t in tags:
            s += 4.0
        elif len(t) >= 4 and any(tag.startswith(t) for tag in tags):
            s += 2.0
        if t in strong:
            s += 3.0
        if t in how:
            s += 2.5
        if t in text:
            s += 1.5
    return s


def find(root: Path, itens: dict[str, dict], query: list[str], folder: str = "", exclude: set[str] | None = None,
         allow_blocked: bool = False, allow_sensitive: bool = False, limit: int = 10,
         domain: str = "", index: dict | None = None) -> list[tuple[float, str, dict]]:
    """-> [(score, caminho_relativo, meta)] das imagens com visual preenchido e liberadas, melhores primeiro.

    Modo índice (F3 do PRD asset-library-catalog): com `index` (catalog-index/1) dado — ou
    `catalog.load_index()` válido quando `root` é a biblioteca global — o bloco `visual` de cada item vem
    do índice (chave sha1), sem abrir sidecar; item fora do índice cai no sidecar. Sem índice válido, modo
    antigo (sidecar em tudo), mesmo resultado. `domain`: filtro de domínio (''/'general' = sem filtro, Q5)."""
    from . import catalog
    from .manifest import usable
    if index is None and Path(root) == Path(catalog.ASSETS_ROOT):
        index = catalog.load_index()          # só quando root é a biblioteca global do índice
    idx_items = catalog.itens_biblioteca(index) if index is not None else {}
    out = []
    for sha, it in itens.items():
        rel = it.get("path") or ""
        if not rel or S.type_of(it) != "image" or (folder and not rel.startswith(folder.rstrip("/") + "/")) or rel in (exclude or set()):
            continue
        if "/recortes/" in rel:
            continue
        if not allow_blocked and usable(it):
            continue
        rec = idx_items.get(str(sha)) if idx_items else None
        meta = {"visual": rec.get("visual") or {}} if rec is not None else load(root / rel)
        if not meta or not meta.get("visual"):
            continue
        alvo = rec if rec is not None else {**it, "visual": meta.get("visual") or {}}
        if domain and not S.domain_ok(alvo, domain):
            continue
        if meta["visual"].get("sensitive") and not allow_sensitive:
            continue                                   # risco de imagem negativa/relação pessoal: só com pedido explícito
        out.append((score(meta, query), rel, meta))
    out.sort(key=lambda x: (-x[0], x[1]))
    return out[:limit]


def pending(root: Path, itens: dict[str, dict], index: dict | None = None) -> list[str]:
    """Imagens sem manifesto visual (ou com ele inválido). Com `index` (catalog-index/1) válido, usa o
    `visual` embutido no item do índice (0 aberturas de sidecar); senão, lê o sidecar como antes."""
    if index is not None:
        out = []
        for it in itens.values():
            rel = it.get("path") or ""
            if not rel or S.type_of(it) != "image" or it.get("missing") or "/recortes/" in rel:
                continue
            v = it.get("visual")
            if not v or validate_visual(v):
                out.append(rel)
        return sorted(out)
    out = []
    for it in itens.values():
        if S.type_of(it) != "image" or it.get("missing") or "/recortes/" in it["path"]:
            continue
        m = load(root / it["path"])
        if not m or not m.get("visual") or validate_visual(m["visual"]):
            out.append(it["path"])
    return sorted(out)
