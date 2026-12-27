"""English schema (v2) for the asset library, plus a reader that still understands the Portuguese v1 files.

Não existe sidecar `.meta.json`: os metadados moram no manifesto.

Imagem (bloco `visual` dentro do item do manifesto `assets/2`):
  source   {site, page, title, license, author, description, date}
  file     {width, height, aspect}
  defaults {license, ai_generated}
  visual   {description, how_to_use, do_not_use, pairs_with, hook_lines, objects, tags, scene, framing,
            people [names], people_count, focus {x, y}, text_in_image, energy, tone, color, sensitive, read_by,
            domains [valores de DOMAINS], not_for [str livre], windows [{start_s, end_s, description}]}

Vídeo/B-roll (blocos dentro do item do manifesto de episódio `episode-assets/2`):
  source {site, page, title, channel, upload_date, downloaded_at}
  clip {requested {start_s, dur_s}, actual {duration_s}}
  technical {duration_s, width, height, sha1}
  defaults {license, ai_generated}, credit, visual (mesmo bloco acima)

Manifesto da biblioteca — `manifesto.json` (`assets/2`): {schema, updated, items{sha1: item}}
  item {id, type, path, name, ext, bytes, mtime_ns, s3_key, tags, license, ai_generated, source, notes,
        added, missing, duration_s, width, height, visual, domains, not_for}
  type  image | sfx | music | gif        license  own | free | licensed | campaign | unknown | third-party

Manifesto do episódio — `assets/<ep>/_manifest/manifesto.json` (`episode-assets/2`): {schema, episode, items{sha1: item}}
   item {file, sha1, duration_s, width, height, frames, used_in, downloaded_at, note, url, video_id, title,
         source, clip, technical, defaults, credit, visual}

 Catálogo — `_catalogo/<sha1[:2]>/<sha1>.json` (`asset/1`, formato NOVO: só chaves em inglês, sem aliases v1):
   {schema, id, type, path, name, ext, bytes, s3_key, license, ai_generated, source, notes, added, missing,
    duration_s, width, height, tags, domains, not_for, used_in[], sidecar?, visual?}
   `visual` só existe em imagens (bloco image-meta/2 completo); sons/músicas carregam `domains`/`not_for` no nível do item.

 Índice do catálogo — `_catalogo/index.json` (`catalog-index/1`, gerado por build, nunca editado à mão):
   {schema, updated, items{sha1: {type, path, license, ai_generated, tags, domains, not_for, missing, ...}}}

`normalize_*` never raises and is idempotent: v1 (Portuguese keys) and v2 both come out as v2. Writers always emit v2.
`normalize_asset`/`normalize_catalog_index` are new formats: English keys only, no v1 aliases.
Mora no core (e não em factories/) para o core normalizar manifestos sem importar factories.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

IMAGE_META = "image-meta/2"
VIDEO_META = "video-meta/2"
ASSETS = "assets/2"
EPISODE_ASSETS = "episode-assets/2"
SCHEMA_ASSET = "asset/1"
SCHEMA_CATALOG_INDEX = "catalog-index/1"

# Domínios de uso do asset (Q2 do PRD asset-library-catalog: `finance` separado de `business`).
# Fora do enum é descartado na normalização (só valores do enum entram em `domains`).
DOMAINS = ["combat-sports", "sports", "business", "finance", "gaming", "entertainment", "music", "general"]

LICENSE = {
    "propria": "own", "própria": "own", "own": "own",
    "livre": "free", "free": "free",
    "licenciada": "licensed", "licensed": "licensed",
    "campanha": "campaign", "campaign": "campaign",
    "desconhecida": "unknown", "unknown": "unknown",
    "terceiros": "third-party", "third-party": "third-party",
}
TYPE = {
    "imagens": "image", "image": "image", "images": "image",
    "sons": "sfx", "sfx": "sfx", "sound": "sfx", "sounds": "sfx",
    "musicas": "music", "músicas": "music", "music": "music",
    "gifs": "gif", "gif": "gif",
}
SCENE = {"ringue": "ring", "ring": "ring", "estudio": "studio", "studio": "studio", "retrato": "portrait",
         "portrait": "portrait", "bastidor": "backstage", "backstage": "backstage", "treino": "training",
         "training": "training", "social": "social"}
FRAMING = {"rosto": "close-up", "close-up": "close-up", "meio-corpo": "half-body", "half-body": "half-body",
           "corpo-inteiro": "full-body", "full-body": "full-body", "grupo": "group", "group": "group"}
ENERGY = {"alta": "high", "high": "high", "media": "medium", "média": "medium", "medium": "medium",
          "baixa": "low", "low": "low"}
COLOR = {"colorida": "color", "color": "color", "p&b": "bw", "preto-e-branco": "bw", "pb": "bw", "bw": "bw"}

# v1 (Portuguese) -> v2 (English) key names
_IMAGE_TOP = {"fonte": "source", "arquivo": "file"}
_SOURCE = {"pagina": "page", "titulo": "title", "licenca": "license", "autor": "author",
           "descricao_fonte": "description", "data": "date"}
_FILE = {"largura": "width", "altura": "height", "aspecto": "aspect"}
_ITEM = {"tipo": "type", "licenca": "license", "ia_gerado": "ai_generated", "fonte": "source", "notas": "notes",
         "adicionado": "added", "ausente": "missing", "nome": "name", "duracao_s": "duration_s",
         "largura": "width", "altura": "height"}
_VISUAL = {"acao": "description", "descricao": "description", "como_usar": "how_to_use", "nao_usar": "do_not_use",
           "combina_com": "pairs_with", "frases_gancho": "hook_lines", "objetos": "objects",
           "cena": "scene", "enquadramento": "framing", "pessoas": "people", "foco": "focus",
           "textos": "text_in_image", "energia": "energy", "tom": "tone", "cor": "color",
           "sensivel": "sensitive", "lido_por": "read_by"}
_VIDEO_TOP = {"fonte": "source", "trecho": "clip", "tecnico": "technical", "credito": "credit"}
_VIDEO_SOURCE = {"pagina": "page", "titulo": "title", "canal": "channel", "data_upload": "upload_date",
                 "baixado_em": "downloaded_at"}
_CLIP = {"pedido": "requested"}
_TECHNICAL = {"dur_s": "duration_s", "w": "width", "h": "height"}
_EPISODE_ITEM = {"arquivo": "file", "dur_s": "duration_s", "w": "width", "h": "height",
                 "baixado_em": "downloaded_at", "usado_em": "used_in"}


def _pick(d: dict, *names: str, default: Any = None) -> Any:
    for n in names:
        if n in d:
            return d[n]
    return default


def _enum(value: Any, table: dict[str, str]) -> Any:
    if not isinstance(value, str):
        return value
    return table.get(value.strip().lower(), value)


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, (list, tuple)):
        return [x for x in value if isinstance(x, str) and x]
    return []


def _domains(value: Any) -> list[str]:
    """Lista de domínios: só valores do enum DOMAINS entram (case/espaços normalizados, sem duplicar);
    qualquer outro valor é descartado (decisão F0: manter só o enum, ignorar o resto)."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    out: list[str] = []
    for x in value:
        if isinstance(x, str):
            d = x.strip().lower()
            if d in DOMAINS and d not in out:
                out.append(d)
    return out


