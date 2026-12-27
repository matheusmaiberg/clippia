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
    # Mapa opcional grupo do Postiz -> workspace próprio {email, api_key_env[, tiktok_username]}.
    # Sem entrada = legado (credencial Postiz global). Chave nunca mora no YAML: só o NOME da env.
    postiz_workspaces: dict[str, dict] = field(default_factory=dict)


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
                     postiz_workspaces=_postiz_workspaces_campanhas(campaigns))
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
        desconhecidos = sorted(set(v) - {"email", "api_key_env", "tiktok_username"})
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
        out[grupo.lower()] = item
    return out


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
