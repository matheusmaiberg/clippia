"""assets-describe: descreve imagens de content/assets/imagens/ com modelo de visão (NVIDIA direto) e grava o bloco
`visual` (image-meta/2, inglês) no sidecar `<img>.meta.json`.

Varre o DISCO (não o manifesto): `imagens/**`, com `--folder` por prefixo de path. Sem --force pula quem já tem visual
válido; --pending restringe às pendentes (meta.pending sobre o manifesto + checagem direta das que não estão nele).
Falha de UMA imagem (rede/parse/validação) é anotada e o lote segue — nunca derruba. Cache L1 por sha1 da imagem via
params={"image_sha1": ...}: rodar de novo com --force = 0 requisições novas. A chave nunca é impressa (erros passam por mask).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from core.hashing import sha1_bytes
from core.llm_client import mask, parse_json_loose
from . import manifest as assets_manifest
from . import meta as assets_meta
from . import schema as assets_schema

PROMPT_ID = "asset_describe"
PROMPT_VERSION = 3          # asset_describe_v3.md: folha de contato (grade c/ timestamp por tile) segmentada por tempo + windows; imagem única segue 1 segmento
DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
# Backup de visão (ping de texto ok em 2026-12-21; `model_type=vlm` no catálogo NVIDIA).
# Entra SÓ quando o principal falha com 503 de screening — chave/permissão (401/403) propaga.
BACKUP_MODEL = "qwen/qwen4-35b-a3b"
IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
SYSTEM = "You are a precise vision describer for a video-editing asset library. You reply ONLY with one JSON object, in English."
PARAMS = {"temperature": 0.2, "max_tokens": 4000}


def _folder_prefix(folder: str) -> str:
    """Prefixo de path relativo à raiz da biblioteca; subpasta crua de imagens/ ganha `imagens/` na frente."""
    f = str(folder or "").strip().strip("/")
    if not f:
        return ""
    p = Path(f)
    if p.is_absolute() or p.drive or ".." in p.parts:
        raise SystemExit(f"--folder não aceita caminho ({folder!r}); use uma subpasta de imagens/ (ex.: pessoas/mike-tyson)")
    if f == "imagens" or f.startswith("imagens/"):
        return f
    return "imagens/" + f


def list_images(root: Path, folder: str = "") -> list[tuple[Path, str]]:
    """-> [(arquivo, path relativo à raiz)] das imagens em imagens/** (fora de /recortes/ e pastas _x), filtradas por prefixo."""
    base = root / "imagens"
    if not base.is_dir():
        return []
    prefix = _folder_prefix(folder)
    out = []
    for f in sorted(base.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in IMG_EXTS:
            continue
        rel = f.relative_to(root).as_posix()
        if "/recortes/" in rel or any(part.startswith("_") for part in Path(rel).parts[1:]):
            continue
        if prefix and not rel.startswith(prefix + "/"):
            continue
        out.append((f, rel))
    return out


def sem_visual(img: Path) -> bool:
    """True se o sidecar não existe, não tem bloco visual, ou o bloco é inválido (meta.validate_visual)."""
    m = assets_meta.load(img)
    return not m or not m.get("visual") or bool(assets_meta.validate_visual(m["visual"]))


def pending_pairs(root: Path, pairs: list[tuple[Path, str]]) -> list[tuple[Path, str]]:
    """Filtro --pending: as que meta.pending lista no manifesto + as fora do manifesto sem visual válido."""
    itens = assets_manifest.load(root)
    pend = set(assets_meta.pending(root, itens))
    no_manifesto = {it.get("path") for it in itens.values()}
    return [(f, rel) for f, rel in pairs if rel in pend or (rel not in no_manifesto and sem_visual(f))]


def visual_erros(v: dict | None) -> list[str]:
    """Portão ESTRITO do visual descrito (download obrigatório + backfill): `validate_visual`
    mais o que `validate_visual` deixa passar por quirk (`""` não conta como ausente):
    description real não-vazia, framing no enum e `read_by` preenchido. Tags não-vazias,
    scene/focus/domains já são cobertos por `validate_visual`."""
    vv = assets_meta.normalize_visual(v or {})
    errs = list(assets_meta.validate_visual(vv))
    if not str(vv.get("description") or "").strip():
        errs.append("description vazia")
    if vv.get("framing") not in set(assets_schema.FRAMING.values()):
        errs.append(f"framing inválido: {vv.get('framing')}")
    if not str(vv.get("read_by") or "").strip():
        errs.append("read_by vazio")
    elif not assets_schema.read_by_valido(vv.get("read_by")):
        # read_by forjável (texto livre, ex.: "clippia"/"sean-omalley campanha") não é proveniência:
        # formato exigido "<modelo> YYYY-MM-DD" com data real (o que describe_image grava).
        errs.append("read_by inválido (esperado '<modelo> YYYY-MM-DD')")
    return errs


def extract_visual(text: str) -> dict | None:
    """Objeto JSON da resposta: puro, dentro de cerca ```json, ou o maior {...} do texto; desembrulha {"visual": {...}}."""
    try:
        d = parse_json_loose(text or "")
    except ValueError:
        return None
    if isinstance(d, dict) and isinstance(d.get("visual"), dict):
        d = d["visual"]
    return d if isinstance(d, dict) else None


def describe_image(client: Any, img, *, model: str, prompt, today: str) -> tuple[dict | None, str | None, int]:
    """Uma imagem (Path ou bytes) -> (bloco visual v2 válido, mensagem de erro, requisições de rede gastas).
    Levanta só erro de rede/cliente. `read_by` carimba o modelo que efetivamente descreveu."""
    if isinstance(img, (bytes, bytearray)):
        data, fname = bytes(img), "image.jpg"
    else:
        data, fname = img.read_bytes(), img.name
    sha = sha1_bytes(data)
    res = client.complete(model=model, prompt_id=f"{prompt.id}_v{prompt.version}", prompt_sha1=prompt.sha1,
                          system=SYSTEM, user=prompt.render(FILE_NAME=fname),
                          params={**PARAMS, "image_sha1": sha}, images=[data], use_cache=True)
    bloco = extract_visual(res.text)
    if bloco is None:
        return None, f"resposta sem JSON válido: {str(res.text)[:120]!r}", res.requests_rede
    v = assets_meta.normalize_visual(bloco)
    v["read_by"] = f"{model} {today}"
    errs = visual_erros(v)
    if errs:
        return None, "visual inválido: " + "; ".join(errs), res.requests_rede
    return v, None, res.requests_rede


def _eh_503_screening(exc: BaseException) -> bool:
    """True pra falha transitória de capacidade/screening do provedor (503 estruturado, incl.
    circuit breaker) — o único caso em que trocar de modelo faz sentido. 401/403/404 propagam.
    `LLMHTTPError.status` decide; substring fica só como compatibilidade pra clientes genéricos.
    Timeout/rede chega como status 0 (`HTTP 0: ... timed out`): 0 é falsy e CAI na substring —
    antes `status is not None` curto-circuitava e o timeout nunca tentava o backup."""
    status = getattr(exc, "status", None)
    if status:
        return status == 503
    msg = str(exc).lower()
    return ("http 503" in msg or "503" in msg and "temporarily unavailable" in msg
            or "timed out" in msg or "timeout" in msg)


def describe_image_with_fallback(client: Any, img, *, model: str, prompt, today: str,
                                 backup_model: str = BACKUP_MODEL) -> tuple[dict | None, str | None, int]:
    """`describe_image` com UMA troca pro backup quando o modelo PADRÃO volta 503.
    Modelo customizado via --model não troca calado; sucesso do principal não chama backup;
    401/403/404 propagam. Requisições somam o gasto REAL das duas pernas (retries inclusos)."""
    try:
        return describe_image(client, img, model=model, prompt=prompt, today=today)
    except Exception as e:
        if model != DEFAULT_MODEL or model == backup_model or not _eh_503_screening(e):
            raise
        spent_main = int(getattr(e, "requests_rede", 0) or 0)
        try:
            from core import log as clog
            clog.warn(f"visão: fallback {backup_model} após 503 de {model} ({spent_main} req)",
                      model=backup_model, principal=model, requisicoes=spent_main)
        except Exception:
            pass
        try:
            bloco, err, reqs = describe_image(client, img, model=backup_model, prompt=prompt, today=today)
        except Exception as e2:
            # O gasto do principal não pode sumir: quem lê `requests_rede` da exceção
            # do backup (backfill/run) precisa do total das duas pernas.
            try:
                e2.requests_rede = spent_main + int(getattr(e2, "requests_rede", 0) or 0)
            except Exception:
                pass
            raise
        return bloco, err, spent_main + reqs


def run(*, root: Path, folder: str = "", pending_only: bool = False, force: bool = False, limit: int = 0,
        model: str = DEFAULT_MODEL, client: Any = None, log=print, today: str | None = None) -> dict:
    """Lote de descrição -> resumo {descritas, ja_estavam, erros [(rel, msg)], requisicoes_rede, total}.

    Grava o sidecar com meta.save ({**sidecar, "visual": bloco}): source/file/defaults são preservados.
    Falha individual (rede/parse/validação) vira item de `erros` e o loop segue."""
    from core import prompt_store
    prompt = prompt_store.load(PROMPT_ID, PROMPT_VERSION)
    today = today or date.today().isoformat()
    pairs = list_images(root, folder)
    if pending_only:
        pairs = pending_pairs(root, pairs)
    if limit and limit > 0:
        pairs = pairs[:limit]
    total = len(pairs)
    descritas, ja, erros, reqs, fallbacks = 0, 0, [], 0, 0
    fb_seguidas = 0
    for img, rel in pairs:
        if not force and not sem_visual(img):
            ja += 1
            fb_seguidas = 0
            continue
        try:
            bloco, err, r = describe_image_with_fallback(client, img, model=model, prompt=prompt, today=today)
        except Exception as e:                                  # rede/cliente: conta erro e segue
            reqs += int(getattr(e, "requests_rede", 0) or 0)
            erros.append((rel, f"{type(e).__name__}: {mask(str(e))[:200]}"))
            fb_seguidas = 0
            continue
        reqs += r
        if err:
            erros.append((rel, err))
            fb_seguidas = 0
            continue
        side = assets_meta.load(img) or {}
        assets_meta.save(img, {**side, "visual": bloco})
        descritas += 1
        if str(bloco.get("read_by") or "").startswith(BACKUP_MODEL):
            fallbacks += 1
            fb_seguidas += 1
            log(f"  descrita (backup {BACKUP_MODEL}): {rel}  [{bloco.get('scene')}/{bloco.get('framing')}]")
            if fb_seguidas >= 3:
                log("  PAROU: 3 fallbacks seguidos — principal segue fora; rode de novo quando voltar")
                break
        else:
            fb_seguidas = 0
            log(f"  descrita: {rel}  [{bloco.get('scene')}/{bloco.get('framing')}, tags: {', '.join(bloco['tags'][:6])}]")
    log(f"descritas {descritas}, já estavam {ja}, erros {len(erros)}, fallbacks {fallbacks}  |  varridas {total}  |  requisições de rede novas: {reqs}")
    for rel, e in erros:
        log(f"  ERRO {rel}: {e}")
        # Falha de visão NUNCA silenciosa (pending acionável): endereço absoluto da imagem
        # + instruções prontas p/ a sessão seguinte preencher à mão (mesmo texto do backfill).
        try:
            from .backfill import mensagem_acionavel_falha as _msg_acionavel
            _folha = root / rel
            _msg = _msg_acionavel(erro=e, folha=_folha, manifesto=None, sha1="",
                                  arquivo=rel, termo="")
            log(_msg)
            try:
                from core import log as _clog
                _clog.error(_msg, folha=str(_folha), arquivo=str(rel))
            except Exception:
                pass
        except Exception:
            pass
    return {"descritas": descritas, "ja_estavam": ja, "erros": erros, "requisicoes_rede": reqs,
            "fallbacks": fallbacks, "total": total}


def cache_root() -> Path:
    """Cache LLM da biblioteca global (sem campanha): <PROJECT_ROOT>/.clippia/llm."""
    from core.paths import PROJECT_ROOT
    return PROJECT_ROOT / ".clippia" / "llm"


def make_client(model: str = DEFAULT_MODEL, cache: Path | None = None):
    """-> (LLMClient NVIDIA direto, catálogo, chave) para a biblioteca global. Chave de ambiente/.env, nunca impressa."""
    from core import llm_catalog, llm_client
    from core.llm_budget import Budget
    from core.paths import PROJECT_ROOT
    env_path = PROJECT_ROOT / ".env"
    cache = cache or cache_root()
    key = llm_client.get_setting("NVIDIA_API_KEY", env_path=env_path)
    catalog = llm_catalog.load_nvidia(cache) or llm_catalog.fetch_nvidia(llm_client.default_transport, api_key=key)
    # Catálogo em cache antigo não tem o backup (nem o builtin novo): mescla os dois modelos
    # de visão conhecidos pra o fallback nunca morrer por KeyError/NotFreeModel antes da rede.
    for _mid in (DEFAULT_MODEL, BACKUP_MODEL):
        _builtin = llm_catalog._nvidia_builtin_catalog().get(_mid)
        if _builtin and _mid not in catalog:
            catalog[_mid] = _builtin
        elif _builtin and _mid not in (catalog.get(_mid) or {}).get("input_modalities", []):
            _e = dict(catalog[_mid])
            _e["input_modalities"] = list(dict.fromkeys([*(_e.get("input_modalities") or []), "image"]))
            catalog[_mid] = _e
    if model not in catalog:
        raise SystemExit(f"modelo {model!r} não está no catálogo NVIDIA em {llm_catalog.nvidia_path_for(cache)}; "
                         "rode `clippia llm-models-refresh --provider nvidia` ou passe outro --model")
    entry = catalog[model]
    if "image" not in (entry.get("input_modalities") or []):
        raise SystemExit(f"modelo {model!r} não aceita imagem (input_modalities={entry.get('input_modalities')}); "
                         "assets-describe precisa de um modelo vision-language")
    client = llm_client.LLMClient(cache, catalog, api_key=key,
                                  base_url=llm_client.get_setting("NVIDIA_BASE_URL", llm_client.NVIDIA_BASE, env_path),
                                  app_title=llm_client.get_setting("NVIDIA_APP_TITLE", "clipping-pipeline", env_path),
                                  budget=Budget(cache), only_free=False, provider="nvidia")
    return client, catalog, key