def _number(value: Any, default: float = 0.5) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


_READ_BY_RE = re.compile(r"^(\S(?:.*\S)?) (\d{4}-\d{2}-\d{2})$")


def read_by_valido(value: Any) -> bool:
    """`read_by` forjável não conta como revisado: formato exigido é `"<modelo> YYYY-MM-DD"`
    com data REAL (regex + `date.fromisoformat`). Texto livre ("clippia",
    "sean-omalley campanha", "modelo 2026-13-40") é inválido. O par modelo+data já
    gravado pelos fluxos legítimos (`describe_image`: f"{model} {today}") passa."""
    m = _READ_BY_RE.match(str(value or "").strip())
    if not m:
        return False
    try:
        date.fromisoformat(m.group(2))
    except ValueError:
        return False
    return bool(m.group(1).strip())


def _windows(value: Any, duration_s: Any = None) -> list[dict]:
    """`visual.windows` (janelas temporais do vídeo): normaliza sem levantar — descarta
    entrada inválida (não-dict, sem description, end<=start, start<0 ou fora da duração
    quando conhecida), ordena por (start_s, end_s) e não duplica triplas idênticas.
    Aditivo: item antigo sem `windows` normaliza para []."""
    try:
        dur = float(duration_s) if duration_s is not None else None
    except (TypeError, ValueError):
        dur = None
    if dur is not None and dur <= 0:
        dur = None
    out: list[dict] = []
    vistos: set[tuple[float, float, str]] = set()
    for w in value if isinstance(value, (list, tuple)) else []:
        if not isinstance(w, dict):
            continue
        try:
            s = float(w.get("start_s", w.get("start")))
            e = float(w.get("end_s", w.get("end")))
        except (TypeError, ValueError):
            continue
        desc = str(w.get("description") or "").strip()
        if not desc or e <= s or s < 0:
            continue
        if dur is not None and (e > dur + 1e-6 or s >= dur):
            continue
        chave = (round(s, 3), round(e, 3), desc)
        if chave in vistos:
            continue
        vistos.add(chave)
        out.append({"start_s": round(s, 3), "end_s": round(e, 3), "description": desc})
    out.sort(key=lambda w: (w["start_s"], w["end_s"]))
    return out


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _remap(d: Any, table: dict[str, str]) -> dict:
    """Rename the known v1 keys, keeping anything already in English and any unknown extras."""
    d = _as_dict(d)
    out = {k: v for k, v in d.items() if k not in table}
    for old, new in table.items():
        if old in d and new not in d:
            out[new] = d[old]
    return out


