"""Catálogo único da biblioteca de assets, chaveado por sha1 (PRD asset-library-catalog, F1).

Layout: ``<BIBLIOTECA_ROOT>/_catalogo/<sha1[:2]>/<sha1>.json`` (contrato ``asset/1``, um JSON por asset)
+ ``<BIBLIOTECA_ROOT>/_catalogo/index.json`` (``catalog-index/1``, gerado por build — nunca editado à mão).

O catálogo é DERIVADO: ``build`` sempre regenera a partir das fontes (manifestos + sidecars); ``check``
compara com o disco por sha1. NUNCA apaga arquivo de asset: o catálogo referencia por ``path`` + sha1.

Fontes varridas por build/check:
  (a) manifesto global ``ASSETS_ROOT/manifesto.json`` (assets/2) + sidecars ``image-meta/2`` ao lado das imagens;
  (b) manifestos de episódio (episode-assets) sob a raiz de saída (settings roots.saida):
      ``**/assets/*/_manifest/manifesto.json`` e ``cortes/**/assets/_manifest/manifesto.json``
      (restos legados entram no catálogo — decisão Q4 do PRD);
  (c) varredura de órfãos: vídeo sob qualquer ``assets/`` da saída sem entrada em manifesto
      (ex.: download feito na mão, fora do ``download-asset``) entra por sha1 marcado
      "sem manifesto" — nunca ganha ``source``/URL inventada.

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

import csv
import io
import json
import os
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

from core import asset_schema as S
from core.atomicio import read_json, write_json, write_text
from core.hashing import sha1_file, sha1_json
from core.paths import ASSETS_ROOT, CATALOGO_DIR, biblioteca_root, broll_root, broll_subdir
from core.settings import load as settings
from . import manifest as assets_manifest
from . import meta as assets_meta

INDEX = "index.json"
INDEX_MD = "index.md"
INDEX_CSV = "index.csv"
_INDICE_COLUNAS = ("Nome", "Duração", "Orientação", "Tags", "Licença", "IA", "Origem", "Caminho absoluto")
VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ADOPTED_SCHEMA = "assets-adopted/1"                      # RF7: schema do registro explícito de adopt
ADOPTED_FILE = "assets-adopted.json"                     # irmão do catálogo: <catalogo>/../assets-adopted.json
PLAN_SCHEMA = "assets-catalog-migrate-plan/1"
JOURNAL_SCHEMA = "assets-catalog-journal/1"
# Campos do item de manifesto da biblioteca (assets/2) que entram no asset/1.
_ITEM_KEYS = ("type", "path", "name", "ext", "bytes", "s3_key", "license", "ai_generated", "source",
              "notes", "added", "missing", "duration_s", "width", "height", "tags", "domains", "not_for")
# Campos do índice (catalog-index/1) — os de filtro da busca + `visual` (para o find rodar lendo só o
# índice, 0 aberturas de sidecar) + `base` (fonte do path: "assets_root" = biblioteca global, "saida" = campanha).
_INDEX_KEYS = ("type", "path", "license", "ai_generated", "tags", "domains", "not_for", "missing", "base", "visual")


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
    """Fontes padrão: biblioteca global legada + raiz de saída + catálogo na raiz da biblioteca.
    A raiz global de B-roll (`Videos/broll`) NÃO entra aqui: ela é resolvida em
    `_broll_efetivo(f)` — só com as fontes padrão intactas (ou `broll` explícito em
    `sources`), para fixture em tmp nunca varrer a biblioteca real."""
    s = settings()
    return {"assets_root": ASSETS_ROOT, "saida": s.paths.raiz_saida,
            "catalogo": biblioteca_root() / CATALOGO_DIR}


def _broll_efetivo(f: dict) -> Path | None:
    """Raiz global de B-roll aplicável a `f` (fontes mescladas), ou None.

    `broll` explícito em `sources` manda (Path ou None p/ desligar). Sem a chave:
    vale quando `f` é exatamente o padrão — então `core.paths.broll_root()`
    (env/settings/home) decide; qualquer override de fonte (assets_root/saida/
    catalogo de teste) desliga o global, preservando o comportamento legado."""
    if "broll" in f:
        return Path(f["broll"]) if f.get("broll") else None
    br = broll_root()
    if br is None:
        return None
    pad = _fontes_padrao()
    try:
        if (Path(f["assets_root"]) == pad["assets_root"] and Path(f["saida"]) == pad["saida"]
                and Path(f["catalogo"]) == pad["catalogo"]):
            return br
    except (KeyError, TypeError, ValueError):
        return None
    return None


def _manifestos_globais(br: Path | None) -> list[Path]:
    """Manifestos globais `.metadata/manifests/*.json` (ordenado); [] sem broll."""
    if br is None:
        return []
    d = broll_subdir("manifests", Path(br))
    if d is None or not d.is_dir():
        return []
    return [p for p in sorted(d.glob("*.json")) if ".bak-" not in p.name]


def _escopo_global(mfile: Path, m: dict) -> str:
    """Escopo (campanha) de um manifesto global: campo `campaign` normalizado,
    senão o prefixo `<campanha>-` do nome `<campanha>-<episodio>.json`."""
    camp = str((m or {}).get("campaign") or "").strip()
    if camp:
        return camp.replace("\\", "/").strip("/")
    stem = Path(mfile).stem
    return stem.rsplit("-", 1)[0] if "-" in stem else stem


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
    # Path absoluto (original na raiz global de B-roll) é candidato único primeiro.
    cands = ([Path(raw)] if Path(raw).is_absolute() else []) + \
        ([saida / raw, assets_root / raw, biblioteca_root() / raw] if raw else [])
    for c in cands:
        if c.exists():
            return c
    # FIX1 (review final): canônico fantasma perde para qualquer cópia existente em paths[]
    # (primeira existente vence); sem paths[], o contrato atual (primeiro candidato) fica.
    for p in asset.get("paths") or []:
        rp = Path(str(p))
        alts = [rp] if rp.is_absolute() else [saida / rp, assets_root / rp, biblioteca_root() / rp]
        for c in alts:
            if c.exists():
                return c
    return cands[0] if cands else None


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


def _visual_sem_conteudo(v: dict) -> bool:
    """True quando o visual NORMALIZADO não tem nada aproveitável: `description` vazia e
    `tags`/`domains`/`not_for` vazios (normalize_visual sempre produz essas chaves)."""
    return (not str(v.get("description") or "").strip() and not v.get("tags")
            and not v.get("domains") and not v.get("not_for"))


def _merge_visual(a: dict, visual: Any, *, substituir: bool = True) -> None:
    """Bloco visual -> asset/1: normaliza, (re)define `visual` e une domains/not_for/tags (uniq).

    `substituir=False` (sidecar quando o item já tem visual): mantém o bloco do item e só une as listas.
    FIX3 (review final): visual normalizado sem conteúdo nunca substitui bloco já existente.
    P1/P8: bloco existente SEM conteúdo também não sombreia visual rico — substitui (mesmo
    princípio do merge do broll_reuse; manifesto vazio × sidecar rico é o caso David)."""
    v = S.normalize_visual(visual)
    if a.get("visual") and _visual_sem_conteudo(v):
        return
    if substituir or not a.get("visual") or _visual_sem_conteudo(a["visual"]):
        a["visual"] = v
    a["domains"] = _uniq((a.get("domains") or []) + v.get("domains", []))
    a["not_for"] = _uniq((a.get("not_for") or []) + v.get("not_for", []))
    a["tags"] = _uniq((a.get("tags") or []) + v.get("tags", []))


def _copia_license(a: dict, fonte: dict) -> None:
    """license/ai_generated de `fonte` (top-level vence `defaults`) -> `a` com setdefault.

    Presença da chave manda, não truthiness: ai_generated=False é valor válido; None/"" = ausente."""
    for k in ("license", "ai_generated"):
        if k in fonte and fonte[k] is not None and fonte[k] != "":
            a.setdefault(k, fonte[k])
            continue
        d = fonte.get("defaults")
        if isinstance(d, dict) and k in d and d[k] is not None and d[k] != "":
            a.setdefault(k, d[k])


def _le_sidecar(manifest_dir: Path | None, nome: Any) -> dict | None:
    """Sidecar legado ao lado do manifesto (`_manifest/<nome>`): leitura tolerante (ausente/ilegível -> None)."""
    if not manifest_dir or not nome:
        return None
    try:
        bruto = read_json(Path(manifest_dir) / Path(str(nome)).name)
    except (OSError, ValueError):
        return None
    return bruto if isinstance(bruto, dict) else None


def _merge_sidecar_ep(a: dict, it: dict, manifest_dir: Path | None) -> None:
    """Sidecar legado (`it["sidecar"]` em `_manifest/`) -> lacunas do asset/1: visual + defaults/source.

    Ausente/ilegível é ignorado (nunca quebra o build). O legado é video-meta/1 (chaves PT),
    normalizado via `normalize_video_meta` — que também aceita v2."""
    bruto = _le_sidecar(manifest_dir, it.get("sidecar"))
    if bruto is None:
        return
    sc = S.normalize_video_meta(bruto)
    _copia_license(a, sc)
    fonte = sc.get("source")
    if isinstance(fonte, dict) and any(fonte.values()):
        a.setdefault("source", fonte)
    if isinstance(bruto.get("visual"), dict) and bruto["visual"]:
        _merge_visual(a, sc["visual"], substituir=not it.get("visual"))


def _merge_ep(a: dict, it: dict, base: Path, saida: Path, manifest_dir: Path | None = None) -> None:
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
    for k in ("duration_s", "width", "height", "fps", "codec", "has_audio", "orientation"):
        if it.get(k) is not None:
            a.setdefault(k, it[k])
    # RF3: o manifesto pode não trazer os campos técnicos (só duration/w/h) — completa por probe
    # do arquivo (tolerante: não abre = {} = nada muda); setdefault nunca pisa no item/global.
    if file and p.is_file() and any(k not in a for k in ("fps", "codec", "has_audio", "orientation")):
        for k, v in assets_manifest.probe(p).items():
            a.setdefault(k, v)
    _copia_license(a, it)
    for k in ("title", "video_id", "credit", "frames"):
        if it.get(k):
            a.setdefault(k, it[k])
    clip = it.get("clip")
    if isinstance(clip, dict) and clip:
        a.setdefault("clip", dict(clip))
    src = it.get("source")
    if isinstance(src, dict) and src:
        a.setdefault("source", dict(src))
    elif isinstance(src, str) and src:
        a.setdefault("source", src)
    elif it.get("url"):
        a.setdefault("source", str(it["url"]))
    if it.get("visual"):
        _merge_visual(a, it["visual"])
    if isinstance(it.get("origin"), dict) and it["origin"]:
        a.setdefault("origin", dict(it["origin"]))
    if isinstance(it.get("transcript"), dict) and it["transcript"]:
        # Palavras do trecho (download-asset --with-audio): vive no asset/1 por sha1 (consumo de
        # legendas futuras); NÃO entra no índice filtrado (_INDEX_KEYS) — só o bloco completo aqui.
        a.setdefault("transcript", dict(it["transcript"]))
    if it.get("note"):
        a.setdefault("notes", str(it["note"]))
    if it.get("downloaded_at"):
        a.setdefault("added", str(it["downloaded_at"]))
    _merge_sidecar_ep(a, it, manifest_dir)


def _varrer_orfos_broll(out: dict, br: Path) -> None:
    """(c2) Órfãos da raiz global de B-roll: vídeo na raiz de `br` ainda sem entrada.

    Só a raiz (nunca `.metadata/`): original sem manifesto global entra por sha1
    marcado "sem manifesto" (path absoluto, nome, bytes, probe) — source/URL nunca
    inventados. Sha já conhecido só anexa o caminho global em paths[] e o adota
    como `arquivo` canônico (a raiz é a fonte da verdade dos originais)."""
    if not br.is_dir():
        return
    for fpath in sorted(p for p in br.iterdir()
                        if p.is_file() and p.suffix.lower() in VIDEO_EXTS):
        sha = sha1_file(fpath)
        if sha in out:
            _anexa_path(out[sha], fpath.as_posix())
            if out[sha].get("arquivo") is None:
                out[sha]["arquivo"] = fpath
            out[sha]["asset"]["missing"] = False
            continue
        a = {"id": sha, "path": fpath.as_posix(), "name": fpath.name,
             "ext": fpath.suffix.lower(), "type": "video", "missing": False,
             "bytes": fpath.stat().st_size,
             "notes": "arquivo sem manifesto de episodio (varredura da raiz global de B-roll); url/source desconhecidos"}
        for k, v in assets_manifest.probe(fpath).items():
            a.setdefault(k, v)
        out[sha] = {"asset": a, "arquivo": fpath, "used_in": [], "base": "broll",
                    "paths": [fpath.as_posix()]}


def _varrer_orfos_saida(out: dict, saida: Path, assets_pasta: str) -> None:
    """(c) Órfãos sob a saída: vídeo em qualquer ``assets/`` ainda sem entrada em ``out``.

    Baixar na mão (yt-dlp direto) nunca grava manifesto, então sem esta varredura o arquivo
    some do catálogo para sempre. O órfão entra por sha1 (path relativo à saída, nome, tipo,
    bytes e probe quando o arquivo abre) com ``notes`` marcando a falta do manifesto — o
    ``source``/URL fica ausente, nunca inventado. Sha já conhecido só preenche ``arquivo``
    e anexa ``paths`` (RF4: toda cópia física do conteúdo; o canônico não muda).
    ausente. Poda igual à dos manifestos: nada de dir oculto (``.x``) nem interno (``_x``,
    onde mora ``_manifest/``)."""
    if not saida.is_dir():
        return
    assets_l = assets_pasta.lower()
    conhecidos = {str(e["arquivo"].resolve()) for e in out.values() if e.get("arquivo")}
    for dirpath, dirnames, filenames in os.walk(saida):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and not d.startswith("_"))
        p = Path(dirpath)
        if assets_l not in [x.lower() for x in p.relative_to(saida).parts]:
            continue
        for fn in sorted(filenames):
            if Path(fn).suffix.lower() not in VIDEO_EXTS:
                continue
            fpath = p / fn
            try:
                chave = str(fpath.resolve())
            except OSError:
                chave = str(fpath)
            if chave in conhecidos:
                continue
            sha = sha1_file(fpath)
            if sha in out:
                if out[sha].get("arquivo") is None:
                    out[sha]["arquivo"] = fpath
                _anexa_path(out[sha], _rel_ou_abs(fpath, saida))
                out[sha]["asset"]["missing"] = False   # FIX1: cópia existente em disco resgata o item
                continue
            a = {"id": sha, "path": _rel_ou_abs(fpath, saida), "name": fn,
                 "ext": Path(fn).suffix.lower(), "type": "video", "missing": False,
                 "bytes": fpath.stat().st_size,
                 "notes": "arquivo sem manifesto de episodio (varredura do catalogo); url/source desconhecidos"}
            for k, v in assets_manifest.probe(fpath).items():
                a.setdefault(k, v)
            out[sha] = {"asset": a, "arquivo": fpath, "used_in": [], "base": "saida",
                        "paths": [_rel_ou_abs(fpath, saida)]}


def _canon_path(p: str) -> str:
    """Forma canônica de um `paths[]` para dedupe: absoluto resolvido em posix quando o
    caminho é absoluto; relativo normalizado (sem `.`/`..` redundante). Sem isso, a mesma
    cópia física entra duas vezes — absoluta (adopt/global) e relativa (episódio)."""
    try:
        pp = Path(str(p))
        if pp.is_absolute():
            return pp.resolve().as_posix().lower()
        return pp.as_posix().strip("/").lower()
    except (OSError, RuntimeError, ValueError):
        return str(p).replace("\\", "/").strip("/").lower()


def _anexa_path(e: dict, rel: str) -> None:
    """RF4: acumula a cópia física em `paths` (dedupe pela cópia CANÔNICA — absoluto e
    relativo da mesma cópia não duplicam; sort/dedupe final no build)."""
    if not rel:
        return
    lst = e.setdefault("paths", [])
    chave = _canon_path(str(rel))
    if all(_canon_path(str(x)) != chave for x in lst):
        lst.append(rel)


def _resolve_abs(p: Path) -> str:
    try:
        return p.resolve().as_posix()
    except OSError:
        return p.as_posix()


def _registro_adopted(catalogo: Path) -> Path:
    """Registro durável do adopt explícito (RF7): JSON irmão do catálogo
    (``<catalogo>/../assets-adopted.json``; com `sources` em tmp, fica no tmp)."""
    return Path(catalogo).parent / ADOPTED_FILE


def _le_adopted(catalogo: Path) -> dict[str, dict]:
    """Itens do registro de adopt ({sha1: item}); ausente/ilegível = {} (nunca quebra o build)."""
    p = _registro_adopted(catalogo)
    if not p.is_file():
        return {}
    try:
        bruto = read_json(p)
    except (OSError, ValueError):
        return {}
    items = bruto.get("items") if isinstance(bruto, dict) else None
    if not isinstance(items, dict):
        return {}
    return {str(k): v for k, v in items.items() if isinstance(v, dict)}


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
        return out.setdefault(sha, {"asset": {"id": sha}, "arquivo": None, "used_in": [], "base": None, "paths": []})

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
                _anexa_path(e, str(it.get("path") or ""))   # global: como já vem (it["path"])

    # (b) manifestos de episódio + restos legados sob a raiz de saída
    for mfile in (manifestos if manifestos is not None else _manifestos_episodio(saida)):
        m = S.normalize_episode_manifest(_read_json_cached(cache, mfile))
        escopo = _escopo(mfile, saida, assets_pasta)
        base = _base_arquivo(mfile)
        for sha, it in m.get("items", {}).items():
            e = _novo(str(sha))
            if e.get("base") is None:
                e["base"] = "saida"
            _merge_ep(e["asset"], it, base, saida, manifest_dir=mfile.parent)
            for ref in it.get("used_in", []):
                u = f"{escopo}:{ref}" if escopo else str(ref)
                if u not in e["used_in"]:
                    e["used_in"].append(u)
            file = str(it.get("file") or "")
            if file and (base / file).is_file():
                _anexa_path(e, _rel_ou_abs(base / file, saida))   # RF4: episódios, relativo à saída
                if e["arquivo"] is None:
                    e["arquivo"] = base / file
    # (b2) manifestos GLOBAIS de B-roll (`.metadata/manifests/<campanha>-<ep>.json`):
    # overlay sobre o legado — o original da raiz global é o canônico (path absoluto,
    # arquivo), a cópia legada fica em paths[]; used_in deduplica pelo sufixo (clip).
    br = _broll_efetivo(f)
    if br is not None:
        for mfile in _manifestos_globais(br):
            m = S.normalize_episode_manifest(_read_json_cached(cache, mfile))
            escopo = _escopo_global(mfile, m)
            for sha, it in (m.get("items") or {}).items():
                sha = str(sha)
                e = _novo(sha)
                if e.get("base") is None:
                    e["base"] = "broll"
                file = str((it or {}).get("file") or "")
                nome = Path(file).name if file else ""
                cands_g = ([br / nome, br / f"{sha[:12]}-{nome}"] if nome else [])
                gpath = next((p for p in cands_g if p.is_file()), None)
                it2 = dict(it or {})
                if gpath is not None:
                    it2["file"] = gpath.name
                _merge_ep(e["asset"], it2, br, saida)
                if escopo:
                    # Escopo do manifesto global (campo top-level `campaign`/prefixo do
                    # nome) no item: cobre item com used_in vazio; persiste no asset/1
                    # via normalize_asset (extra preservado) no próximo build.
                    e["asset"].setdefault("campaign", escopo)
                if gpath is not None:
                    a = e["asset"]
                    a["path"] = gpath.as_posix()
                    a["name"] = gpath.name
                    a["missing"] = False
                    a.setdefault("bytes", gpath.stat().st_size)
                    e["arquivo"] = gpath
                    e["base"] = "broll"
                    _anexa_path(e, gpath.as_posix())
                sufixos = {str(u).rsplit(":", 1)[-1] for u in e["used_in"]}
                for ref in (it or {}).get("used_in", []):
                    if str(ref) not in sufixos:
                        e["used_in"].append(f"{escopo}:{ref}" if escopo else str(ref))
                        sufixos.add(str(ref))
        _varrer_orfos_broll(out, br)               # (c2) órfão na raiz global entra por sha1
    _varrer_orfos_saida(out, saida, assets_pasta)        # (c) rede: download na mão também entra
    # (d) adopt explícito (RF7): registro por sha1 de arquivo FORA de assets/ — o arquivo do
    # usuário nunca é movido/copiado; o registro é a fonte. Sha novo entra como pendente
    # ("sem manifesto"); sha já vindo de manifesto só preenche lacunas (arquivo) e anexa o
    # caminho absoluto em paths[] se novo (path canônico não muda).
    for sha, rec in sorted(_le_adopted(Path(f["catalogo"])).items()):
        existia = sha in out
        e = _novo(sha)
        if e.get("base") is None:
            e["base"] = "saida"
        a = e["asset"]
        path_abs = str(rec.get("path_abs") or "")
        arq = Path(path_abs) if path_abs else None
        existe = bool(arq and arq.is_file())
        if not existia:
            if rec.get("type"):
                a.setdefault("type", str(rec["type"]))
            a.setdefault("path", path_abs)
            a.setdefault("name", str(rec.get("name") or (arq.name if arq else "")))
            a.setdefault("ext", str(rec.get("ext") or (arq.suffix.lower() if arq else "")))
            if rec.get("bytes") is not None:
                a.setdefault("bytes", rec["bytes"])
            for k in ("duration_s", "width", "height", "fps", "codec", "has_audio", "orientation"):
                if rec.get(k) is not None:
                    a.setdefault(k, rec[k])
            if rec.get("adopted_at"):
                a.setdefault("added", str(rec["adopted_at"]))
            nota = str(rec.get("note") or "")
            a.setdefault("notes", (nota + "; " if nota else "")
                         + "arquivo adotado manualmente; sem manifesto de episodio")
            a.setdefault("missing", not existe)
        else:
            # só lacunas: nunca pisa em path/notes/tipo que a fonte (a)/(b)/(c) já deu
            for k in ("type", "name", "ext"):
                if rec.get(k) and not a.get(k):
                    a[k] = str(rec[k])
            if rec.get("bytes") is not None and a.get("bytes") is None:
                a["bytes"] = rec["bytes"]
            for k in ("duration_s", "width", "height", "fps", "codec", "has_audio", "orientation"):
                if rec.get(k) is not None and a.get(k) is None:
                    a[k] = rec[k]
            if rec.get("adopted_at") and not a.get("added"):
                a["added"] = str(rec["adopted_at"])
            if not a.get("path"):
                a["path"] = path_abs
        if existe:
            if e["arquivo"] is None:
                e["arquivo"] = arq
            _anexa_path(e, path_abs)
            a["missing"] = False   # FIX1: cópia adotada existente em disco resgata o item
    for e in out.values():
        e["used_in"] = sorted(e["used_in"])
        # RF4: paths[] só tem cópia física verificada em disco nas fontes (a)-(d) —
        # nenhum bloco "completa" o canônico aqui (canônico de manifesto sem arquivo
        # presente seria caminho fantasma, não cópia física; ver decisão 3 do relatório).
        e["paths"] = sorted(set(e.get("paths") or []))
    return out


def _orientacao(a: dict) -> str:
    """Orientação do item; ausente, derivada de width/height (vertical h>w, horizontal w>h)."""
    o = str(a.get("orientation") or "").strip()
    if o:
        return o
    w, h = a.get("width"), a.get("height")
    if isinstance(w, (int, float)) and isinstance(h, (int, float)):
        if h > w:
            return "vertical"
        if w > h:
            return "horizontal"
    return ""


def _origem(a: dict) -> str:
    """URL de origem do item (RF2): bloco `source` -> page > url > link; string -> ela mesma;
    sem source mas `notes` com "sem manifesto" -> marca do órfão varrido (RF8)."""
    src = a.get("source")
    if isinstance(src, dict):
        for k in ("page", "url", "link"):
            v = src.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    elif isinstance(src, str) and src.strip():
        return src.strip()
    if "sem manifesto" in str(a.get("notes") or ""):
        return "sem manifesto"
    return ""


def _linha_indice(a: dict, assets_root: Path, saida: Path) -> list[str]:
    """Uma linha do índice humano (RF2): [Nome, Duração, Orientação, Tags, Licença, IA, Origem, Caminho absoluto].
    Valores vazios = "" (csv); o md troca "" por "—" via `_celula_md`."""
    nome = str(a.get("name") or (Path(str(a.get("path") or "")).name if a.get("path") else ""))
    paths = [p for p in (a.get("paths") or []) if isinstance(p, str) and p]
    if len(paths) > 1:
        # FIX2b (review final): formato `nome (+N cópia(s): extra1, extra2)` — N = cópias além
        # do canônico; extras = basenames distintos dos paths, diferentes do nome canônico.
        extras = sorted({Path(p).name for p in paths if Path(p).name and Path(p).name != nome})
        nome += f" (+{len(paths) - 1} cópia(s): {', '.join(extras)})" if extras else f" (+{len(paths) - 1} cópia(s))"
    dur = a.get("duration_s")
    dur_s = f"{float(dur):.1f}s" if isinstance(dur, (int, float)) and not isinstance(dur, bool) else ""
    caminho = resolve_path(a, assets_root, saida)
    abs_s = _resolve_abs(caminho) if caminho is not None else ""
    ia = a.get("ai_generated")
    return [nome, dur_s, _orientacao(a), ";".join(a.get("tags") or []),
            str(a.get("license") or ""), "sim" if ia is True else "não" if ia is False else "",
            _origem(a), abs_s]


def _celula_md(v: str) -> str:
    """Célula do markdown (RF2): vazia -> "—"; `|` -> `/`; quebras de linha -> espaço."""
    if not v:
        return "—"
    return v.replace("|", "/").replace("\r", " ").replace("\n", " ")


def _escreve_indice_humano(catalogo: Path, norm: dict, assets_root: Path, saida: Path) -> tuple[Path, Path]:
    """Escreve index.md + index.csv (RF2) a partir dos itens normalizados do build.

    Determinístico (PRD §5.2): ordena por (nome, caminho) e sem nenhum relógio — build 2x =
    bytes idênticos. Markdown escapa `|` por `/`; CSV via módulo csv, sem escape manual."""
    linhas = sorted((_linha_indice(a, assets_root, saida) for a in (norm[s] for s in sorted(norm))),
                    key=lambda r: (r[0], r[7], r[6]))
    md = catalogo / INDEX_MD
    cab_md = "| " + " | ".join(_INDICE_COLUNAS) + " |"
    sep_md = "|" + "---|" * len(_INDICE_COLUNAS)
    corpo_md = "\n".join("| " + " | ".join(_celula_md(c) for c in r) + " |" for r in linhas)
    texto_md = "# Biblioteca de assets\n\n" + cab_md + "\n" + sep_md + ("\n" + corpo_md if corpo_md else "") + "\n"
    write_text(md, texto_md)
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(_INDICE_COLUNAS)
    w.writerows(linhas)
    cv = catalogo / INDEX_CSV
    write_text(cv, buf.getvalue())
    return md, cv


def build(sources: dict | None = None) -> dict:
    """Varre as fontes e (re)gera o catálogo: um JSON por sha1 + index.json. Nunca apaga nada.

    ``sources``: None = fontes padrão (ver ``_fontes_padrao``); dict opcional com
    ``"assets_root"``/``"saida"``/``"catalogo"`` (usado pelos testes em tmp).
    -> {"catalogo": Path, "index": Path, "itens": int, "fontes": int,
        "index_md": Path, "index_csv": Path}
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
    manifestos_globais = _manifestos_globais(_broll_efetivo(f))
    for mfile in manifestos_globais:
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
        # RF4: todas as cópias físicas do conteúdo (paths[] ordenado/sem repetição + names[] =
        # basename de cada path — spec-mãe §5.1 manda paths[]/names[]; o brief T2 só cita paths,
        # decisão registrada no task-2-report).
        # `normalize_asset` já preserva as chaves extras — o `path` canônico não muda.
        a["paths"] = sorted(set(fontes[sha].get("paths") or []))
        a["names"] = sorted({Path(p).name for p in a["paths"] if Path(p).name})
        norm[sha] = a
        _write_json_sorted(catalogo / sha[:2] / f"{sha}.json", a)

    itens = {sha: {k: norm[sha].get(k) for k in _INDEX_KEYS} for sha in sorted(norm)}
    for sha, e in fontes.items():
        itens[sha]["base"] = e.get("base") or "assets_root"
    index = S.normalize_catalog_index({"schema": S.SCHEMA_CATALOG_INDEX,
                                       "updated": max(updates) if updates else "", "items": itens})
    _write_json_sorted(catalogo / INDEX, index)
    index_md, index_csv = _escreve_indice_humano(catalogo, norm, assets_root, saida)   # RF2
    return {"catalogo": catalogo, "index": catalogo / INDEX, "itens": len(norm),
            "fontes": 1 + len(manifestos) + len(manifestos_globais), "index_md": index_md, "index_csv": index_csv}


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
    imagem com visual válido mas sem ``domains``, ou item com "sem manifesto" nas notes (órfão
    varrido/adotado — RF8: pendente nomeado, não erro) — só lista, não derruba o exit.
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

    # 4) RF8: órfão varrido/adotado ("sem manifesto" nas notes) é pendente nomeado, não erro nem
    # invisível — seção própria no CLI, sem contar como ERRO de órfão/ausência. Entrada apontando
    # para arquivo inexistente continua ERRO no passo 2.
    for sha in sorted(entradas):
        a = entradas[sha]
        if "sem manifesto" in str(a.get("notes") or ""):
            problemas.append(f"PENDENTE sem manifesto: {a.get('path')} (sha1 {sha[:12]}; sem manifesto de episódio)")
    return problemas


