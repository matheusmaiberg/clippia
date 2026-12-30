"""Configuração central do Clippia — fonte única em ``settings/*.yaml``.

Os caminhos são TRAVADOS: nenhuma opção de linha de comando pode apontar
saídas para outro lugar. Para mudar, edite o YAML correspondente.

Este módulo é ``core``: não importa ``factories`` nem ``cli``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import re
from typing import Any

import yaml

from core.asset_schema import DOMAINS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_ROOT = PROJECT_ROOT / "settings"


def _read(name: str) -> dict[str, Any]:
    p = SETTINGS_ROOT / f"{name}.yaml"
    if not p.is_file():
        raise SystemExit(f"settings/{name}.yaml não encontrado ({p})")
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"settings/{name}.yaml: esperado mapa no topo, veio {type(data).__name__}")
    return data


def _campo(data: dict, chave: str, tipo: type) -> Any:
    if chave not in data:
        raise SystemExit(f"settings: campo obrigatório ausente: {chave}")
    valor = data[chave]
    if not isinstance(valor, tipo):
        raise SystemExit(f"settings: {chave} deve ser {tipo.__name__}, veio {type(valor).__name__}")
    return valor


def _mapa(data: dict, chave: str, chaves: tuple[str, ...]) -> dict[str, str]:
    valor = _campo(data, chave, dict)
    for k in chaves:
        if k not in valor or not isinstance(valor[k], str) or not valor[k].strip():
            raise SystemExit(f"settings: {chave}.{k} deve ser texto não vazio")
    return {str(k): str(v) for k, v in valor.items()}


def _absoluto(valor: str) -> Path:
    p = Path(valor).expanduser()
    return p if p.is_absolute() else (PROJECT_ROOT / p)


@dataclass(frozen=True)
class PathsCfg:
    raiz_saida: Path
    raiz_legado: Path
    pastas: dict[str, str]
    interno: str
    internas: dict[str, str]
    biblioteca: Path | None = None
    # Raiz global de B-roll (roots.broll): opcional — ausente = resolvida em
    # core.paths.broll_root() (env BROLL_ROOT, senão ~/Videos/broll nos settings reais).
    broll: Path | None = None
    # Prateleira do scraper (F10): opcional como biblioteca — ausente = default
    # data/campaigns resolvido em core.paths.prateleira_root().
    prateleira: Path | None = None
    cache_render_dias: int = 14


@dataclass(frozen=True)
class NamingCfg:
    fontes: dict[str, str]
    clipes: dict[str, str]
    documentos: dict[str, str]


@dataclass(frozen=True)
class CampaignsCfg:
    aliases: dict[str, str]
    # Mapa opcional apelido -> domínio de uso (enum DOMAINS, core.asset_schema). Default: vazio
    # (toda campanha fica em "general" = sem filtro de domínio). Schema continua clippia/campaigns/1.
    domains: dict[str, str] = field(default_factory=dict)
    # Mapa opcional apelido -> grupo do Postiz (nome/id), p/ post-send sem postiz.group em campanha.json.
    postiz_groups: dict[str, str] = field(default_factory=dict)
    # Mapa opcional grupo do Postiz -> workspace próprio {email, api_key_env[, tiktok_username[, tiktok_browser]]}.
    # Sem entrada = legado (credencial Postiz global). Chave nunca mora no YAML: só o NOME da env.
    postiz_workspaces: dict[str, dict] = field(default_factory=dict)
    # Mapa opcional grupo -> browser browse do TikTok {browser[, tiktok_username]}, p/ grupos
    # SEM workspace Postiz próprio: o autoposter abre a aba SÓ nesse browser (--browser),
    # sem fallback p/ o padrão. Sem entrada = browser padrão do browse (legado).
    tiktok_browsers: dict[str, dict] = field(default_factory=dict)
    # Mapa opcional grupo -> browser browse do X {browser[, x_username]}: com entrada, o
    # post-send publica o X pelo browser nesse perfil (método 2, via bridge) em vez do
    # Postiz; sem entrada, X segue no Postiz (legado). Mesma trava fail-closed do TikTok.
    x_browsers: dict[str, dict] = field(default_factory=dict)
    # Mapa opcional grupo -> browser browse do Instagram {browser[, instagram_username]}:
    # com entrada, o IG do grupo sai pelo browser declarado em vez do Postiz (método 2,
    # via bridge). Sem entrada, vale `posting_profiles.<campanha>` (browser+handles.instagram);
    # sem declaração, IG segue no Postiz (legado). Mesma trava fail-closed do X/TikTok.
    instagram_browsers: dict[str, dict] = field(default_factory=dict)
    # Mapa opcional grupo -> browser browse do YouTube {browser[, youtube_channel]}:
    # com entrada, o YouTube do grupo sai pelo browser declarado em vez do Postiz
    # (método 2, via bridge). Sem entrada, vale `posting_profiles.<campanha>`
    # (browser+handles.youtube); sem declaração, YouTube segue no Postiz (legado).
    # Mesma trava fail-closed dos demais. youtube_channel = ID UC... ou @handle.
    youtube_browsers: dict[str, dict] = field(default_factory=dict)
    # Mapa opcional grupo -> browser browse do Facebook {browser[, facebook_account]}:
    # com entrada, o Facebook do grupo sai pelo browser declarado em vez do Postiz
    # (método 2, via bridge). Sem entrada, vale `posting_profiles.<campanha>`
    # (browser+handles.facebook); sem declaração, Facebook segue no Postiz
    # (legado). Mesma trava fail-closed dos demais. facebook_account = nome de
    # exibição logado (pessoa/página), ex.: "Kazlic Mindset" (@handle casa por
    # normalização no driver).
    facebook_browsers: dict[str, dict] = field(default_factory=dict)
    # Mapa opcional apelido de campanha -> perfil de POSTAGEM da marca {browser,
    # cr_browser, platforms[, tiktok_exists[, handles[, caption_requires[, postiz]]]]}
    # (factories/campaign/postflow.py, `clippia post`): browser = perfil browse onde
    # se posta; cr_browser = perfil browse do Content Rewards (OUTRO perfil, sempre).
    # postiz.enabled=false (default) = ponte browse; true = executor Postiz opcional,
    # com api_key_env/url_env sendo só o NOME das env vars (valor nunca no YAML/log).
    posting_profiles: dict[str, dict] = field(default_factory=dict)


@dataclass(frozen=True)
class EnginesCfg:
    """Defaults das engines de pipeline (settings/engines.yaml, schema clippia/engines/1).

    Arquivo ausente ou chave ausente = default atual do código (compatibilidade
    total); arquivo presente mas malformado/fora de faixa = SystemExit nomeado.
    Precedência: flag explícita de CLI > aqui > default literal no código.
    """
    whisper_model: str = "medium.en"
    whisper_threads: int = 4
    whisper_block_s: float = 300.0
    # highlights: None = top-K global (sheets_top_k); número > 0 = melhor score por bucket.
    sheets_per_minute: float | None = None
    sheets_top_k: int = 24


@dataclass(frozen=True)
class Settings:
    paths: PathsCfg
    naming: NamingCfg
    campaigns: CampaignsCfg
    engines: EnginesCfg = field(default_factory=EnginesCfg)


@lru_cache(maxsize=1)
def load() -> Settings:
    paths = _read("paths")
    naming = _read("naming")
    campaigns = _read("campaigns")

    roots_cfg = _campo(paths, "roots", dict)
    bib = roots_cfg.get("biblioteca", "")
    if bib is not None and not isinstance(bib, str):
        raise SystemExit("settings: roots.biblioteca deve ser texto (caminho) ou vazio")
    pra = roots_cfg.get("prateleira", "")
    if pra is not None and not isinstance(pra, str):
        raise SystemExit("settings: roots.prateleira deve ser texto (caminho) ou vazio")
    bro = roots_cfg.get("broll", "")
    if bro is not None and not isinstance(bro, str):
        raise SystemExit("settings: roots.broll deve ser texto (caminho) ou vazio")
    p = PathsCfg(
        raiz_saida=_absoluto(_campo(roots_cfg, "saida", str)),
        raiz_legado=_absoluto(_campo(roots_cfg, "legado", str)),
        pastas=_mapa(paths, "pastas", ("bruto", "cortes", "transcricao", "documentos")),
        interno=_campo(paths, "interno", str),
        internas=_mapa(paths, "internas", ("runs", "avaliacao", "cameras", "identidade", "cache")),
        biblioteca=_absoluto(bib) if bib else None,
        broll=_absoluto(bro) if bro else None,
        prateleira=_absoluto(pra) if pra else None,
        cache_render_dias=_cache_render_dias(paths),
    )
    n = NamingCfg(
        fontes=_mapa(naming, "fontes", ("download", "exportado")),
        clipes=_mapa(naming, "clipes", ("prefixo", "metadados", "assets", "manifesto")),
        documentos={"moments": "moments.md", **_mapa(naming, "documentos", ("regras", "fontes"))},
    )
    c = CampaignsCfg(aliases=_mapa(campaigns, "aliases", ()), domains=_domains_campanhas(campaigns),
                     postiz_groups=_postiz_groups_campanhas(campaigns),
                     postiz_workspaces=_postiz_workspaces_campanhas(campaigns),
                     tiktok_browsers=_tiktok_browsers_campanhas(campaigns),
                     x_browsers=_x_browsers_campanhas(campaigns),
                     instagram_browsers=_instagram_browsers_campanhas(campaigns),
                     youtube_browsers=_youtube_browsers_campanhas(campaigns),
                     facebook_browsers=_facebook_browsers_campanhas(campaigns),
                     posting_profiles=_posting_profiles_campanhas(campaigns))
    return Settings(paths=p, naming=n, campaigns=c, engines=_engines_cfg())


def _engines_cfg() -> EnginesCfg:
    """Lê settings/engines.yaml (opcional): ausente = defaults; presente malformado = SystemExit nomeado."""
    p = SETTINGS_ROOT / "engines.yaml"
    if not p.is_file():
        return EnginesCfg()
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"settings/engines.yaml: esperado mapa no topo, veio {type(data).__name__}")
    base = EnginesCfg()
    whisper = data.get("whisper")
    if whisper is not None and not isinstance(whisper, dict):
        raise SystemExit("settings/engines.yaml: whisper deve ser mapa {model, threads, block_s}")
    whisper = whisper or {}
    model = whisper.get("model", base.whisper_model)
    if not isinstance(model, str) or not model.strip():
        raise SystemExit("settings/engines.yaml: whisper.model deve ser texto não vazio")
    threads = whisper.get("threads", base.whisper_threads)
    if isinstance(threads, bool) or not isinstance(threads, int) or threads < 1:
        raise SystemExit(f"settings/engines.yaml: whisper.threads deve ser inteiro >= 1 (veio {threads!r})")
    block_s = whisper.get("block_s", base.whisper_block_s)
    if isinstance(block_s, bool) or not isinstance(block_s, (int, float)) or not block_s > 0:
        raise SystemExit(f"settings/engines.yaml: whisper.block_s deve ser número > 0 (veio {block_s!r})")
    sheets = data.get("sheets")
    if sheets is not None and not isinstance(sheets, dict):
        raise SystemExit("settings/engines.yaml: sheets deve ser mapa {highlights_per_minute, highlights_top_k}")
    sheets = sheets or {}
    pm = sheets.get("highlights_per_minute", base.sheets_per_minute)
    if pm is not None and (isinstance(pm, bool) or not isinstance(pm, (int, float)) or not pm > 0):
        raise SystemExit(f"settings/engines.yaml: sheets.highlights_per_minute deve ser número > 0 ou nulo (veio {pm!r})")
    top_k = sheets.get("highlights_top_k", base.sheets_top_k)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
        raise SystemExit(f"settings/engines.yaml: sheets.highlights_top_k deve ser inteiro >= 1 (veio {top_k!r})")
    return EnginesCfg(whisper_model=model.strip(), whisper_threads=threads,
                      whisper_block_s=float(block_s),
                      sheets_per_minute=float(pm) if pm is not None else None,
                      sheets_top_k=top_k)


def _cache_render_dias(paths: dict[str, Any]) -> int:
    """TTL (dias) do cache efêmero de render; `retencao:` ausente = default do código (14)."""
    ret = paths.get("retencao")
    if ret is None:
        return 14
    if not isinstance(ret, dict):
        raise SystemExit("settings: retencao deve ser mapa")
    if "cache_render_dias" not in ret:
        return 14
    valor = ret["cache_render_dias"]
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise SystemExit("settings: retencao.cache_render_dias deve ser inteiro >= 0")
    return valor


def _domains_campanhas(campaigns: dict[str, Any]) -> dict[str, str]:
    """Mapa opcional `domains:` de campaigns.yaml (apelido -> domínio), validado contra o enum DOMAINS.
    Valor fora do enum é erro duro; sem a chave, mapa vazio (default "general" = sem filtro)."""
    raw = campaigns.get("domains") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.domains deve ser mapa apelido -> domínio (texto)")
    out: dict[str, str] = {}
    for k, v in raw.items():
        d = str(v).strip().lower()
        if d not in DOMAINS:
            raise SystemExit(f"settings: campaigns.domains.{k} fora do enum DOMAINS "
                             f"({' | '.join(DOMAINS)}): {v!r}")
        out[str(k).strip().lower()] = d
    return out


def _postiz_groups_campanhas(campaigns: dict[str, Any]) -> dict[str, str]:
    """Mapa opcional `postiz_groups:` de campaigns.yaml (apelido -> grupo do Postiz, texto não vazio)."""
    raw = campaigns.get("postiz_groups") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.postiz_groups deve ser mapa apelido -> grupo (texto)")
    out: dict[str, str] = {}
    for k, v in raw.items():
        g = str(v).strip()
        if not g:
            raise SystemExit(f"settings: campaigns.postiz_groups.{k} deve ser texto não vazio")
        out[str(k).strip().lower()] = g
    return out


def _postiz_workspaces_campanhas(campaigns: dict[str, Any]) -> dict[str, dict]:
    """Mapa opcional `postiz_workspaces:` (grupo -> {email, api_key_env[, tiktok_username]}), validado.

    Email segue o padrão combinado `clippia-<grupo>@gmail.com` (o sistema localiza o workspace pelo
    email/perfil); `api_key_env` é só o NOME da env de usuário onde mora a chave do workspace;
    `tiktok_username` (opcional) é a trava da conta logada no driver browser (sem @, minúsculo)."""
    raw = campaigns.get("postiz_workspaces") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.postiz_workspaces deve ser mapa grupo -> {email, api_key_env}")
    out: dict[str, dict] = {}
    vistos: dict[str, str] = {}
    for k, v in raw.items():
        grupo = str(k).strip()
        if not grupo:
            raise SystemExit("settings: campaigns.postiz_workspaces tem grupo vazio")
        norm = re.sub(r"[^a-z0-9]", "", grupo.lower())
        if norm in vistos:
            raise SystemExit(f"settings: campaigns.postiz_workspaces.{grupo} colide (normalizado) com {vistos[norm]}")
        vistos[norm] = grupo
        if not isinstance(v, dict):
            raise SystemExit(f"settings: campaigns.postiz_workspaces.{grupo} deve ser mapa {{email, api_key_env}}")
        desconhecidos = sorted(set(v) - {"email", "api_key_env", "tiktok_username", "tiktok_browser", "browse_browser"})
        if desconhecidos:
            raise SystemExit(f"settings: campaigns.postiz_workspaces.{grupo} campos desconhecidos: {desconhecidos}")
        # Sem ecoar os valores recebidos nos erros (se colarem a chave no campo errado, ela não vai pra log).
        email = str(v.get("email") or "").strip().lower()
        esperado = "clippia-" + re.sub(r"[^a-z0-9]+", "-", grupo.lower()).strip("-") + "@gmail.com"
        if email != esperado:
            raise SystemExit(f"settings: campaigns.postiz_workspaces.{grupo}.email deve ser "
                             "clippia-<grupo>@gmail.com (padrão dos workspaces)")
        env = str(v.get("api_key_env") or "").strip()
        if env == "POSTIZ_API_KEY" or len(env) > 64 or not re.fullmatch(r"[A-Z_][A-Z0-9_]*", env):
            raise SystemExit(f"settings: campaigns.postiz_workspaces.{grupo}.api_key_env deve ser o nome da env "
                             "própria do workspace (ex.: POSTIZ_API_KEY_BUSINESS), nunca POSTIZ_API_KEY (global)")
        item: dict[str, str] = {"email": email, "api_key_env": env}
        if "tiktok_username" in v:
            tt = str(v.get("tiktok_username") or "").strip().lstrip("@").lower()
            if not re.fullmatch(r"[\w.]+", tt):
                raise SystemExit(f"settings: campaigns.postiz_workspaces.{grupo}.tiktok_username deve ser "
                                 "username válido (letras/dígitos/_/.), sem espaços")
            item["tiktok_username"] = tt
        bruto_browser = v.get("tiktok_browser", v.get("browse_browser"))
        if bruto_browser is not None:
            item["tiktok_browser"] = _browser_browse_valido(
                bruto_browser, f"settings: campaigns.postiz_workspaces.{grupo}.tiktok_browser")
        out[grupo.lower()] = item
    return out


def _browser_browse_valido(valor: object, rotulo: str) -> str:
    """Id/nome do browser no `browse status` (ex.: double-coverage): texto curto sem espaços."""
    b = str(valor or "").strip()
    if not b or len(b) > 64 or not re.fullmatch(r"[A-Za-z0-9._-]+", b):
        raise SystemExit(f"{rotulo} deve ser o id/nome do browser browse (letras/dígitos/_/./-), sem espaços")
    return b


def _username_tiktok_valido(valor: object, rotulo: str) -> str:
    tt = str(valor or "").strip().lstrip("@").lower()
    if not re.fullmatch(r"[\w.]+", tt):
        raise SystemExit(f"{rotulo} deve ser username válido (letras/dígitos/_/.), sem espaços")
    return tt


def _tiktok_browsers_campanhas(campaigns: dict[str, Any]) -> dict[str, dict]:
    """Mapa opcional `tiktok_browsers:` (grupo -> {browser[, tiktok_username]}), validado.

    P/ grupos SEM workspace Postiz próprio: declara SÓ o browser browse do autoposter
    TikTok (id/nome do `browse status`, ex.: double-coverage) e, opcionalmente, a trava
    da conta logada. Sem entrada, o autoposter usa o browser padrão do browse (legado)."""
    raw = campaigns.get("tiktok_browsers") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.tiktok_browsers deve ser mapa grupo -> {browser[, tiktok_username]}")
    out: dict[str, dict] = {}
    vistos: dict[str, str] = {}
    for k, v in raw.items():
        grupo = str(k).strip()
        if not grupo:
            raise SystemExit("settings: campaigns.tiktok_browsers tem grupo vazio")
        norm = re.sub(r"[^a-z0-9]", "", grupo.lower())
        if norm in vistos:
            raise SystemExit(f"settings: campaigns.tiktok_browsers.{grupo} colide (normalizado) com {vistos[norm]}")
        vistos[norm] = grupo
        if not isinstance(v, dict):
            raise SystemExit(f"settings: campaigns.tiktok_browsers.{grupo} deve ser mapa {{browser[, tiktok_username]}}")
        desconhecidos = sorted(set(v) - {"browser", "tiktok_browser", "browse_browser", "tiktok_username"})
        if desconhecidos:
            raise SystemExit(f"settings: campaigns.tiktok_browsers.{grupo} campos desconhecidos: {desconhecidos}")
        bruto = v.get("browser", v.get("tiktok_browser", v.get("browse_browser")))
        item: dict[str, str] = {"browser": _browser_browse_valido(
            bruto, f"settings: campaigns.tiktok_browsers.{grupo}.browser")}
        if "tiktok_username" in v:
            item["tiktok_username"] = _username_tiktok_valido(
                v.get("tiktok_username"), f"settings: campaigns.tiktok_browsers.{grupo}.tiktok_username")
        out[grupo.lower()] = item
    return out


def _username_x_valido(valor: object, rotulo: str) -> str:
    xu = str(valor or "").strip().lstrip("@").lower()
    if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", xu):
        raise SystemExit(f"{rotulo} deve ser username X válido (1-15 letras/dígitos/_), sem espaços")
    return xu


def _x_browsers_campanhas(campaigns: dict[str, Any]) -> dict[str, dict]:
    """Mapa opcional `x_browsers:` (grupo -> {browser[, x_username]}), validado.

    Com entrada, o X do grupo sai pelo browser browse declarado (Edge pessoal via
    Bridge, ex.: double-coverage logado no @maildoublecov), com a trava de conta
    quando declarada. Sem entrada, o X segue no Postiz (legado)."""
    raw = campaigns.get("x_browsers") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.x_browsers deve ser mapa grupo -> {browser[, x_username]}")
    out: dict[str, dict] = {}
    vistos: dict[str, str] = {}
    for k, v in raw.items():
        grupo = str(k).strip()
        if not grupo:
            raise SystemExit("settings: campaigns.x_browsers tem grupo vazio")
        norm = re.sub(r"[^a-z0-9]", "", grupo.lower())
        if norm in vistos:
            raise SystemExit(f"settings: campaigns.x_browsers.{grupo} colide (normalizado) com {vistos[norm]}")
        vistos[norm] = grupo
        if not isinstance(v, dict):
            raise SystemExit(f"settings: campaigns.x_browsers.{grupo} deve ser mapa {{browser[, x_username]}}")
        desconhecidos = sorted(set(v) - {"browser", "x_browser", "browse_browser", "x_username"})
        if desconhecidos:
            raise SystemExit(f"settings: campaigns.x_browsers.{grupo} campos desconhecidos: {desconhecidos}")
        bruto = v.get("browser", v.get("x_browser", v.get("browse_browser")))
        item: dict[str, str] = {"browser": _browser_browse_valido(
            bruto, f"settings: campaigns.x_browsers.{grupo}.browser")}
        if "x_username" in v:
            item["x_username"] = _username_x_valido(
                v.get("x_username"), f"settings: campaigns.x_browsers.{grupo}.x_username")
        out[grupo.lower()] = item
    return out


def _username_instagram_valido(valor: object, rotulo: str) -> str:
    iu = str(valor or "").strip().lstrip("@").lower()
    if not re.fullmatch(r"[a-z0-9._]{1,30}", iu) or iu.startswith(".") or iu.endswith("."):
        raise SystemExit(f"{rotulo} deve ser username Instagram válido (1-30 letras/dígitos/./_), sem espaços")
    return iu


def _instagram_browsers_campanhas(campaigns: dict[str, Any]) -> dict[str, dict]:
    """Mapa opcional `instagram_browsers:` (grupo -> {browser[, instagram_username]}), validado.

    Com entrada, o Instagram do grupo sai pelo browser browse declarado (Edge pessoal
    via Bridge), com a trava de conta quando declarada. Sem entrada, o IG segue no
    Postiz (legado) — ou via `posting_profiles` da campanha (browser+handles)."""
    raw = campaigns.get("instagram_browsers") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.instagram_browsers deve ser mapa grupo -> {browser[, instagram_username]}")
    out: dict[str, dict] = {}
    vistos: dict[str, str] = {}
    for k, v in raw.items():
        grupo = str(k).strip()
        if not grupo:
            raise SystemExit("settings: campaigns.instagram_browsers tem grupo vazio")
        norm = re.sub(r"[^a-z0-9]", "", grupo.lower())
        if norm in vistos:
            raise SystemExit(f"settings: campaigns.instagram_browsers.{grupo} colide (normalizado) com {vistos[norm]}")
        vistos[norm] = grupo
        if not isinstance(v, dict):
            raise SystemExit(f"settings: campaigns.instagram_browsers.{grupo} deve ser mapa {{browser[, instagram_username]}}")
        desconhecidos = sorted(set(v) - {"browser", "instagram_browser", "browse_browser", "instagram_username"})
        if desconhecidos:
            raise SystemExit(f"settings: campaigns.instagram_browsers.{grupo} campos desconhecidos: {desconhecidos}")
        bruto = v.get("browser", v.get("instagram_browser", v.get("browse_browser")))
        item: dict[str, str] = {"browser": _browser_browse_valido(
            bruto, f"settings: campaigns.instagram_browsers.{grupo}.browser")}
        if "instagram_username" in v:
            item["instagram_username"] = _username_instagram_valido(
                v.get("instagram_username"), f"settings: campaigns.instagram_browsers.{grupo}.instagram_username")
        out[grupo.lower()] = item
    return out


def _canal_youtube_valido(valor: object, rotulo: str) -> str:
    """Canal YouTube declarado: ID UC... (case preservado) ou @handle (minúsculo)."""
    cv = str(valor or "").strip().lstrip("@")
    if re.fullmatch(r"UC[\w-]{22}", cv):
        return cv
    if re.fullmatch(r"[A-Za-z0-9._-]{3,30}", cv):
        return cv.lower()
    raise SystemExit(f"{rotulo} deve ser ID de canal UC... ou @handle YouTube válido, sem espaços")


def _youtube_browsers_campanhas(campaigns: dict[str, Any]) -> dict[str, dict]:
    """Mapa opcional `youtube_browsers:` (grupo -> {browser[, youtube_channel]}), validado.

    Com entrada, o YouTube do grupo sai pelo browser browse declarado (Edge pessoal
    via Bridge), com a trava de canal quando declarada. Sem entrada, o YouTube segue
    no Postiz (legado) — ou via `posting_profiles` da campanha (browser+handles)."""
    raw = campaigns.get("youtube_browsers") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.youtube_browsers deve ser mapa grupo -> {browser[, youtube_channel]}")
    out: dict[str, dict] = {}
    vistos: dict[str, str] = {}
    for k, v in raw.items():
        grupo = str(k).strip()
        if not grupo:
            raise SystemExit("settings: campaigns.youtube_browsers tem grupo vazio")
        norm = re.sub(r"[^a-z0-9]", "", grupo.lower())
        if norm in vistos:
            raise SystemExit(f"settings: campaigns.youtube_browsers.{grupo} colide (normalizado) com {vistos[norm]}")
        vistos[norm] = grupo
        if not isinstance(v, dict):
            raise SystemExit(f"settings: campaigns.youtube_browsers.{grupo} deve ser mapa {{browser[, youtube_channel]}}")
        desconhecidos = sorted(set(v) - {"browser", "youtube_browser", "browse_browser", "youtube_channel"})
        if desconhecidos:
            raise SystemExit(f"settings: campaigns.youtube_browsers.{grupo} campos desconhecidos: {desconhecidos}")
        bruto = v.get("browser", v.get("youtube_browser", v.get("browse_browser")))
        item: dict[str, str] = {"browser": _browser_browse_valido(
            bruto, f"settings: campaigns.youtube_browsers.{grupo}.browser")}
        if "youtube_channel" in v:
            item["youtube_channel"] = _canal_youtube_valido(
                v.get("youtube_channel"), f"settings: campaigns.youtube_browsers.{grupo}.youtube_channel")
        out[grupo.lower()] = item
    return out


def _conta_facebook_valida(valor: object, rotulo: str) -> str:
    """Conta Facebook declarada: nome de exibição (pessoa/página) ou @handle curto.

    O Facebook não expõe username público estável p/ conta pessoal — a trava é
    o nome de exibição logado; @handle casa por normalização no driver."""
    cv = str(valor or "").strip().lstrip("@").strip()
    if not cv or len(cv) > 80 or len(cv) < 2 or "\t" in cv or "\n" in cv or "\r" in cv:
        raise SystemExit(f"{rotulo} deve ser nome de exibição ou @handle Facebook válido (2-80 chars, sem tabs/quebras)")
    return cv


def _facebook_browsers_campanhas(campaigns: dict[str, Any]) -> dict[str, dict]:
    """Mapa opcional `facebook_browsers:` (grupo -> {browser[, facebook_account]}), validado.

    Com entrada, o Facebook do grupo sai pelo browser browse declarado (Edge pessoal
    via Bridge), com a trava de conta quando declarada. Sem entrada, o Facebook segue
    no Postiz (legado) — ou via `posting_profiles` da campanha (browser+handles)."""
    raw = campaigns.get("facebook_browsers") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.facebook_browsers deve ser mapa grupo -> {browser[, facebook_account]}")
    out: dict[str, dict] = {}
    vistos: dict[str, str] = {}
    for k, v in raw.items():
        grupo = str(k).strip()
        if not grupo:
            raise SystemExit("settings: campaigns.facebook_browsers tem grupo vazio")
        norm = re.sub(r"[^a-z0-9]", "", grupo.lower())
        if norm in vistos:
            raise SystemExit(f"settings: campaigns.facebook_browsers.{grupo} colide (normalizado) com {vistos[norm]}")
        vistos[norm] = grupo
        if not isinstance(v, dict):
            raise SystemExit(f"settings: campaigns.facebook_browsers.{grupo} deve ser mapa {{browser[, facebook_account]}}")
        desconhecidos = sorted(set(v) - {"browser", "facebook_browser", "browse_browser", "facebook_account"})
        if desconhecidos:
            raise SystemExit(f"settings: campaigns.facebook_browsers.{grupo} campos desconhecidos: {desconhecidos}")
        bruto = v.get("browser", v.get("facebook_browser", v.get("browse_browser")))
        item: dict[str, str] = {"browser": _browser_browse_valido(
            bruto, f"settings: campaigns.facebook_browsers.{grupo}.browser")}
        if "facebook_account" in v:
            item["facebook_account"] = _conta_facebook_valida(
                v.get("facebook_account"), f"settings: campaigns.facebook_browsers.{grupo}.facebook_account")
        out[grupo.lower()] = item
    return out


POSTING_PLATFORMS = ("youtube", "instagram", "x", "tiktok", "facebook")


def _env_nome_valido(valor: object, rotulo: str) -> str:
    """Só o NOME da env var (ex.: POSTIZ_API_KEY_KAZLIC) — o valor mora na env do
    usuário do Windows, nunca no YAML nem no log."""
    e = str(valor or "").strip()
    if e and (len(e) > 64 or not re.fullmatch(r"[A-Z_][A-Z0-9_]*", e)):
        raise SystemExit(f"{rotulo} deve ser o nome da env var ([A-Z_][A-Z0-9_]*), nunca o valor da chave")
    return e


def _posting_profiles_campanhas(campaigns: dict[str, Any]) -> dict[str, dict]:
    """Mapa opcional `posting_profiles:` (apelido -> perfil de postagem da marca), validado.

    Fonte do `clippia post` (factories/campaign/postflow.py): `browser`/`cr_browser`
    são ids/nomes do `browse status` dos DOIS perfis envolvidos (postar × submeter
    no Content Rewards) — ambos obrigatórios, sem default silencioso. `platforms`
    = fila paga declarada (default youtube/instagram/x); `tiktok_exists` liga o
    TikTok na fila (conta da marca ainda não criada = fora, sem erro). `postiz`
    é o adapter OPCIONAL (default desligado): enabled + nomes das env vars."""
    raw = campaigns.get("posting_profiles") or {}
    if not isinstance(raw, dict):
        raise SystemExit("settings: campaigns.posting_profiles deve ser mapa apelido -> {browser, cr_browser, ...}")
    out: dict[str, dict] = {}
    for k, v in raw.items():
        chave = str(k).strip()
        if not chave:
            raise SystemExit("settings: campaigns.posting_profiles tem apelido vazio")
        rot = f"settings: campaigns.posting_profiles.{chave}"
        if not isinstance(v, dict):
            raise SystemExit(f"{rot} deve ser mapa {{browser, cr_browser, platforms, handles, ...}}")
        desconhecidos = sorted(set(v) - {"browser", "cr_browser", "platforms", "tiktok_exists",
                                         "handles", "caption_requires", "postiz", "submit_delay_min",
                                         "submit_lock", "submit_max_attempts"})
        if desconhecidos:
            raise SystemExit(f"{rot} campos desconhecidos: {desconhecidos}")
        item: dict[str, Any] = {
            "browser": _browser_browse_valido(v.get("browser"), f"{rot}.browser"),
            "cr_browser": _browser_browse_valido(v.get("cr_browser"), f"{rot}.cr_browser"),
        }
        plats_raw = v.get("platforms", ["youtube", "instagram", "x"])
        if not isinstance(plats_raw, list) or not plats_raw:
            raise SystemExit(f"{rot}.platforms deve ser lista não vazia de plataformas")
        plats: list[str] = []
        for p in plats_raw:
            pl = str(p).strip().lower()
            if pl not in POSTING_PLATFORMS:
                raise SystemExit(f"{rot}.platforms: plataforma desconhecida {p!r} (use {POSTING_PLATFORMS})")
            if pl not in plats:
                plats.append(pl)
        item["platforms"] = plats
        tt = v.get("tiktok_exists", False)
        if type(tt) is not bool:
            raise SystemExit(f"{rot}.tiktok_exists deve ser true/false")
        item["tiktok_exists"] = tt
        handles_raw = v.get("handles") or {}
        if not isinstance(handles_raw, dict):
            raise SystemExit(f"{rot}.handles deve ser mapa plataforma -> @handle")
        handles: dict[str, str] = {}
        for pl, h in handles_raw.items():
            pln = str(pl).strip().lower()
            hv = str(h or "").strip()
            # Facebook: nome de exibição (pessoa/página) tem espaços — até 80
            # chars, sem tabs/quebras. Demais plataformas: @handle curto.
            if pln == "facebook":
                if not hv or len(hv) > 80 or "\t" in hv or "\n" in hv or "\r" in hv:
                    raise SystemExit(f"{rot}.handles.facebook deve ser nome de exibição ou @handle (2-80 chars)")
            elif pln not in POSTING_PLATFORMS or not hv or len(hv) > 40 or any(c.isspace() for c in hv):
                raise SystemExit(f"{rot}.handles.{pl} deve ser @handle curto sem espaços (plataforma válida)")
            handles[pln] = hv
        item["handles"] = handles
        cap_raw = v.get("caption_requires") or []
        if not isinstance(cap_raw, list) or any(not str(x).strip() or len(str(x)) > 40 for x in cap_raw):
            raise SystemExit(f"{rot}.caption_requires deve ser lista de textos curtos não vazios (ex.: Kazlic, #Kazlic)")
        item["caption_requires"] = [str(x).strip() for x in cap_raw]
        pz = v.get("postiz") or {}
        if not isinstance(pz, dict):
            raise SystemExit(f"{rot}.postiz deve ser mapa {{enabled, api_key_env, url_env}}")
        if sorted(set(pz) - {"enabled", "api_key_env", "url_env"}):
            raise SystemExit(f"{rot}.postiz campos desconhecidos: {sorted(set(pz) - {'enabled', 'api_key_env', 'url_env'})}")
        habilitado = pz.get("enabled", False)
        if type(habilitado) is not bool:
            raise SystemExit(f"{rot}.postiz.enabled deve ser true/false")
        item["postiz"] = {
            "enabled": habilitado,
            "api_key_env": _env_nome_valido(pz.get("api_key_env"), f"{rot}.postiz.api_key_env"),
            "url_env": _env_nome_valido(pz.get("url_env"), f"{rot}.postiz.url_env"),
        }
        if habilitado and not item["postiz"]["api_key_env"]:
            raise SystemExit(f"{rot}.postiz.enabled=true exige api_key_env (nome da env com a chave do Postiz próprio)")
        # submit_delay_min: atraso (só estado em disco) entre publicar e submeter
        # no CR — default 20min, teto 25 p/ deixar margem dentro da janela de 30min.
        # Ausente = 20 explícito no item (leitura uniforme); não-int/fora de 0..25 = erro nomeado.
        delay_bruto = v.get("submit_delay_min", 20)
        if type(delay_bruto) is not int or not (0 <= delay_bruto <= 25):
            raise SystemExit(f"{rot}.submit_delay_min deve ser int entre 0 e 25 (default 20; "
                             "margem dentro da janela de 30min do CR)")
        item["submit_delay_min"] = delay_bruto
        # submit_lock/submit_max_attempts: knobs do submit endurecido (instance
        # lock + teto de tentativas da fila). Ausente = True/3 explícitos no item
        # (leitura uniforme); tipo errado/fora de 1..10 = erro nomeado.
        lock_bruto = v.get("submit_lock", True)
        if type(lock_bruto) is not bool:
            raise SystemExit(f"{rot}.submit_lock deve ser true/false (default true)")
        item["submit_lock"] = lock_bruto
        tent_bruto = v.get("submit_max_attempts", 3)
        if type(tent_bruto) is not int or not (1 <= tent_bruto <= 10):
            raise SystemExit(f"{rot}.submit_max_attempts deve ser int entre 1 e 10 (default 3)")
        item["submit_max_attempts"] = tent_bruto
        out[chave.lower()] = item
    return out


def posting_profile(nome: str) -> dict:
    """Perfil de postagem declarado p/ o apelido/caminho da campanha (`posting_profiles:`,
    casado como `postiz_groups`: chave exata normalizada, senão via alias). {} = sem declaração."""
    s = load()
    perfis = s.campaigns.posting_profiles
    if not perfis:
        return {}
    chave = _norm_rel(nome)
    if chave in perfis:
        return dict(perfis[chave])
    alvo = _norm_rel(s.campaigns.aliases.get(chave, chave))
    for alias, valor in perfis.items():
        if _norm_rel(s.campaigns.aliases.get(alias, alias)) == alvo:
            return dict(valor)
    return {}


def _norm_grupo(txt: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(txt or "").lower())


def postiz_workspace(grupo: str) -> dict:
    """Workspace Postiz declarado para o grupo (nome, case-insensível); {} = legado/global.

    A chave do mapa é o NOME do grupo como configurado (`postiz.group`/`postiz_groups`) ou o
    nome do influenciador — nunca o id numérico do Postiz (que só existe dentro do workspace)."""
    chave = _norm_grupo(grupo)
    if not chave:
        return {}
    for k, v in load().campaigns.postiz_workspaces.items():
        if _norm_grupo(k) == chave:
            return dict(v)
    return {}


def tiktok_browser_do_grupo(grupo: str) -> dict:
    """Browser browse do TikTok declarado p/ o grupo (`tiktok_browsers:`, case-insensível);
    {} = sem declaração (autoposter usa o browser padrão do browse, legado)."""
    chave = _norm_grupo(grupo)
    if not chave:
        return {}
    for k, v in load().campaigns.tiktok_browsers.items():
        if _norm_grupo(k) == chave:
            return dict(v)
    return {}


def x_browser_do_grupo(grupo: str) -> dict:
    """Browser browse do X declarado p/ o grupo (`x_browsers:`, case-insensível);
    {} = sem declaração (X segue no Postiz, legado)."""
    chave = _norm_grupo(grupo)
    if not chave:
        return {}
    for k, v in load().campaigns.x_browsers.items():
        if _norm_grupo(k) == chave:
            return dict(v)
    return {}


def instagram_browser_do_grupo(grupo: str) -> dict:
    """Browser browse do Instagram declarado p/ o grupo (`instagram_browsers:`, case-insensível);
    {} = sem declaração (IG segue no Postiz ou via `posting_profiles`, legado)."""
    chave = _norm_grupo(grupo)
    if not chave:
        return {}
    for k, v in load().campaigns.instagram_browsers.items():
        if _norm_grupo(k) == chave:
            return dict(v)
    return {}


def youtube_browser_do_grupo(grupo: str) -> dict:
    """Browser browse do YouTube declarado p/ o grupo (`youtube_browsers:`, case-insensível);
    {} = sem declaração (YouTube segue no Postiz ou via `posting_profiles`, legado)."""
    chave = _norm_grupo(grupo)
    if not chave:
        return {}
    for k, v in load().campaigns.youtube_browsers.items():
        if _norm_grupo(k) == chave:
            return dict(v)
    return {}


def facebook_browser_do_grupo(grupo: str) -> dict:
    """Browser browse do Facebook declarado p/ o grupo (`facebook_browsers:`, case-insensível);
    {} = sem declaração (Facebook segue no Postiz ou via `posting_profiles`, legado)."""
    chave = _norm_grupo(grupo)
    if not chave:
        return {}
    for k, v in load().campaigns.facebook_browsers.items():
        if _norm_grupo(k) == chave:
            return dict(v)
    return {}


def _norm_rel(txt: str) -> str:
    return str(txt).strip().replace("\\", "/").strip("/").lower()


def campaign_domain(nome: str) -> str:
    """Domínio declarado em campaigns.yaml (`domains:`) para um apelido OU caminho de campanha
    (relativo à raiz de saída). Sem declaração (ou apelido desconhecido) = ``general`` (sem filtro, Q5)."""
    s = load()
    doms = s.campaigns.domains
    if not doms:
        return "general"
    chave = _norm_rel(nome)
    if chave in doms:
        return doms[chave]
    alvo = _norm_rel(s.campaigns.aliases.get(chave, chave))
    for alias, d in doms.items():
        a = _norm_rel(s.campaigns.aliases.get(alias, alias))
        if a == alvo:
            return d
    return "general"


def _mapa_por_alias(mapa: dict[str, str], nome: str) -> str:
    """Valor de `mapa` (apelido -> valor) para um apelido OU caminho relativo de campanha."""
    if not mapa:
        return ""
    s = load()
    chave = _norm_rel(nome)
    if chave in mapa:
        return mapa[chave]
    alvo = _norm_rel(s.campaigns.aliases.get(chave, chave))
    for alias, valor in mapa.items():
        if _norm_rel(s.campaigns.aliases.get(alias, alias)) == alvo:
            return valor
    return ""


def postiz_group(nome: str) -> str:
    """Grupo do Postiz declarado em campaigns.yaml (`postiz_groups:`) para um apelido/caminho; "" = sem declaração."""
    return _mapa_por_alias(load().campaigns.postiz_groups, nome)


def postiz_group_da_campanha(root: Path) -> str:
    """Grupo do Postiz da campanha dona de ``root``; fora das raízes, casa pelo nome da pasta. Sem declaração = ""."""
    s = load()
    root = Path(root)
    for r in (s.paths.raiz_saida, s.paths.raiz_legado):
        if root == r or root.is_relative_to(r):
            return postiz_group(root.relative_to(r).as_posix())
    return postiz_group(root.name)


def domain_da_campanha(root: Path) -> str:
    """Domínio da campanha dona de ``root`` (Path da raiz da campanha): resolve o caminho relativo
    dentro das raízes configuradas e cai em `campaign_domain`. Fora das raízes = ``general``."""
    s = load()
    root = Path(root)
    for r in (s.paths.raiz_saida, s.paths.raiz_legado):
        if root == r or root.is_relative_to(r):
            return campaign_domain(root.relative_to(r).as_posix())
    return campaign_domain(root.name)


def reload() -> Settings:
    """Recarrega depois de editar um YAML (ou de um teste trocar SETTINGS_ROOT)."""
    load.cache_clear()
    return load()