def normalize_visual(v: dict | None, duration_s: Any = None) -> dict:
    """v1/v2 visual block -> v2 (English, all keys present). `duration_s` (quando conhecida)
    limita `windows` às janelas dentro da duração; sem ela, valida só a forma/inversão."""
    v = _remap(_as_dict(v), _VISUAL)
    people = v.get("people")
    count = v.get("people_count")
    if isinstance(people, list):
        people = _strings(people)
        count = len(people) if count is None and people else count      # lista vazia sem count -> None (idempotente)
    else:
        count = people if count is None else count
        people = []
    focus = v.get("focus") if isinstance(v.get("focus"), dict) else {}
    return {
        "description": str(v.get("description") or ""),
        "how_to_use": str(v.get("how_to_use") or ""),
        "do_not_use": str(v.get("do_not_use") or ""),
        "pairs_with": _strings(v.get("pairs_with")),
        "hook_lines": _strings(v.get("hook_lines")),
        "objects": _strings(v.get("objects")),
        "tags": _strings(v.get("tags")),
        "scene": _enum(v.get("scene", ""), SCENE),
        "framing": _enum(v.get("framing", ""), FRAMING),
        "people": people,
        "people_count": count if isinstance(count, int) else None,
        "focus": {"x": _number(focus.get("x")), "y": _number(focus.get("y"))},
        "text_in_image": _strings(v.get("text_in_image")),
        "energy": _enum(v.get("energy", ""), ENERGY),
        "tone": _strings(v.get("tone")),
        "color": _enum(v.get("color", ""), COLOR),
        "sensitive": str(v.get("sensitive") or ""),
        "read_by": str(v.get("read_by") or ""),
        "domains": _domains(v.get("domains")),
        "not_for": _strings(v.get("not_for")),
        "windows": _windows(v.get("windows"), duration_s),
    }