def resumo_episodios(sources: dict | None = None) -> list[dict]:
    """P8: observabilidade por manifesto de episódio — total, ricos (`visual_erros` vazio),
    % ricos, pendentes/magros e DIVERGÊNCIAS manifesto-magro × catálogo-rico (item magro no
    manifesto mas com visual válido já mesclado no catálogo via sidecar/fonte — o caso David).
    -> [{episode, manifesto, total, ricos, pct_ricos, magros, divergencias}]. Só leitura."""
    from . import describe as _desc
    f = _fontes_padrao() | (sources or {})
    saida, catalogo = Path(f["saida"]), Path(f["catalogo"])
    # "Catálogo-rico" = visual persistido no catálogo (entradas asset/1 em disco): NÃO
    # re-coleta as fontes — o assets-check mantém o gate de 0 aberturas de sidecar (G3).
    cat_visual: dict[str, dict] = {}
    if catalogo.is_dir():
        cat_visual = {str(sha): (a.get("visual") or {}) for sha, a in _le_catalogo(catalogo).items()}
    out: list[dict] = []
    for mfile in _manifestos_episodio(saida):
        try:
            m = S.normalize_episode_manifest(read_json(mfile))
        except (OSError, ValueError):
            continue
        itens = m.get("items") or {}
        ricos = magros = diverg = 0
        for sha, it in itens.items():
            if it.get("visual") and not _desc.visual_erros(it["visual"]):
                ricos += 1
                continue
            magros += 1
            cvis = cat_visual.get(str(sha)) or {}
            if cvis and not _desc.visual_erros(cvis):
                diverg += 1
        total = len(itens)
        out.append({"episode": str(m.get("episode") or mfile.parent.parent.name),
                    "manifesto": mfile.as_posix(), "total": total, "ricos": ricos,
                    "pct_ricos": round(100.0 * ricos / total, 1) if total else 0.0,
                    "magros": magros, "divergencias": diverg})
    # Manifestos GLOBAIS sem par legado (campanha/episódio só no global): mesma
    # observabilidade; com par legado, a linha legada já cobre o episódio.
    s = settings()
    assets_pasta = s.paths.pastas.get("assets", "assets")
    chaves_legadas = set()
    for r in out:
        try:
            esc = _escopo(Path(r["manifesto"]), saida, assets_pasta)
        except ValueError:
            esc = ""
        chaves_legadas.add((esc.rsplit("/", 1)[-1], r["episode"]))
    for mfile in _manifestos_globais(_broll_efetivo(f)):
        try:
            m = S.normalize_episode_manifest(read_json(mfile))
        except (OSError, ValueError):
            continue
        escopo = _escopo_global(mfile, m)
        ep = str(m.get("episode") or mfile.stem.rsplit("-", 1)[-1])
        if (escopo.rsplit("/", 1)[-1], ep) in chaves_legadas:
            continue
        itens = m.get("items") or {}
        ricos = magros = diverg = 0
        for sha, it in itens.items():
            if it.get("visual") and not _desc.visual_erros(it["visual"]):
                ricos += 1
                continue
            magros += 1
            cvis = cat_visual.get(str(sha)) or {}
            if cvis and not _desc.visual_erros(cvis):
                diverg += 1
        total = len(itens)
        out.append({"episode": ep, "manifesto": mfile.as_posix(), "total": total,
                    "ricos": ricos, "pct_ricos": round(100.0 * ricos / total, 1) if total else 0.0,
                    "magros": magros, "divergencias": diverg})
    out.sort(key=lambda r: r["manifesto"])
    return out


