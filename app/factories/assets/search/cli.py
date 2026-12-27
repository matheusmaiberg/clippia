"""`clippia asset search`: biblioteca local + provedores externos (clip.cafe) por conceito.

Duas seções, sem misturar scores de mundos diferentes: `library` = `assets-find --video`
atual; `external` = candidatos do provedor (denylist filtrada com backfill, cache
`candidate.json` p/ o download). Erro externo vira `external_error` nomeado e nunca
derruba a seção library (library-first).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core.paths import broll_subdir
from . import clipcafe as clipcafe_mod
from .candidates import Candidate

PROVIDERS = ("clipcafe",)
SCOPES = ("visual", "dialog", "both")


def _preview_root(br_root: Path | None) -> Path | None:
    """Mesma fonte do preview/download (`search.preview._root`); sem broll, None (sem denylist/cache)."""
    try:
        from . import preview as _sp
        return _sp._root(br_root)
    except Exception:
        return None


def _excluidos(root: Path | None) -> tuple[set[str], list[str]]:
    """Ids namespaced (`clipcafe:<id>`) com veredito excluido vigente.

    Ultima linha vence (mesma regra de preview.buscar/listar): uma linha
    `pendente`/`aprovado` posterior reabilita o candidato. Linha corrompida
    NAO e ignorada em silencio: volta em `avisos` p/ o relatorio."""
    if root is None:
        return set(), []
    idx = root / "index.jsonl"
    if not idx.is_file():
        return set(), []
    vigente: dict[str, str] = {}
    avisos: list[str] = []
    for n, linha in enumerate(idx.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not linha.strip():
            continue
        try:
            e = json.loads(linha)
        except Exception as ex:
            avisos.append(f"index.jsonl:{n} ilegivel ({ex}); linha ignorada")
            continue
        vid = str(e.get("video_id") or "")
        if not vid:
            continue
        vigente[vid] = str(e.get("veredito") or "")
    out = {vid for vid, verd in vigente.items() if verd == "excluido" and ":" in vid}
    return out, avisos


def _gravar_candidate(root: Path | None, cand: Candidate) -> bool:
    """Cache `candidate.json` (atomico). Retorna False se nao gravou (aviso nomeado no relatorio)."""
    if root is None:
        return False
    pasta = root / f"{cand.provider}-{cand.id}"
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        tmp = pasta / "candidate.json.tmp"
        tmp.write_text(json.dumps(cand.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(pasta / "candidate.json")
        return True
    except Exception:
        return False


def buscar(a, client=None, br_root: Path | None = None) -> dict:
    """Núcleo de `asset search` (testável sem rede/biblioteca)."""
    query = " ".join(getattr(a, "q", []) or []).strip()
    if not query:
        raise SystemExit("asset search: informe a descricao (ex.: \"man walking away in the rain\")")
    scope = getattr(a, "scope", "visual") or "visual"
    if scope not in SCOPES:
        raise SystemExit(f"--scope invalido: {scope!r} (use visual|dialog|both)")
    provider = getattr(a, "provider", "all") or "all"
    if provider not in ("all",) + PROVIDERS:
        raise SystemExit(f"--provider invalido: {provider!r} (use clipcafe|all)")
    if getattr(a, "external_only", False) and getattr(a, "library_only", False):
        raise SystemExit("asset-search: --external-only e --library-only nao combinam (escolha um)")
    raw_limit = getattr(a, "limit", 8)
    try:
        limit = int(raw_limit)
    except Exception:
        raise SystemExit(f"--limit invalido: {raw_limit!r} (use um inteiro entre 1 e 90)")
    if limit < 1 or limit > 90:
        raise SystemExit(f"--limit fora da faixa: {limit} (use entre 1 e 90)")

    library: list[dict] = []
    if not getattr(a, "external_only", False):
        from .. import catalog as assets_catalog
        from .. import meta as assets_meta
        from ..cli import _dominio_ativo
        dom = _dominio_ativo(a)
        termos = assets_meta.terms(query)
        res = assets_catalog.buscar_videos(
            assets_catalog.projection(), termos, dominio=dom,
            caminho_contem=(getattr(a, "campaign", "") or ""), folder=getattr(a, "folder", ""),
            limit=limit)
        for sc, it in res:
            caminho = it.get("caminho")
            path_abs = caminho.as_posix() if isinstance(caminho, Path) else str(caminho or it.get("path") or "")
            library.append({"score": round(float(sc), 1) if sc is not None else None,
                            "sha1": str(it.get("sha1") or ""), "name": str(it.get("name") or it.get("nome") or ""),
                            "path_abs": path_abs, "duration_s": it.get("duration_s")})

    external: list[dict] = []
    external_error = None
    total_external = 0
    excluded_count = 0
    related: list = []
    did_you_mean: list = []
    drop_term = None
    cache_avisos: list[str] = []
    indice_avisos: list[str] = []
    if not getattr(a, "library_only", False):
        filtros = {}
        for flag, key in (("genre", "genre"), ("type", "type"), ("rated", "rated"), ("title", "title"),
                          ("year_start", "yearStart"), ("year_end", "yearEnd"),
                          ("duration_min", "durationStart"), ("duration_max", "durationEnd"), ("sort", "sort")):
            v = getattr(a, flag, "")
            if v not in (None, "", 0):   # 0 = flag nao informada (argparse int default)
                filtros[key] = v
        cli = client or clipcafe_mod.ClipCafeClient()
        try:
            res = cli.search(query, scope=scope, filtros=filtros)
        except Exception as e:
            res = clipcafe_mod.SearchResult(error=clipcafe_mod.ClipCafeError("network", f"clip.cafe inacessivel: {e}"))
        root = _preview_root(br_root)
        if res.error:
            external_error = res.error.to_dict()
        else:
            total_external = res.total
            related, did_you_mean = res.related, res.did_you_mean
            drop_term = res.drop_term
            excl, indice_avisos = _excluidos(root)
            vivos = []
            for c in res.candidates:
                if c.ref in excl:
                    excluded_count += 1
                else:
                    vivos.append(c)
            # Desempate documentado (PRD §8.2): ordem do servidor; empate de `sim`
            # (mesmo valor arredondado) desempata por maior resolução, depois menor duração.
            def _desempate(cand):
                sim = cand.score if cand.score is not None else -1.0
                res_txt = (cand.resolution or "").lower()
                try:
                    larg, alt = (res_txt.split("x") + ["0", "0"])[:2]
                    pixels = int(float(larg)) * int(float(alt))
                except Exception:
                    pixels = 0
                dur = cand.duration_s if cand.duration_s is not None else 10**9
                return (round(float(sim), 3), -pixels, float(dur))
            vivos.sort(key=_desempate, reverse=False)
            # A ordenação acima e estavel e so reordena empates de sim; mantem a ordem do
            # servidor fora dos empates (sim decrescente ja vem do servidor).
            for c in vivos[:limit]:
                if not _gravar_candidate(root, c):
                    cache_avisos.append(f"cache candidate.json falhou p/ {c.ref} (download com --from vai pedir a busca de novo)")
                external.append(c.to_dict())

    avisos = list(indice_avisos) + list(cache_avisos)
    dados = {"library": library, "external": external, "total_external": total_external,
             "excluded_count": excluded_count, "external_error": external_error,
             "related": related, "did_you_mean": did_you_mean, "drop_term": drop_term,
             "avisos": avisos, "query": query, "scope": scope}
    return dados


def cmd_asset_search(a) -> dict:
    """Comando `clippia asset search` (a saida de texto e so o resumo; --json global devolve `dados`)."""
    dados = buscar(a)
    for it in dados["library"]:
        print(f"  LIB {it.get('score')}  {it.get('name')}  {it.get('path_abs')}")
    for c in dados["external"]:
        extra = []
        if c.get("duration_s"):
            extra.append(f"{c['duration_s']}s")
        if c.get("resolution"):
            extra.append(c["resolution"])
        if c.get("score") is not None:
            extra.append(f"sim={c['score']}")
        if c.get("scene"):
            extra.append(", ".join(f"{k}={v}" for k, v in list(c["scene"].items())[:3]))
        print(f"  {c['ref']:>18}  {c.get('source_title') or ''} ({c.get('source_year') or '?'})  "
              f"{c.get('title') or ''}  ({' | '.join(extra)})")
    if dados["external_error"]:
        print(f"  ERRO externo ({dados['external_error']['code']}): {dados['external_error']['message']}")
    if dados.get("drop_term"):
        dt = dados["drop_term"]
        print(f"  sem match exato: tente sem {dt.get('dropped') or dt.get('term') or 'esta palavra'} "
              f"({dt.get('total', '?')} resultados)")
    if not dados["external"] and dados.get("related"):
        print(f"  relacionados: {', '.join(str(r) for r in dados['related'][:5])}")
    if not dados["external"] and dados.get("did_you_mean"):
        nomes = [str(d.get("name") or d) if isinstance(d, dict) else str(d) for d in dados["did_you_mean"][:5]]
        print(f"  voce quis dizer filme: {', '.join(nomes)}")
    for av in dados.get("avisos") or []:
        print(f"  AVISO: {av}")
    print(f"library: {len(dados['library'])} | externos: {len(dados['external'])} de {dados['total_external']} "
          f"(excluidos na denylist: {dados['excluded_count']})")
    return dados