def normalize_image_meta(m: dict | None) -> dict:
    """v1/v2 image sidecar -> v2."""
    m = _remap(_as_dict(m), _IMAGE_TOP)
    src = _remap(m.get("source"), _SOURCE)
    f = _remap(m.get("file"), _FILE)
    d = _remap(m.get("defaults"), {"licenca": "license", "ia_gerado": "ai_generated"})
    return {
        "schema": IMAGE_META,
        "source": {"site": src.get("site", ""), "page": src.get("page", ""), "title": src.get("title", ""),
                   "license": _enum(src.get("license", ""), LICENSE), "author": src.get("author", ""),
                   "description": src.get("description", ""), "date": src.get("date", "")},
        "file": {"width": f.get("width"), "height": f.get("height"), "aspect": f.get("aspect")},
        "defaults": {"license": _enum(d.get("license"), LICENSE), "ai_generated": d.get("ai_generated")},
        "visual": normalize_visual(m.get("visual")),
        **{k: v for k, v in m.items() if k not in ("schema", "source", "file", "defaults", "visual")},
    }


def normalize_video_meta(m: dict | None) -> dict:
    """v1/v2 video sidecar -> v2."""
    m = _remap(_as_dict(m), _VIDEO_TOP)
    src = _remap(m.get("source"), _VIDEO_SOURCE)
    clip = _as_dict(m.get("clip"))
    clip = {_CLIP.get(k, k): v for k, v in clip.items()}
    tech = _remap(m.get("technical"), _TECHNICAL)
    d = _remap(m.get("defaults"), {"licenca": "license", "ia_gerado": "ai_generated"})
    return {
        "schema": VIDEO_META,
        "source": {k: src.get(k) for k in ("site", "page", "title", "channel", "upload_date", "downloaded_at")},
        "clip": clip,
        "technical": {k: tech.get(k) for k in ("duration_s", "width", "height", "sha1", "has_audio")},
        "defaults": {"license": _enum(d.get("license"), LICENSE), "ai_generated": d.get("ai_generated")},
        "credit": m.get("credit", ""),
        "visual": normalize_visual(m.get("visual"), tech.get("duration_s")),
        **{k: v for k, v in m.items() if k not in ("schema", "source", "clip", "technical", "defaults", "credit", "visual")},
    }


def normalize_item(it: dict | None) -> dict:
    """v1/v2 library manifest item -> v2. `contem_logo` (v1) é descartada: a lógica de logo foi removida em 2026-12-11."""
    it = _remap(_as_dict(it), _ITEM)
    it.pop("contem_logo", None)
    return {**it, "type": _enum(it.get("type"), TYPE), "license": _enum(it.get("license"), LICENSE),
            "missing": bool(it.get("missing")),
            "domains": _domains(it.get("domains")), "not_for": _strings(it.get("not_for"))}


def type_of(item: dict) -> str:
    """`image`/`sfx`/`music`/`gif` for a v1 or v2 manifest item."""
    return _enum(item.get("type", item.get("tipo")), TYPE)


def normalize_episode_manifest(m: dict | None) -> dict:
    """v1/v2 episode manifest -> v2 (metadados do vídeo embutidos no item, sem sidecar)."""
    m = _as_dict(m)
    raw = _pick(m, "items", "itens", default={}) or {}
    items = {}
    for sha, it in raw.items():
        it = _remap(_as_dict(it), _EPISODE_ITEM)
        out = {**it, "sha1": it.get("sha1") or str(sha),
               "used_in": _strings(it.get("used_in"))}
        if "visual" in it:
            _tech = it.get("technical") if isinstance(it.get("technical"), dict) else {}
            out["visual"] = normalize_visual(it.get("visual"),
                                             it.get("duration_s") or _tech.get("duration_s"))
        if "defaults" in it:
            d = _remap(it.get("defaults"), {"licenca": "license", "ia_gerado": "ai_generated"})
            out["defaults"] = {"license": _enum(d.get("license"), LICENSE),
                               "ai_generated": d.get("ai_generated")}
        items[str(sha)] = out
    # `updated` preservado no roundtrip (era descartado: save->load apagava o carimbo e o
    # load_index do catálogo não detectava manifesto de episódio mais novo que o índice).
    out_m = {"schema": EPISODE_ASSETS, "episode": m.get("episode", ""),
             "updated": str(m.get("updated") or m.get("atualizado") or ""), "items": items}
    # Manifesto global de B-roll (.metadata/manifests/: 1 por campanha/episódio) carimba a
    # campanha dona (relativa à raiz de saída ou nome da pasta) — escopo do catálogo.
    # Preservado só quando presente (roundtrip legado intocado).
    if m.get("campaign"):
        out_m["campaign"] = str(m["campaign"])
    return out_m