def _updated_fontes(assets_root: Path, saida: Path, br: Path | None = None) -> list[str]:
    """Campos `updated`/`atualizado` das fontes (manifesto global + manifestos de
    episódio legados e globais de `.metadata/manifests/`), em ordem."""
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
    for mfile in _manifestos_episodio(saida) + _manifestos_globais(br):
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
    updates = _updated_fontes(assets_root, saida, _broll_efetivo(f))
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
    # Raiz global de B-roll: o vídeo mora em `Videos/broll/<sha12>-<nome>` e o
    # manifesto dono está em `.metadata/manifests/` — casa por `file` ou `<sha12>-<file>`.
    br = broll_root()
    if br is not None and video.parent == br:
        for mf in _manifestos_globais(br):
            for sha, it in episode_manifest(mf).get("items", {}).items():
                fitem = str(it.get("file") or "")
                if fitem == video.name or video.name == f"{str(sha)[:12]}-{Path(fitem).name}":
                    return it
    return None


def _chaves_fontes_manifestos(f: dict) -> set[str] | None:
    """Sha1s declarados nos manifestos-fonte (global assets/2, episódios, globais de
    B-roll) + registro de adopt; None se algum manifesto for ilegível (divergência
    presumida). Subconjunto barato das chaves de `_coletar` — sem varrer órfãos,
    sem hashear/probar arquivo — usado pela projeção para detectar manifesto
    editado depois do build (item novo fora do índice)."""
    assets_root, saida, catalogo = Path(f["assets_root"]), Path(f["saida"]), Path(f["catalogo"])
    chaves: set[str] = set()
    try:
        chaves |= {str(k) for k in assets_manifest.load(assets_root)}
        for mfile in _manifestos_episodio(saida) + _manifestos_globais(_broll_efetivo(f)):
            m = S.normalize_episode_manifest(read_json(mfile))
            chaves |= {str(k) for k in (m.get("items") or {})}
        chaves |= {str(k) for k in _le_adopted(catalogo)}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return chaves


