"""Catálogo único da biblioteca de assets, chaveado por sha1 (PRD asset-library-catalog, F1).

Layout: ``<BIBLIOTECA_ROOT>/_catalogo/<sha1[:2]>/<sha1>.json`` (contrato ``asset/1``, um JSON por asset)
+ ``<BIBLIOTECA_ROOT>/_catalogo/index.json`` (``catalog-index/1``, gerado por build — nunca editado à mão).

O catálogo é DERIVADO: ``build`` sempre regenera a partir das fontes (manifestos + sidecars); ``check``
compara com o disco por sha1. NUNCA apaga arquivo de asset: o catálogo referencia por ``path`` + sha1.

Fontes varridas por build/check:
  (a) manifesto global ``ASSETS_ROOT/manifesto.json`` (assets/2) + sidecars ``image-meta/2`` ao lado das imagens;
  (b) manifestos de episódio (episode-assets) sob a raiz de saída (settings roots.saida):
      ``**/assets/*/_manifest/manifesto.json`` e ``cortes/**/assets/_manifest/manifesto.json``
      (restos legados entram no catálogo — decisão Q4 do PRD).

``path`` no catálogo é relativo a ASSETS_ROOT (biblioteca global) ou à raiz de saída (assets de
campanha/episódio); ``resolve_path`` tenta as bases na ordem. Toda leitura passa pelos normalizadores
de ``core.asset_schema`` (um lugar só por reader); toda escrita é atômica (``core.atomicio``).

F4 (PRD §7.5): ``export`` regenera o manifesto de episódio como export gerado e guarda o original no
journal (backup em ``_catalogo/_backup/<ts>/``); ``migrate_plan``/``migrate_apply``/``migrate_rollback``
migram os manifestos legados seguindo a regra de migração de dados do usuário: dry-run que não escreve
→ ``--apply --confirm <sha1 do plano>`` → journal com mapa inverso → verificação por sha1 → rollback.
Nada fora do journal é apagado; backup é cópia, nunca move.

Determinístico: build 2x -> ``index.json`` idêntico byte a byte (chaves ordenadas via sort_keys;
``updated`` derivado das fontes, nunca do relógio).
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from core import asset_schema as S
from core.atomicio import read_json, write_json, write_text
from core.hashing import sha1_file, sha1_json
from core.paths import ASSETS_ROOT, CATALOGO_DIR, biblioteca_root
from core.settings import load as settings
from . import manifest as assets_manifest
from . import meta as assets_meta

INDEX = "index.json"
VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv"}
PLAN_SCHEMA = "assets-catalog-migrate-plan/1"
JOURNAL_SCHEMA = "assets-catalog-journal/1"
# Campos do item de manifesto da biblioteca (assets/2) que entram no asset/1.
_ITEM_KEYS = ("type", "path", "name", "ext", "bytes", "s3_key", "license", "ai_generated", "source",
              "notes", "added", "missing", "duration_s", "width", "height", "tags", "domains", "not_for")
# Campos do índice (catalog-index/1) — os de filtro da busca + `visual` (para o find rodar lendo só o
# índice, 0 aberturas de sidecar) + `base` (fonte do path: "assets_root" = biblioteca global, "saida" = campanha).
_INDEX_KEYS = ("type", "path", "license", "ai_generated", "tags", "domains", "not_for", "missing", "base", "visual", "human_reviewed")


def _uniq(v: Any) -> list[str]:
    if isinstance(v, str):
        v = [v]
    if not isinstance(v, (list, tuple)):
        return []
    return sorted({x for x in v if isinstance(x, str) and x})


def _write_json_sorted(path: Path, obj: Any) -> None:
    """write_json com sort_keys: build 2x -> bytes idênticos."""
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def _fontes_padrao() -> dict:
    """Fontes padrão: biblioteca global legada + raiz de saída + catálogo na raiz da biblioteca."""
    s = settings()
    return {"assets_root": ASSETS_ROOT, "saida": s.paths.raiz_saida,
            "catalogo": biblioteca_root() / CATALOGO_DIR}


def _dir_em(d: Path, nome_l: str) -> Path | None:
    """Subdiretório de ``d`` cujo nome bate com ``nome_l`` (case-insensitive, como o ``glob`` no Windows)."""
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.is_dir() and e.name.lower() == nome_l:
                    return Path(e.path)
    except OSError:
        return None
    return None


def _arquivo_em(d: Path, nome_l: str) -> Path | None:
    """Arquivo dentro de ``d`` cujo nome bate com ``nome_l`` (case-insensitive), ou None."""
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.is_file() and e.name.lower() == nome_l:
                    return Path(e.path)
    except OSError:
        return None
    return None


def _manifestos_episodio(saida: Path) -> list[Path]:
    """Manifestos de episódio (e restos legados) sob a raiz de saída, em ordem determinística.

    Padrões (iguais aos do glob antigo): ``**/assets/*/_manifest/manifesto.json`` (episódio) e
    ``**/cortes/**/assets/_manifest/manifesto.json`` (legado). Um ÚNICO ``os.walk`` com poda: pastas
    ocultas (nome começando com ``.``, ex.: ``.clippia``/``.git``) e pastas internas (nome começando
    com ``_``, exceto o próprio dir de manifesto) não são percorridas — antes o glob vasculhava a
    árvore inteira a cada chamada (várias por build) e o filtro posterior descartava só os ``.``;
    a poda devolve o mesmo conjunto sobre as fontes reais (ver testes). Nomes comparados
    case-insensitive, como o ``glob`` no Windows.
    """
    s = settings()
    assets_l = s.paths.pastas.get("assets", "assets").lower()
    cortes_l = s.paths.pastas.get("cortes", "cortes").lower()
    man = s.naming.clipes.get("manifesto", "_manifest")
    man_l = man.lower()
    found: set[Path] = set()
    if saida.is_dir():
        for dirpath, dirnames, _filenames in os.walk(saida):
            # poda in-place: não desce em dirs .x nem _x (exceto o próprio dir de manifesto)
            dirnames[:] = [d for d in dirnames
                           if not d.startswith(".") and (not d.startswith("_") or d.lower() == man_l)]
            p = Path(dirpath)
            if p.name.lower() != assets_l:
                continue
            sob_cortes = any(part.lower() == cortes_l for part in p.relative_to(saida).parts[:-1])
            for d in dirnames:                              # filhos do dir "assets" (já podados)
                if d.lower() == man_l:
                    # legado: <...>/cortes/<...>/assets/_manifest/manifesto.json
                    if sob_cortes:
                        mf = _arquivo_em(p / d, "manifesto.json")
                        if mf:
                            found.add(mf)
                else:
                    # episódio: <...>/assets/<d>/_manifest/manifesto.json
                    md = _dir_em(p / d, man_l)
                    if md:
                        mf = _arquivo_em(md, "manifesto.json")
                        if mf:
                            found.add(mf)
    out = []
    for f in sorted(found):
        rel = f.relative_to(saida)
        if any(p.startswith(".") for p in rel.parts):
            continue
        out.append(f)
    return out


def _read_json_cached(cache: dict, path: Path) -> Any:
    """``read_json`` com memo por path dentro de um build: o mesmo manifesto/sidecar não é lido 2x."""
    key = str(path)
    if key not in cache:
        cache[key] = read_json(path)
    return cache[key]


def _escopo(manifest_path: Path, saida: Path, assets_pasta: str) -> str:
    """Prefixo de campanha (relativo à raiz de saída) dono do manifesto: usado no ``used_in`` do catálogo."""
    partes = list(manifest_path.parent.relative_to(saida).parts)[:-1]      # tira "_manifest"
    if partes and partes[-1] == assets_pasta:                               # legado: .../assets/_manifest
        partes = partes[:-1]
    elif len(partes) >= 2 and partes[-2] == assets_pasta:                   # episódio: assets/<ep>/_manifest
        partes = partes[:-2]
    return "/".join(partes)


def _base_arquivo(manifest_path: Path) -> Path:
    """Pasta base do campo ``file`` do manifesto: ``assets/<ep>/broll/`` no layout novo, o próprio
    ``assets/`` no layout legado."""
    assets_dir = manifest_path.parent.parent
    broll = assets_dir / "broll"
    return broll if broll.is_dir() else assets_dir


def _rel_ou_abs(p: Path, base: Path) -> str:
    try:
        return p.relative_to(base).as_posix()
    except ValueError:
        return p.as_posix()


def resolve_path(asset: dict, assets_root: Path = ASSETS_ROOT, saida: Path | None = None) -> Path | None:
    """Resolve o ``path`` do asset (relativo a ASSETS_ROOT ou à raiz de saída) -> Path absoluto existente,
    ou o primeiro candidato quando nenhum existe (para o check reportar órfão)."""
    if saida is None:
        saida = settings().paths.raiz_saida
    raw = str(asset.get("path") or "")
    if not raw:
        return None
    cands = [saida / raw, assets_root / raw, biblioteca_root() / raw]
    for c in cands:
        if c.exists():
            return c
    return cands[0]


def _merge_item(a: dict, it: dict) -> None:
    """Item do manifesto global (já normalizado assets/2) -> asset/1 (fonte autoritativa da biblioteca)."""
    for k in _ITEM_KEYS:
        v = it.get(k)
        if v is None or v == "" or v == []:
            continue
        if isinstance(v, list):
            a[k] = _uniq((a.get(k) or []) + v)
        else:
            a[k] = v
    if it.get("visual"):
        a["visual"] = S.normalize_visual(it["visual"])
    hr = S.normalize_human_reviewed(it.get("human_reviewed"))
    if hr is not None:
        a["human_reviewed"] = hr


def _merge_ep(a: dict, it: dict, base: Path, saida: Path) -> None:
    """Item de manifesto de episódio (episode-assets/2) -> asset/1 (preenche lacunas; não pisa no global)."""
    file = str(it.get("file") or "")
    if file:
        p = base / file
        a.setdefault("path", _rel_ou_abs(p, saida))
        a.setdefault("name", Path(file).name)
        ext = Path(file).suffix.lower()
        if ext:
            a.setdefault("ext", ext)
        if not a.get("type") and ext in VIDEO_EXTS:
            a["type"] = "video"
        if p.is_file():
            a["missing"] = False
            a.setdefault("bytes", p.stat().st_size)
        else:
            a.setdefault("missing", True)
    for k in ("duration_s", "width", "height"):
        if it.get(k) is not None:
            a.setdefault(k, it[k])
    if it.get("visual"):
        a["visual"] = S.normalize_visual(it["visual"])
        v = it["visual"]
        a["domains"] = _uniq((a.get("domains") or []) + v.get("domains", []))
        a["not_for"] = _uniq((a.get("not_for") or []) + v.get("not_for", []))
        a["tags"] = _uniq((a.get("tags") or []) + v.get("tags", []))
    hr = S.normalize_human_reviewed(it.get("human_reviewed"))   # confirmação humana entra na projeção
    if hr is not None:
        a["human_reviewed"] = hr
    if it.get("url"):
        a.setdefault("source", str(it["url"]))
    if it.get("note"):
        a.setdefault("notes", str(it["note"]))
    if it.get("downloaded_at"):
        a.setdefault("added", str(it["downloaded_at"]))


def _coletar(f: dict, manifestos: list[Path] | None = None, cache: dict | None = None) -> dict[str, dict]:
    """Varre as fontes -> {sha1: {"asset": {...}, "arquivo": Path|None, "used_in": [...]}}.

    ``arquivo`` é o caminho real quando o arquivo existe (None = ausente). Toda leitura passa pelos
    normalizadores de core.asset_schema via manifest.load/meta.load/S.normalize_episode_manifest.
    ``manifestos``/``cache``: quando dados (build), reutiliza o walk e os JSONs já lidos — sem varrer
    nem reler o mesmo arquivo 2x no mesmo build.
    """
    assets_root, saida = Path(f["assets_root"]), Path(f["saida"])
    s = settings()
    assets_pasta = s.paths.pastas.get("assets", "assets")
    if cache is None:
        cache = {}
    out: dict[str, dict] = {}

    def _novo(sha: str) -> dict:
        return out.setdefault(sha, {"asset": {"id": sha}, "arquivo": None, "used_in": [], "base": None})

    # (a) manifesto global + sidecars image-meta/2 ao lado das imagens
    mf = assets_root / assets_manifest.MANIFEST
    if mf.is_file():
        for sha, it in assets_manifest.load(assets_root).items():
            e = _novo(sha)
            e["base"] = "assets_root"
            _merge_item(e["asset"], it)
            if S.type_of(it) == "image" and not it.get("missing"):
                m = assets_meta.load(assets_root / it["path"])
                if m and m.get("visual"):
                    e["asset"]["visual"] = m["visual"]
                    e["asset"]["sidecar"] = it["path"] + ".meta.json"
                    v = m["visual"]
                    e["asset"]["domains"] = _uniq((e["asset"].get("domains") or []) + v.get("domains", []))
                    e["asset"]["not_for"] = _uniq((e["asset"].get("not_for") or []) + v.get("not_for", []))
                    e["asset"]["tags"] = _uniq((e["asset"].get("tags") or []) + v.get("tags", []))
            p = assets_root / it.get("path", "")
            if not it.get("missing") and p.is_file():
                e["arquivo"] = p

    # (b) manifestos de episódio + restos legados sob a raiz de saída
    for mfile in (manifestos if manifestos is not None else _manifestos_episodio(saida)):
        m = S.normalize_episode_manifest(_read_json_cached(cache, mfile))
        escopo = _escopo(mfile, saida, assets_pasta)
        base = _base_arquivo(mfile)
        for sha, it in m.get("items", {}).items():
            e = _novo(str(sha))
            if e.get("base") is None:
                e["base"] = "saida"
            _merge_ep(e["asset"], it, base, saida)
            for ref in it.get("used_in", []):
                u = f"{escopo}:{ref}" if escopo else str(ref)
                if u not in e["used_in"]:
                    e["used_in"].append(u)
            if e["arquivo"] is None:
                file = str(it.get("file") or "")
                if file and (base / file).is_file():
                    e["arquivo"] = base / file
    for e in out.values():
        e["used_in"] = sorted(e["used_in"])
    return out


def build(sources: dict | None = None) -> dict:
    """Varre as fontes e (re)gera o catálogo: um JSON por sha1 + index.json. Nunca apaga nada.

    ``sources``: None = fontes padrão (ver ``_fontes_padrao``); dict opcional com
    ``"assets_root"``/``"saida"``/``"catalogo"`` (usado pelos testes em tmp).
    -> {"catalogo": Path, "index": Path, "itens": int, "fontes": int}
    """
    f = _fontes_padrao() | (sources or {})
    assets_root, saida, catalogo = Path(f["assets_root"]), Path(f["saida"]), Path(f["catalogo"])
    if catalogo == ASSETS_ROOT or catalogo.is_relative_to(ASSETS_ROOT):
        raise SystemExit("o catálogo não pode ser gravado dentro de content/ (somente leitura); "
                         "preencha roots.biblioteca em settings/paths.yaml")
    manifestos = _manifestos_episodio(saida)                # um único walk por build
    cache: dict[str, Any] = {}
    fontes = _coletar(f, manifestos=manifestos, cache=cache)

    updates: list[str] = []
    mf = assets_root / assets_manifest.MANIFEST
    raw_global = _read_json_cached(cache, mf) if mf.is_file() else {}
    if isinstance(raw_global.get("updated"), str) and raw_global["updated"]:
        updates.append(raw_global["updated"])
    for mfile in manifestos:
        raw = _read_json_cached(cache, mfile)
        u = raw.get("updated") or raw.get("atualizado")
        if isinstance(u, str) and u:
            updates.append(u)

    catalogo.mkdir(parents=True, exist_ok=True)
    norm: dict[str, dict] = {}
    for sha in sorted(fontes):
        a = S.normalize_asset(fontes[sha]["asset"])
        a["id"] = sha
        a["used_in"] = fontes[sha]["used_in"]
        norm[sha] = a
        _write_json_sorted(catalogo / sha[:2] / f"{sha}.json", a)

    itens = {sha: {k: norm[sha].get(k) for k in _INDEX_KEYS} for sha in sorted(norm)}
    for sha, e in fontes.items():
        itens[sha]["base"] = e.get("base") or "assets_root"
    index = S.normalize_catalog_index({"schema": S.SCHEMA_CATALOG_INDEX,
                                       "updated": max(updates) if updates else "", "items": itens})
    _write_json_sorted(catalogo / INDEX, index)
    return {"catalogo": catalogo, "index": catalogo / INDEX, "itens": len(norm),
            "fontes": 1 + len(manifestos)}


def _le_catalogo(catalogo: Path) -> dict[str, dict]:
    """Entradas do catálogo em disco: {sha1: asset/1 normalizado}. Varre os arquivos por sha1;
    se o index.json existir, também conferido (item de índice sem arquivo de asset = entrada quebrada)."""
    entradas: dict[str, dict] = {}
    for f in sorted(catalogo.glob("*/*.json")):
        if f.name == INDEX:
            continue
        entradas[f.stem] = S.normalize_asset(read_json(f))
    idx = catalogo / INDEX
    if idx.is_file():
        index = S.normalize_catalog_index(read_json(idx))
        for sha in index.get("items", {}):
            entradas.setdefault(sha, S.normalize_asset({"id": sha}))
    return entradas


def check(sources: dict | None = None) -> list[str]:
    """Valida o catálogo contra o disco. -> lista de problemas; vazia = ok.

    "ERRO ..." = problema grave (sem entrada, sha1 que não bate, órfão). "PENDENTE ..." = sidecar de
    imagem com visual válido mas sem ``domains`` — só lista, não é erro.
    ``sources``: mesmo dict opcional de build (testes em tmp).
    """
    f = _fontes_padrao() | (sources or {})
    assets_root, saida, catalogo = Path(f["assets_root"]), Path(f["saida"]), Path(f["catalogo"])
    problemas: list[str] = []
    if not catalogo.is_dir():
        return [f"ERRO catálogo ausente: {catalogo} (rode assets-catalog build)"]
    entradas = _le_catalogo(catalogo)
    fontes = _coletar(f)

    # 1) todo item com arquivo presente tem entrada no catálogo e o sha1 do arquivo bate com a chave
    for sha in sorted(fontes):
        arq = fontes[sha]["arquivo"]
        if arq is None:
            continue
        real = sha1_file(arq)
        if real != sha:
            problemas.append(f"ERRO sha1 do arquivo não bate com a chave da fonte: {arq} "
                             f"(fonte {sha[:12]}, arquivo {real[:12]})")
        if real not in entradas:
            problemas.append(f"ERRO sem entrada no catálogo: {arq} (sha1 {real[:12]})")

    # 2) entradas do catálogo: arquivo existe (senão órfão) e sha1 bate com a chave
    for sha in sorted(entradas):
        a = entradas[sha]
        if not (catalogo / sha[:2] / f"{sha}.json").is_file():
            problemas.append(f"ERRO item do índice sem arquivo de catálogo: {sha[:12]}")
        if a.get("missing"):
            continue
        arq = resolve_path(a, assets_root, saida)
        if arq is None or not arq.exists():
            problemas.append(f"ERRO órfão: entrada sem arquivo e missing=false: {sha[:12]} ({a.get('path')})")
            continue
        real = sha1_file(arq)
        if real != sha:
            problemas.append(f"ERRO sha1 do arquivo não bate com a chave do catálogo: {arq} "
                             f"(chave {sha[:12]}, arquivo {real[:12]})")

    # 3) sidecars de imagem com visual válido mas sem domains (pendente, não erro)
    for sha in sorted(entradas):
        a = entradas[sha]
        v = a.get("visual")
        if v and not assets_meta.validate_visual(v) and not a.get("domains") and not v.get("domains"):
            problemas.append(f"PENDENTE domains: {a.get('path')} (visual válido sem domains; rode assets-describe --force)")
    return problemas


def _updated_fontes(assets_root: Path, saida: Path) -> list[str]:
    """Campos `updated`/`atualizado` das fontes (manifesto global + manifestos de episódio), em ordem."""
    out: list[str] = []
    mf = assets_root / assets_manifest.MANIFEST
    if mf.is_file():
        try:
            raw = read_json(mf) or {}
        except (OSError, ValueError):
            raw = {}
        u = raw.get("updated") or raw.get("atualizado")
        if isinstance(u, str) and u:
            out.append(u)
    for mfile in _manifestos_episodio(saida):
        try:
            raw = read_json(mfile) or {}
        except (OSError, ValueError):
            continue
        u = raw.get("updated") or raw.get("atualizado")
        if isinstance(u, str) and u:
            out.append(u)
    return out


def load_index(sources: dict | None = None) -> dict | None:
    """Lê `<catalogo>/index.json` (catalog-index/1 via normalize) quando presente e válido; senão None.

    Válido = arquivo existe, parseia, normaliza para catalog-index/1 com `items` mapa e `updated` >= o
    `updated` de TODA fonte (manifesto global + manifestos de episódio) — índice mais velho que a fonte
    é stale e cai no fallback (modo antigo: manifesto + sidecars). Validação leve: não abre sidecar e não
    hasheia arquivo (o `check` completo continua existindo para o comando `assets-catalog check`).
    ``sources``: mesmo dict opcional de build (testes em tmp).
    """
    f = _fontes_padrao() | (sources or {})
    assets_root, saida, catalogo = Path(f["assets_root"]), Path(f["saida"]), Path(f["catalogo"])
    idx = catalogo / INDEX
    if not idx.is_file():
        return None
    try:
        index = S.normalize_catalog_index(read_json(idx))
    except (OSError, ValueError):
        return None
    if index.get("schema") != S.SCHEMA_CATALOG_INDEX or not isinstance(index.get("items"), dict):
        return None
    updates = _updated_fontes(assets_root, saida)
    if updates and (not index.get("updated") or index["updated"] < max(updates)):
        return None                                    # stale: fonte mais nova que o índice
    return index


def itens_biblioteca(index: dict, base: str = "assets_root") -> dict[str, dict]:
    """Itens do índice cuja fonte é a biblioteca global (`base` == "assets_root"): {sha1: item}.
    Itens de base antiga (sem o campo) contam como biblioteca. Os de campanha/episódio (`saida`) não entram."""
    return {sha: it for sha, it in (index.get("items") or {}).items() if it.get("base", "assets_root") == base}


def episode_manifest(path: Path) -> dict:
    """Manifesto de episódio em ``path`` normalizado (episode-assets/2); ausente/ilegível = {} vazio.
    Leitura ÚNICA do manifesto pela porta de assets (RF6 do PRD broll-biblioteca) — consumidores
    (preflight.broll_meta, broll_reuse) não leem mais o JSON cru por conta própria."""
    try:
        raw = read_json(Path(path))
    except (OSError, ValueError):
        raw = {}
    return S.normalize_episode_manifest(raw)


def episode_item_for_file(video: Path) -> dict | None:
    """Item normalizado do manifesto de episódio dono de ``video`` (nome de arquivo casa com `file`),
    ou None. Layouts: manifesto ao lado do vídeo (legado) e `<ep>/broll/<vídeo>` com manifesto em
    `<ep>/_manifest/` (layout do download-asset) — a MESMA busca que vivia em preflight.broll_meta."""
    video = Path(video)
    man = settings().naming.clipes["manifesto"]
    cands = [video.parent / man / "manifesto.json"]
    if video.parent.name == "broll":
        cands.insert(0, video.parent.parent / man / "manifesto.json")
    for mf in cands:
        if not mf.is_file():
            continue
        for it in episode_manifest(mf).get("items", {}).values():
            if str(it.get("file") or "") == video.name:
                return it
    return None


def projection(sources: dict | None = None) -> list[dict]:
    """Projeção em memória dos VÍDEOS do catálogo para consumo externo (RF1/RF2 do PRD broll-biblioteca;
    Q1 = só em memória, sem tocar o schema persistido).

    Fonte preferida: os `asset/1` em disco (`_le_catalogo`), que já persistem `duration_s`/`visual`
    — o `index.json` NÃO tem `duration_s` (P5), então a projeção enriquece em memória a partir deles,
    sem mudar o índice gravado. Sem catálogo em disco, coleta das fontes em memória (`_coletar`).
    Item: `{sha1, nome, caminho(Path), path, duration_s, license, ai_generated, visual, tags, domains,
    not_for, notes, base, origem}` com `origem="biblioteca"` para base `assets_root` (global) e
    `"catalogo"` para as demais. Só entra vídeo com arquivo EXISTENTE e não-missing.
    """
    f = _fontes_padrao() | (sources or {})
    assets_root, saida, catalogo = Path(f["assets_root"]), Path(f["saida"]), Path(f["catalogo"])
    base_por_sha: dict[str, str] = {}
    idx_path = catalogo / INDEX
    if idx_path.is_file():
        try:
            bruto = read_json(idx_path)
            base_por_sha = {str(k): str((v or {}).get("base") or "")
                            for k, v in (bruto.get("items") or {}).items()}
        except (OSError, ValueError):
            base_por_sha = {}

    def _monta(sha: str, a: dict, caminho: Path | None, base: str | None) -> dict | None:
        ext = Path(str(a.get("path") or (caminho.name if caminho else ""))).suffix.lower()
        if a.get("type") != "video" and ext not in VIDEO_EXTS:
            return None
        if a.get("missing") or caminho is None or not caminho.is_file():
            return None
        b = base or base_por_sha.get(str(sha)) or "assets_root"
        return {"sha1": str(sha), "nome": str(a.get("name") or caminho.name), "caminho": caminho,
                "path": str(a.get("path") or ""), "duration_s": a.get("duration_s"),
                "license": a.get("license"), "ai_generated": a.get("ai_generated"),
                "human_reviewed": S.normalize_human_reviewed(a.get("human_reviewed")),
                "visual": S.normalize_visual(a.get("visual")) if a.get("visual") else {},
                "tags": list(a.get("tags") or []), "domains": list(a.get("domains") or []),
                "not_for": list(a.get("not_for") or []), "notes": str(a.get("notes") or ""),
                "base": b, "origem": "biblioteca" if b == "assets_root" else "catalogo"}

    entradas = _le_catalogo(catalogo) if catalogo.is_dir() else {}
    if entradas:
        out = []
        for sha in sorted(entradas):
            a = entradas[sha]
            it = _monta(sha, a, resolve_path(a, assets_root, saida), None)
            if it:
                out.append(it)
        return out
    out = []
    for sha, e in sorted(_coletar(f).items()):
        it = _monta(sha, e["asset"], e.get("arquivo"), e.get("base"))
        if it:
            out.append(it)
    return out


def refresh_projection(sources: dict | None = None) -> dict:
    """Atualiza a projeção persistida (rebuild do catálogo via `build`) — porta que o download
    chama ao concluir (RF5 do PRD broll-biblioteca). Nenhum arquivo de mídia é movido."""
    return build(sources)


def _novo_manifesto(mfile: Path, entradas: dict, saida: Path, episode: str = "") -> dict:
    """Conteúdo novo (episode-assets/2) do manifesto em ``mfile``, gerado do catálogo: ``used_in``
    sincronizado (prefixo do escopo removido) + metadados do asset (duração/dimensões)."""
    s = settings()
    assets_pasta = s.paths.pastas.get("assets", "assets")
    escopo = _escopo(mfile, saida, assets_pasta)
    m = S.normalize_episode_manifest(read_json(mfile))
    prefix = escopo + ":"

    def _ref(u: str) -> str:
        if u.startswith(prefix):
            return u[len(prefix):]
        return u.split(":", 1)[1] if ":" in u else u

    items: dict[str, dict] = {}
    for sha, it in m.get("items", {}).items():
        sha = str(sha)
        novo = dict(it)
        a = entradas.get(sha)
        if a:
            refs = sorted(_ref(u) for u in a.get("used_in", [])
                          if u == escopo or u.startswith(prefix) or u.startswith(escopo + "/"))
            if refs:
                novo["used_in"] = refs
            for k in ("duration_s", "width", "height"):
                if a.get(k) is not None:
                    novo[k] = a[k]
            hr = S.normalize_human_reviewed(a.get("human_reviewed"))
            if hr is not None and not novo.get("human_reviewed"):
                novo["human_reviewed"] = hr
        items[sha] = novo
    ep = episode or str(m.get("episode") or "")
    return S.normalize_episode_manifest({"schema": S.EPISODE_ASSETS, "episode": ep, "items": items})


def _ts() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _backup_rel(arquivo: Path, bases: list[tuple[Path, str]]) -> Path:
    """Caminho do backup dentro de ``_backup/<ts>/``: espelha o relativo à base (tag/rel)."""
    for base, tag in bases:
        try:
            if arquivo.is_relative_to(base):
                return Path(tag) / arquivo.relative_to(base)
        except ValueError:
            continue
    return Path("_outro") / arquivo.name


def snapshot_arquivos(arquivos: list[Path], catalogo: Path, ts: str,
                      bases: list[tuple[Path, str]]) -> list[dict]:
    """Antes de sobrescrever: copia cada arquivo existente para ``_catalogo/_backup/<ts>/...`` (cópia,
    nunca move) e devolve as entradas do journal. Arquivo que não existe vira ``{"criado": True}``."""
    bdir = catalogo / "_backup" / ts
    entries: list[dict] = []
    for f in sorted({Path(a) for a in arquivos}):
        e: dict = {"arquivo": f.as_posix()}
        if f.is_file():
            bak = bdir / _backup_rel(f, bases)
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, bak)
            e["sha1_antes"] = sha1_file(f)
            e["backup"] = bak.as_posix()
        else:
            e["criado"] = True
        entries.append(e)
    return entries


def write_journal(catalogo: Path, ts: str, comando: str, plano_sha1: str | None,
                  entries: list[dict]) -> Path:
    """Grava ``_catalogo/<comando>-<ts>.journal.json`` (mapa inverso: arquivo -> backup/sha1)."""
    j = {"schema": JOURNAL_SCHEMA, "comando": comando, "ts": ts, "plano_sha1": plano_sha1 or "",
         "backup_dir": (catalogo / "_backup" / ts).as_posix(), "arquivos": entries}
    path = catalogo / f"{comando}-{ts}.journal.json"
    _write_json_sorted(path, j)
    return path


def export(campanha, journal: bool = True) -> dict:
    """Regenera ``assets/<ep>/_manifest/manifesto.json`` (episode-assets/2) de cada episódio da campanha
    a partir do catálogo + used_in (o manifesto de episódio vira export gerado — PRD RF7/F4.1).

    Antes de gravar cada manifesto, o original é guardado no journal (backup em ``_catalogo/_backup/<ts>/``).

    ``campanha``: apelido (settings/campaigns.yaml) ou ``core.paths.Campaign``.
    -> {"campaign": <rel à raiz de saída>, "episodios": {<ep>: nº de itens}, "journal"?: caminho}
    """
    from core.cliplayout import save_episode_manifest
    from core.paths import Campaign

    c = campanha if isinstance(campanha, Campaign) else Campaign.find(str(campanha))
    s = settings()
    raiz = s.paths.raiz_saida
    catalogo = Path(_fontes_padrao()["catalogo"])
    entradas = _le_catalogo(catalogo) if catalogo.is_dir() else {}
    camp_rel = c.root.relative_to(raiz).as_posix() if c.root.is_relative_to(raiz) else c.root.as_posix()
    assets_dir = c.root / s.paths.pastas["assets"]
    man = s.naming.clipes["manifesto"]
    out: dict = {"campaign": camp_rel, "episodios": {}}
    if not assets_dir.is_dir():
        return out
    ts: str | None = None
    entries: list[dict] = []
    for ep_dir in sorted(p for p in assets_dir.iterdir() if p.is_dir()):
        mf = ep_dir / man / "manifesto.json"
        if not mf.is_file():
            continue
        if journal:
            ts = ts or _ts()
            entries += snapshot_arquivos([mf], catalogo, ts,
                                         [(catalogo, "catalogo"), (raiz, "saida")])
        novo_m = _novo_manifesto(mf, entradas, raiz, episode=ep_dir.name)
        save_episode_manifest(c.root, ep_dir.name, novo_m)
        out["episodios"][ep_dir.name] = len(novo_m.get("items", {}))
    if journal and entries:
        for e in entries:
            arq = Path(e["arquivo"])
            if arq.is_file():
                e["sha1_depois"] = sha1_file(arq)
        out["journal"] = write_journal(catalogo, ts, "export", None, entries).as_posix()
    return out


# ── F4.2: migrate (dry-run -> apply --confirm -> journal -> verificação -> rollback) ──

def migrate_plan(sources: dict | None = None) -> dict:
    """Varre as fontes legadas (manifestos de episódio/legados sob roots.saida, incl.
    ``cortes/**/assets/_manifest`` — Q4) e produz o PLANO, SEM ESCREVER NADA.

    -> {"schema": PLAN_SCHEMA, "saida": ..., "entradas": [{sha1, acao, arquivo, used_in[],
       manifestos[]}], "exports": [{manifesto, escopo, episode, itens}]}
    """
    f = _fontes_padrao() | (sources or {})
    saida, catalogo = Path(f["saida"]), Path(f["catalogo"])
    s = settings()
    assets_pasta = s.paths.pastas.get("assets", "assets")
    manifestos = _manifestos_episodio(saida)
    cache: dict[str, Any] = {}
    fontes = _coletar(f, manifestos=manifestos, cache=cache)
    existentes = _le_catalogo(catalogo) if catalogo.is_dir() else {}
    por_sha: dict[str, dict] = {}
    exports: list[dict] = []
    for mfile in manifestos:
        m = S.normalize_episode_manifest(_read_json_cached(cache, mfile))
        escopo = _escopo(mfile, saida, assets_pasta)
        exports.append({"manifesto": mfile.as_posix(), "escopo": escopo,
                        "episode": str(m.get("episode") or ""), "itens": len(m.get("items", {}))})
        for sha in m.get("items", {}):
            sha = str(sha)
            e = fontes.get(sha)
            ent = por_sha.setdefault(sha, {"sha1": sha, "used_in": [], "manifestos": [],
                                           "arquivo": (e["arquivo"].as_posix() if e and e.get("arquivo") else None)})
            if e:
                ent["used_in"] = sorted(set(ent["used_in"]) | set(e["used_in"]))
            mp = mfile.as_posix()
            if mp not in ent["manifestos"]:
                ent["manifestos"].append(mp)
    entradas = []
    for sha in sorted(por_sha):
        ent = por_sha[sha]
        ent["acao"] = "atualizar" if sha in existentes else "criar"
        entradas.append(ent)
    return {"schema": PLAN_SCHEMA, "saida": saida.as_posix(), "entradas": entradas,
            "exports": sorted(exports, key=lambda e: e["manifesto"])}


def plan_sha1(plan: dict) -> str:
    """sha1 do plano canonizado (sort_keys) — é o ``--confirm`` do apply."""
    return sha1_json(plan)


def migrate_apply(confirm: str, sources: dict | None = None) -> dict:
    """Aplica a migração. ``confirm`` precisa ser exatamente o sha1 do plano (dry-run); errado/ausente
    -> SystemExit SEM escrever nada. Passos: snapshot+backup -> build -> export dos _manifest -> journal
    -> verificação por sha1 + check."""
    f = _fontes_padrao() | (sources or {})
    assets_root, saida, catalogo = Path(f["assets_root"]), Path(f["saida"]), Path(f["catalogo"])
    plan = migrate_plan(f)
    sha = plan_sha1(plan)
    if str(confirm or "").strip().lower() != sha:
        raise SystemExit(f"--confirm não bate com o sha1 do plano atual ({sha}); "
                         "rode o dry-run de novo e use o sha1 impresso")
    ts = _ts()
    bases = [(catalogo, "catalogo"), (saida, "saida"), (assets_root, "assets_root")]
    fontes = _coletar(f)
    writes = [catalogo / h[:2] / f"{h}.json" for h in fontes] + [catalogo / INDEX]
    writes += [Path(e["manifesto"]) for e in plan["exports"]]
    entries = snapshot_arquivos(writes, catalogo, ts, bases)          # (c) backup antes de sobrescrever
    build(f)                                                            # (a) build do catálogo
    entradas = _le_catalogo(catalogo)
    for e in plan["exports"]:                                           # (b) export de cada _manifest touched
        mfile = Path(e["manifesto"])
        novo = _novo_manifesto(mfile, entradas, saida)
        write_json(mfile, novo, indent=1)
    for e in entries:
        arq = Path(e["arquivo"])
        e["sha1_depois"] = sha1_file(arq) if arq.is_file() else ""
    journal = write_journal(catalogo, ts, "migrate", sha, entries)      # (c) journal com mapa inverso
    falhas: list[str] = []                                              # (d) verificação por sha1
    for e in entries:
        arq = Path(e["arquivo"])
        if not arq.is_file():
            falhas.append(f"arquivo referenciado ausente após apply: {arq}")
        elif e.get("sha1_depois") and sha1_file(arq) != e["sha1_depois"]:
            falhas.append(f"sha1 mudou depois de gravar: {arq}")
    check_erros = [p for p in check(f) if p.startswith("ERRO")]
    return {"journal": journal.as_posix(), "ts": ts, "plano_sha1": sha,
            "entradas": len(plan["entradas"]), "exports": len(plan["exports"]),
            "arquivos": len(entries), "verificacao": {"falhas": falhas, "check_erros": check_erros}}


def migrate_rollback(journal: str | Path, sources: dict | None = None) -> dict:
    """Restaura os backups do journal byte a byte e remove o que o apply criou de novo
    (só o que está no journal — NADA fora do journal é apagado)."""
    f = _fontes_padrao() | (sources or {})
    catalogo = Path(f["catalogo"])
    jp = Path(journal)
    if not jp.is_absolute():
        jp = catalogo / jp
    jp = jp.resolve()
    if not jp.is_relative_to(catalogo.resolve()):
        raise SystemExit(f"journal fora do catálogo: {jp} (esperado dentro de {catalogo})")
    if not jp.is_file():
        raise SystemExit(f"journal não encontrado: {jp}")
    j = read_json(jp)
    restaurados = removidos = 0
    erros: list[str] = []
    for e in reversed(j.get("arquivos") or []):
        arq = Path(e["arquivo"])
        bak = Path(e["backup"]) if e.get("backup") else None
        try:
            if bak is not None and bak.is_file():
                arq.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(bak, arq)                               # byte a byte
                if e.get("sha1_antes") and sha1_file(arq) != e["sha1_antes"]:
                    erros.append(f"sha1 pós-rollback difere do original: {arq}")
                restaurados += 1
            elif e.get("criado") and arq.exists():
                arq.unlink()
                removidos += 1
        except OSError as ex:
            erros.append(f"{arq}: {ex}")
    return {"journal": jp.as_posix(), "restaurados": restaurados, "removidos": removidos, "erros": erros}