def normalize_asset(a: dict | None) -> dict:
    """Entrada do catálogo `asset/1` (um JSON por sha1) -> forma canônica. Formato novo: só inglês, sem aliases v1.

    Nunca levanta e é idempotente. `visual` é normalizado quando presente (imagens); sons/músicas podem não ter
    o bloco e carregam `domains`/`not_for` no nível do item. `id` cai em `sha1` quando ausente (chave dos manifestos).
    Valores de `domains` fora do enum DOMAINS são descartados."""
    a = _as_dict(a)
    out = {**a, "schema": SCHEMA_ASSET,
           "id": str(a.get("id") or a.get("sha1") or ""),
           "type": _enum(a.get("type"), TYPE),
           "license": _enum(a.get("license"), LICENSE),
           "missing": bool(a.get("missing")),
           "tags": _strings(a.get("tags")),
           "domains": _domains(a.get("domains")),
           "not_for": _strings(a.get("not_for")),
           "used_in": _strings(a.get("used_in"))}
    if "visual" in a:
        out["visual"] = normalize_visual(a.get("visual"))
    return out


def normalize_catalog_index(m: dict | None) -> dict:
    """Índice gerado `_catalogo/index.json` (`catalog-index/1`) -> forma canônica. Nunca editado à mão;
    o build sempre regenera. Itens mantêm os campos de filtro normalizados (type/license/tags/domains/not_for/missing)
    e qualquer campo extra (`base`, `visual` quando o build embute o bloco visual); as chaves (sha1) viram str.
    Nunca levanta e é idempotente."""
    m = _as_dict(m)
    raw = m.get("items")
    items = {}
    if isinstance(raw, dict):
        for sha, it in raw.items():
            it = _as_dict(it)
            out = {**it, "type": _enum(it.get("type"), TYPE), "license": _enum(it.get("license"), LICENSE),
                   "tags": _strings(it.get("tags")), "domains": _domains(it.get("domains")),
                   "not_for": _strings(it.get("not_for")), "missing": bool(it.get("missing"))}
            if "visual" in it:
                out["visual"] = normalize_visual(it.get("visual"))
            items[str(sha)] = out
    return {**m, "schema": SCHEMA_CATALOG_INDEX, "updated": str(m.get("updated") or ""), "items": items}


def domain_ok(item: dict | None, domain: str) -> bool:
    """Filtro de domínio (PRD asset-library-catalog, F3; Q5: `general` = sem filtro).

    O asset passa se ``domains`` ∩ {domain} ≠ ∅ **ou** ``domains`` está vazio (asset não classificado
    serve pra tudo); ``not_for`` contendo o domínio ativo bloqueia. Olha ``domains``/``not_for`` no nível
    do item e também no bloco ``visual`` (image-meta/2). Domínio fora do enum ou vazio = sem filtro."""
    d = str(domain or "").strip().lower()
    if d not in DOMAINS or d == "general":
        return True
    a = _as_dict(item)
    not_for = set(_strings(a.get("not_for")))
    doms = set(_domains(a.get("domains")))
    v = _as_dict(a.get("visual"))
    if v:
        not_for |= set(_strings(v.get("not_for")))
        doms |= set(_domains(v.get("domains")))
    if d in not_for:
        return False
    if not doms:
        return True
    return d in doms