def _campanha_global_por_sha(f: dict) -> dict[str, str]:
    """{sha1: escopo} dos manifestos globais ativos de B-roll (campo top-level
    `campaign` via `_escopo_global`). asset/1 antigo pode não ter `campaign` no
    item (build anterior a esse campo) — a projeção relê dos manifestos ativos."""
    out: dict[str, str] = {}
    br = _broll_efetivo(f)
    if br is None:
        return out
    for mfile in _manifestos_globais(br):
        try:
            m = S.normalize_episode_manifest(read_json(mfile))
        except (OSError, ValueError):
            continue
        escopo = _escopo_global(mfile, m)
        if not escopo:
            continue
        for sha in (m.get("items") or {}):
            out.setdefault(str(sha), escopo)
    return out


def _campanha_bate(escopo: Any, seg: str) -> bool:
    """Escopo de campanha bate com o filtro: igual ao escopo inteiro, ao seu último
    segmento (alias, ex.: `jake-paul`) ou ao último segmento do filtro (path relativo)."""
    e = str(escopo or "").replace("\\", "/").strip("/").lower()
    s = str(seg or "").replace("\\", "/").strip("/").lower()
    if not e or not s:
        return False
    return e == s or e.rsplit("/", 1)[-1] == s or e == s.rsplit("/", 1)[-1]


def projection(sources: dict | None = None) -> list[dict]:
    """Projeção em memória dos VÍDEOS do catálogo para consumo externo (RF1/RF2 do PRD broll-biblioteca;
    Q1 = só em memória, sem tocar o schema persistido).

    Fonte preferida: os `asset/1` em disco (`_le_catalogo`), que já persistem `duration_s`/`visual`
    — o `index.json` NÃO tem `duration_s` (P5), então a projeção enriquece em memória a partir deles,
    sem mudar o índice gravado. O disco só é servido com índice presente e fresco (regra de
    `load_index`: `updated` do índice >= o de toda fonte) e sem divergência de chaves dos manifestos
    frente ao índice; stale/divergente cai para coleta das fontes em memória (`_coletar`), nunca
    para disco cego. Com índice presente, só chaves do índice são servidas (asset/1 órfão fora do
    índice não entra na projeção).
    Item: `{sha1, nome, caminho(Path), path, duration_s, names, paths, title, orientation, width, height, license,
    ai_generated, visual, tags, domains, not_for, notes, base, origem, campaign, used_in}` com `origem="biblioteca"` para base `assets_root` (global) e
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
                "names": [str(n) for n in (a.get("names") or [])],
                "paths": [str(p) for p in (a.get("paths") or [])],
                "title": str(a.get("title") or ""), "orientation": _orientacao(a),
                "width": a.get("width"), "height": a.get("height"),
                "license": a.get("license"), "ai_generated": a.get("ai_generated"),
                "visual": S.normalize_visual(a.get("visual")) if a.get("visual") else {},
                "tags": list(a.get("tags") or []), "domains": list(a.get("domains") or []),
                "not_for": list(a.get("not_for") or []), "notes": str(a.get("notes") or ""),
                "base": b, "origem": "biblioteca" if b in ("assets_root", "broll") else "catalogo",
                "campaign": str(a.get("campaign") or ""),
                "used_in": [str(u) for u in (a.get("used_in") or [])]}

    indice = load_index(f)                     # None = ausente/inválido/stale (regra de load_index)
    entradas = _le_catalogo(catalogo) if catalogo.is_dir() else {}
    if entradas and indice is not None:
        chaves_indice = {str(k) for k in (indice.get("items") or {})}
        chaves_fontes = _chaves_fontes_manifestos(f)
        if chaves_indice and chaves_fontes is not None and chaves_fontes <= chaves_indice:
            camp_global = _campanha_global_por_sha(f)
            out = []
            for sha in sorted(chaves_indice):          # índice presente manda nas chaves
                a0 = entradas.get(sha)
                if a0 is None:
                    continue
                a = dict(a0)
                if not a.get("campaign") and camp_global.get(sha):
                    a["campaign"] = camp_global[sha]   # asset/1 antigo sem o campo (só used_in)
                it = _monta(sha, a, resolve_path(a, assets_root, saida), None)
                if it:
                    out.append(it)
            return out
    out = []
    for sha, e in sorted(_coletar(f).items()):
        a = dict(e["asset"])   # em memória, paths[]/names[] moram no envelope de _coletar
        a["paths"] = list(e.get("paths") or [])
        if not a.get("used_in"):
            a["used_in"] = list(e.get("used_in") or [])
        if not a.get("names"):
            a["names"] = sorted({Path(p).name for p in a["paths"] if Path(p).name})
        it = _monta(sha, a, e.get("arquivo"), e.get("base"))
        if it:
            out.append(it)
    return out


def _norm(txt: Any) -> str:
    """Minúsculas sem acento (NFKD) — busca PT ("nocaute") casa com "câmera"/"ringue" sem acento."""
    s = unicodedata.normalize("NFKD", str(txt or "").lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _termos_busca(termos: Any) -> list[str]:
    bruto: list[str] = []
    if isinstance(termos, str):
        bruto = [t for t in re.split(r"[\s,]+", termos) if t]
    else:
        for t in termos or []:
            bruto += [x for x in re.split(r"[\s,]+", str(t)) if x]
    out: list[str] = []
    for t in bruto:
        n = _norm(t)
        if n and n not in out:
            out.append(n)
    return out


def _nome_item(it: dict) -> str:
    return str(it.get("name") or it.get("nome") or "")


def _caminho_item(it: dict) -> str:
    cam = it.get("caminho")
    if cam is not None:
        return cam.as_posix() if isinstance(cam, Path) else str(cam)
    return str(it.get("path") or "")


def buscar_videos(itens: list[dict], termos: Any, dominio: str = "", caminho_contem: str = "",
                  folder: str = "", limit: int = 0) -> list[tuple[int, dict]]:
    """Busca de vídeo sobre itens da projeção (ou dicts com name/path/title/tags/visual) — RF5.

    Campos: `name`/`nome`, `names`, `path`/`paths`/`caminho`, `title`, `notes`, `tags` (item e `visual`) e
    `visual.description`, normalizados sem acento. Score determinístico por termo: nome/path
    pesam 3, tags 2, resto (title/notes/description) 1; desempate por nome. Só score > 0 entra.
    Filtros: `dominio` via `S.domain_ok` (''/'general' = sem filtro); `folder` = prefixo do path;
    `caminho_contem` (uso do `--campaign`): item global (`base == "broll"` ou com `campaign`)
    filtra pelo escopo — campo `campaign` da projeção (derivado do top-level `campaign` do
    manifesto global) e/ou prefixo-escopo do `used_in` (`<escopo>:<ref>`), casando alias ou path
    relativo (ver `_campanha_bate`) — nunca pelo path, que na raiz global não tem segmento de
    campanha; item legado mantém segmento exato do path/caminho (.../<apelido>/...).
    -> [(score, item)] melhores primeiro (`limit` > 0 corta).
    """
    qs = _termos_busca(termos)
    if not qs:
        return []
    dom = str(dominio or "").strip().lower()
    seg = str(caminho_contem or "").strip().lower()
    fol = str(folder or "").replace("\\", "/").strip("/").lower()
    out: list[tuple[int, dict]] = []
    for it in itens or []:
        if not isinstance(it, dict):
            continue
        path_s = str(it.get("path") or "")
        cam_s = _caminho_item(it)
        if fol:
            alvo = (path_s or cam_s).replace("\\", "/").lower()
            if alvo != fol and not alvo.startswith(fol + "/"):
                continue
        if seg:
            if str(it.get("base") or "") == "broll" or it.get("campaign"):
                # Global: escopo campaign/used_in, não o path (sem segmento de campanha na raiz).
                escopos = [str(it.get("campaign") or "")]
                for u in it.get("used_in") or []:
                    u = str(u)
                    escopos.append(u.split(":", 1)[0] if ":" in u else "")
                if not any(_campanha_bate(e, seg) for e in escopos):
                    continue
            else:
                # Legado: segmento exato do path relativo ou do caminho absoluto (.../jake-paul/...)
                partes = {p.lower() for p in re.split(r"[/\\]+", path_s) if p} | {p.lower() for p in re.split(r"[/\\]+", cam_s) if p}
                if seg not in partes:
                    continue
        if dom and dom != "general" and not S.domain_ok(it, dom):
            continue
        v = it.get("visual") if isinstance(it.get("visual"), dict) else {}
        # FIX2a (review final): aliases entram no corpus — names[]/paths[] de todas as cópias.
        aliases = _norm(" ".join([str(n) for n in (it.get("names") or [])]
                                 + [str(p) for p in (it.get("paths") or [])]))
        nome_path = _norm(f"{_nome_item(it)} {path_s} {cam_s} {aliases}")
        tags_txt = _norm(" ".join([str(t) for t in (it.get("tags") or [])] + [str(t) for t in (v.get("tags") or [])]))
        resto = _norm(" ".join([str(it.get("title") or ""), str(it.get("notes") or ""), str(v.get("description") or "")]))
        score = 0
        for t in qs:
            if t in nome_path:
                score += 3
            if t in tags_txt:
                score += 2
            if t in resto:
                score += 1
        if score > 0:
            out.append((score, it))
    out.sort(key=lambda x: (-x[0], _norm(_nome_item(x[1])), str(x[1].get("path") or _caminho_item(x[1])).lower()))
    return out[:limit] if limit and limit > 0 else out


def _item_busca_de(asset: dict, arquivo: Path, sha: str, paths: list | None = None) -> dict:
    """Item no formato da projeção a partir do asset completo de `_coletar` (fonte do stage).
    FIX2a: `names`/`paths` de todas as cópias entram no item (corpus da busca do stage)."""
    nome = str(asset.get("name") or arquivo.name)
    caminhos = [str(p) for p in (paths if paths is not None else (asset.get("paths") or []))]
    nomes = sorted({str(n) for n in (asset.get("names") or []) if n}
                   | {Path(p).name for p in caminhos if Path(p).name} | {nome})
    return {"sha1": sha, "nome": nome, "name": nome, "caminho": arquivo,
            "path": str(asset.get("path") or ""), "names": nomes, "paths": caminhos,
            "title": str(asset.get("title") or ""),
            "notes": str(asset.get("notes") or ""), "duration_s": asset.get("duration_s"),
            "orientation": _orientacao(asset), "width": asset.get("width"), "height": asset.get("height"),
            "license": asset.get("license"), "ai_generated": asset.get("ai_generated"),
            "visual": asset.get("visual") if isinstance(asset.get("visual"), dict) else {},
            "tags": list(asset.get("tags") or []), "domains": list(asset.get("domains") or []),
            "not_for": list(asset.get("not_for") or [])}


def _folha_de(asset: dict, arquivo: Path, saida: Path) -> Path | None:
    """Folha de quadros `<arquivo>.frames.jpg` do vídeo: nome em `frames` do item quando houver,
    senão o nome padrão; procurada nas convenções atuais (layout `broll/`: ao lado do manifesto
    em `<ep>/_manifest/`; legado: `<dir-do-vídeo>/_manifest/`; ao lado do vídeo)."""
    try:
        man = settings().naming.clipes.get("manifesto", "_manifest")
    except Exception:
        man = "_manifest"
    frames = str(asset.get("frames") or "")
    cands: list[Path] = []
    if frames:
        fp = Path(frames)
        if fp.is_absolute():
            cands.append(fp)
        else:
            cands += [saida / fp, arquivo.parent / fp,
                      arquivo.parent.parent / man / fp.name, arquivo.parent / man / fp.name]
    nomes = ([Path(frames).name] if frames else []) + [f"{arquivo.name}.frames.jpg"]
    for nome in nomes:
        cands += [arquivo.parent.parent / man / nome, arquivo.parent / man / nome, arquivo.parent / nome]
    # Folha global: `.metadata/frames/` ao lado da raiz (arquivo na raiz) e na raiz configurada.
    frames_dirs: list[Path] = [arquivo.parent / ".metadata" / "frames"]
    br = broll_root()
    if br is not None:
        frames_dirs.append(br / ".metadata" / "frames")
    for fd in frames_dirs:
        for nome in nomes:
            cands.append(fd / nome)
    vistos: set[Path] = set()
    for c in cands:
        if c in vistos:
            continue
        vistos.add(c)
        if c.is_file():
            return c
    return None


def stage(to, sha: str | None = None, query: str | None = None, sources: dict | None = None) -> dict:
    """RF6: copia o asset do catálogo para a pasta de projeto do editor (nunca move, nunca
    sobrescreve): mp4 + folha `<arquivo>.frames.jpg` (quando houver) + sidecar
    `<stem>.clippia.json` com a proveniência. Resolução por `--sha` (prefixo hex >= 8 único)
    ou `--query` (mesma busca do RF5; empate no topo -> SystemExit pedindo --sha).
    -> {"sha1", "asset_id", "arquivo"/"destino", "folha", "sidecar", "copiados"}.
    """
    if bool(sha) == bool(query):
        raise SystemExit("assets-stage: informe exatamente um de --sha ou --query")
    f = _fontes_padrao() | (sources or {})
    saida = Path(f["saida"])
    fontes = _coletar(f)                       # catálogo completo: asset por sha é a fonte da verdade
    if sha:
        prefixo = str(sha).strip().lower()
        if len(prefixo) < 8 or any(c not in "0123456789abcdef" for c in prefixo):
            raise SystemExit(f"--sha precisa ser prefixo hex de >=8 chars: {sha!r}")
        cands = sorted(s for s in fontes if s.startswith(prefixo))
        if not cands:
            raise SystemExit(f"--sha {prefixo} não encontrado no catálogo ({len(fontes)} itens); nada copiado")
        if len(cands) > 1:
            lista = "\n  ".join(f"{c[:12]}  {_nome_item(fontes[c]['asset'])}" for c in cands)
            raise SystemExit(f"--sha {prefixo} ambíguo ({len(cands)} candidatos); use um prefixo maior:\n  {lista}")
        escolhido = cands[0]
    else:
        itens = [_item_busca_de(S.normalize_asset(e["asset"]), e["arquivo"], s, paths=e.get("paths"))
                 for s, e in sorted(fontes.items()) if e.get("arquivo") is not None and e["arquivo"].is_file()]
        res = buscar_videos(itens, str(query))
        if not res:
            raise SystemExit(f"--query {query!r} sem resultados no catálogo; nada copiado")
        if len(res) > 1 and res[0][0] == res[1][0]:
            tops = [(sc, it) for sc, it in res if sc == res[0][0]]
            lista = "\n  ".join(f"{it['sha1'][:12]}  {_nome_item(it)}" for _sc, it in tops)
            raise SystemExit(f"--query {query!r} empatada no topo (score {res[0][0]}); "
                             f"use --sha:\n  {lista}")
        escolhido = str(res[0][1]["sha1"])
    e = fontes[escolhido]
    asset = S.normalize_asset(e["asset"])
    arq = e.get("arquivo")
    if arq is None or not Path(arq).is_file():
        raise SystemExit(f"asset {escolhido[:12]} sem arquivo para copiar ({asset.get('path')}); nada copiado")
    arq = Path(arq)
    nome = str(asset.get("name") or arq.name)
    folha_src = _folha_de(asset, arq, saida)
    dest = Path(to)
    if dest.exists() and not dest.is_dir():
        raise SystemExit(f"--to precisa ser uma pasta (existe como arquivo): {dest}; nada copiado")
    mp4_dest = dest / nome
    folha_dest = dest / folha_src.name if folha_src else None
    sidecar_dest = dest / f"{Path(nome).stem}.clippia.json"
    saidas = [mp4_dest] + ([folha_dest] if folha_dest else []) + [sidecar_dest]
    ocupados = [p.as_posix() for p in saidas if p.exists()]
    if ocupados:
        raise SystemExit("assets-stage não sobrescreve; destino já existe: "
                         + ", ".join(ocupados) + "; nada copiado")
    dest.mkdir(parents=True, exist_ok=True)
    copiados: list[Path] = [mp4_dest]
    shutil.copy2(arq, mp4_dest)
    if folha_src and folha_dest:
        shutil.copy2(folha_src, folha_dest)
        copiados.append(folha_dest)
    notes = str(asset.get("notes") or "")
    sidecar = {"arquivo": nome, "sha1": escolhido, "asset_id": f"asset:{escolhido[:12]}",
               "origem_absoluto": _resolve_abs(arq), "source": asset.get("source"),
               "clip": asset.get("clip"), "license": asset.get("license"),
               "ai_generated": asset.get("ai_generated"), "title": asset.get("title"),
               "credit": asset.get("credit"),
               "manifesto": "sem manifesto (órfão varrido pelo build)" if "sem manifesto" in notes
               else "manifesto de episodio"}
    # P6: visual mesclado do asset entra no sidecar do stage (aditivo; item sem visual
    # continua com o formato atual, byte a byte).
    _vis = S.normalize_visual(asset.get("visual") or {})
    if not _visual_sem_conteudo(_vis):
        sidecar["visual"] = _vis
    _write_json_sorted(sidecar_dest, sidecar)          # sort_keys, UTF-8, escrita atômica
    copiados.append(sidecar_dest)
    return {"sha1": escolhido, "asset_id": sidecar["asset_id"], "arquivo": mp4_dest.as_posix(),
            "destino": mp4_dest.as_posix(), "folha": folha_dest.as_posix() if folha_dest else None,
            "sidecar": sidecar_dest.as_posix(), "copiados": [p.as_posix() for p in copiados]}


def adopt(arquivo, note: str = "", sources: dict | None = None) -> dict:
    """RF7: registro explícito por sha1 de arquivo FORA de qualquer `assets/` (sem varredura
    ampla nova). Não move o arquivo do usuário: com a raiz global de B-roll ativa, vídeo é
    COPIADO p/ `<broll>/<sha12>-<nome>` (hash verificado) e o registro aponta p/ lá; sem ela
    (ou imagem), só grava o registro durável
    `<catalogo>/../assets-adopted.json` (schema assets-adopted/1) com probe; o build lê o
    registro como fonte (d) de `_coletar`. Re-adopt do mesmo sha atualiza note/probe e
    MANTÉM o `adopted_at` original (builds seguem byte-idênticos).
    -> {"sha1", "asset_id", "path_abs", "registro", "item"}.
    """
    p = Path(arquivo)
    if not p.is_file():
        raise SystemExit(f"arquivo não encontrado para adopt: {p}")
    ext = p.suffix.lower()
    if ext in VIDEO_EXTS:
        typ = "video"
    elif ext in IMAGE_EXTS:
        typ = "image"
    else:
        raise SystemExit(f"extensão não suportada para adopt: {ext or '(sem extensão)'} ({p}); "
                         f"aceito vídeo ({', '.join(sorted(VIDEO_EXTS))}) "
                         f"ou imagem ({', '.join(sorted(IMAGE_EXTS))})")
    sha = sha1_file(p)
    probe = assets_manifest.probe(p)
    f = _fontes_padrao() | (sources or {})
    catalogo = Path(f["catalogo"])
    # Vídeo adotado com a raiz global ativa: o registro aponta p/ a cópia na raiz
    # (`<sha12>-<nome>`, hash verificado) — o arquivo externo NUNCA é movido/apagado.
    # Sem broll efetivo (fontes de teste) ou p/ imagem: comportamento RF7 (só registra).
    destino = p
    br = _broll_efetivo(f)
    if typ == "video" and br is not None:
        cand = Path(br) / f"{sha[:12]}-{p.name}"
        if cand.is_file() and sha1_file(cand) == sha:
            destino = cand
        elif not cand.is_file() and p.resolve() != cand.resolve():
            Path(br).mkdir(parents=True, exist_ok=True)
            tmp = cand.with_name(cand.name + ".tmp-adopt")
            shutil.copy2(p, tmp)
            if sha1_file(tmp) != sha:
                tmp.unlink(missing_ok=True)
                raise SystemExit(f"adopt: hash da cópia na raiz global não bate ({cand}); nada registrado")
            tmp.rename(cand)
            destino = cand
    items = _le_adopted(catalogo)
    anterior = items.get(sha) or {}
    item = {"path_abs": _resolve_abs(destino), "name": destino.name, "ext": ext, "type": typ,
            "bytes": p.stat().st_size,
            "duration_s": probe.get("duration_s"), "width": probe.get("width"),
            "height": probe.get("height"), "fps": probe.get("fps"), "codec": probe.get("codec"),
            "has_audio": probe.get("has_audio"), "orientation": probe.get("orientation"),
            "note": str(note or ""),
            "adopted_at": anterior.get("adopted_at") or datetime.now().isoformat(timespec="seconds")}
    items[sha] = item
    reg = _registro_adopted(catalogo)
    _write_json_sorted(reg, {"schema": ADOPTED_SCHEMA, "items": dict(sorted(items.items()))})
    return {"sha1": sha, "asset_id": f"asset:{sha[:12]}", "path_abs": item["path_abs"],
            "caminho": item["path_abs"], "registro": reg.as_posix(), "item": item}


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
    # B-roll global ativo: export escreve SÓ o manifesto global (`.metadata/manifests/`),
    # mesclando legado+global via load_episode_manifest; episódios = união dos dois lados.
    from core.paths import broll_para_campanha as _br_para
    br = _br_para(c.root)
    if br is not None:
        from core.cliplayout import (global_episode_manifest_path, legacy_episode_manifest_path,
                                     load_episode_manifest)
        pref_cache = c.root.name + "-"
        eps: set[str] = set()
        if assets_dir.is_dir():
            for ep_dir in assets_dir.iterdir():
                if ep_dir.is_dir() and (ep_dir / man / "manifesto.json").is_file():
                    eps.add(ep_dir.name)
        for mf in _manifestos_globais(br):
            if mf.stem.startswith(pref_cache):
                try:
                    m_ep = str(S.normalize_episode_manifest(read_json(mf)).get("episode") or "")
                except (OSError, ValueError):
                    m_ep = ""
                eps.add(m_ep or mf.stem[len(pref_cache):])
        ts_g: str | None = None
        entries_g: list[dict] = []
        camp_nome = c.root.name
        for ep in sorted(eps):
            mf_g = global_episode_manifest_path(c.root, ep, br)
            mf_l = legacy_episode_manifest_path(c.root, ep)
            if mf_g is None or not (mf_g.is_file() or mf_l.is_file()):
                continue
            if journal:
                ts_g = ts_g or _ts()
                entries_g += snapshot_arquivos([mf_g], catalogo, ts_g,
                                                [(catalogo, "catalogo"), (raiz, "saida"), (br, "broll")])
            merged = load_episode_manifest(c.root, ep)
            items_g: dict = {}
            for sha, it in (merged.get("items") or {}).items():
                novo_it = dict(it or {})
                a = entradas.get(str(sha))
                if a:
                    refs = []
                    for u in a.get("used_in", []):
                        u = str(u)
                        prefixo = u.split(":", 1)[0] if ":" in u else ""
                        if not prefixo or prefixo.split("/")[-1] == camp_nome:
                            refs.append(u.split(":", 1)[1] if ":" in u else u)
                    if refs:
                        novo_it["used_in"] = sorted(set(refs))
                    for k in ("duration_s", "width", "height"):
                        if a.get(k) is not None:
                            novo_it[k] = a[k]
                items_g[str(sha)] = novo_it
            novo_m = S.normalize_episode_manifest(
                {"schema": S.EPISODE_ASSETS, "episode": ep, "campaign": camp_rel, "items": items_g})
            save_episode_manifest(c.root, ep, novo_m)
            out["episodios"][ep] = len(items_g)
        if journal and entries_g:
            for e in entries_g:
                arq = Path(e["arquivo"])
                if arq.is_file():
                    e["sha1_depois"] = sha1_file(arq)
            out["journal"] = write_journal(catalogo, ts_g, "export", None, entries_g).as_posix()
        return out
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
    writes = ([catalogo / h[:2] / f"{h}.json" for h in fontes] +
              [catalogo / INDEX, catalogo / INDEX_MD, catalogo / INDEX_CSV])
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
