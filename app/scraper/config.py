"""Configuração do tick da prateleira (``clippia/scraper-config/1``, §7.12.1).

Loader puro: lê o YAML quando existe; arquivo ausente = defaults abaixo
(documentados no código). Valor presente com tipo/faixa inválido levanta
``ScraperConfigError`` nomeando o campo (`filters.cpm_max_min_cents` etc.) —
nunca silêncio nem chute. Dinheiro em centavos inteiros, progresso em bps.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCHEMA = "clippia/scraper-config/1"

# Defaults do §7.12.1 (Q9): piso de CPM 100¢, restante ≥ $500, progresso ≤ 90%;
# orçamento total entre $5k e $100k (inclusivo) só na descoberta/criação.
DEFAULT_SEARCHES: tuple[str, ...] = ("podcast",)
DEFAULT_MAX_NEW_FOLDERS_PER_RUN = 10
DEFAULT_MAX_DETAIL_FETCHES_PER_RUN = 20
DEFAULT_MAX_REFRESH_FETCHES_PER_RUN = 30
DEFAULT_CPM_MAX_MIN_CENTS = 100
DEFAULT_BUDGET_TOTAL_MIN_CENTS = 500_000
DEFAULT_BUDGET_TOTAL_MAX_CENTS = 10_000_000
DEFAULT_BUDGET_REMAINING_MIN_CENTS = 50_000
DEFAULT_BUDGET_PROGRESS_MAX_BPS = 9_000
DEFAULT_STATUS_IN: tuple[str, ...] = ("active",)
DEFAULT_STALE_AFTER_HOURS = 3.0
# F10: idade máxima de um cadeado antes de o próximo tick assumí-lo (§7.12.2
# passo 1, "teto configurado"). Tick horário → 2h cobre um run morto sem
# esperar a janela de stale do índice.
DEFAULT_LOCK_MAX_AGE_HOURS = 2.0
# F1: adaptador live do Edge (CDP). Sem seção ``browser:`` no YAML =
# estes defaults; ``user_data_dir`` vazio = launch dedicado com o
# ``profile_dir`` do F12 (nunca o perfil principal do usuário).
DEFAULT_BROWSER_PORT = 9222
DEFAULT_BROWSER_LAUNCH = True
DEFAULT_BROWSER_STARTUP_TIMEOUT_MS = 15_000
# F12: adaptador standalone Playwright de perfil dedicado. Ausente = estes
# defaults; o perfil não existe até o primeiro ``scraper login`` (headed).
DEFAULT_BROWSER_PROFILE_DIR = "data/browser-profile"
DEFAULT_BROWSER_CHANNEL = "msedge"
DEFAULT_BROWSER_HEADLESS = True


class ScraperConfigError(ValueError):
    """Config inválida nomeada; a mensagem carrega o caminho do campo."""

    def __init__(self, campo: str, detalhe: str):
        super().__init__(f"scraper_config_invalido: {campo}: {detalhe}")
        self.campo = campo


@dataclass(frozen=True)
class ScraperConfig:
    """Buscas + tetos + filtro RF20 + relógio do tick, num valor só."""

    searches: tuple[str, ...] = DEFAULT_SEARCHES
    max_new_folders_per_run: int = DEFAULT_MAX_NEW_FOLDERS_PER_RUN
    max_detail_fetches_per_run: int = DEFAULT_MAX_DETAIL_FETCHES_PER_RUN
    max_refresh_fetches_per_run: int = DEFAULT_MAX_REFRESH_FETCHES_PER_RUN
    cpm_max_min_cents: int = DEFAULT_CPM_MAX_MIN_CENTS
    budget_total_min_cents: int = DEFAULT_BUDGET_TOTAL_MIN_CENTS
    budget_total_max_cents: int = DEFAULT_BUDGET_TOTAL_MAX_CENTS
    budget_remaining_min_cents: int = DEFAULT_BUDGET_REMAINING_MIN_CENTS
    budget_progress_max_bps: int = DEFAULT_BUDGET_PROGRESS_MAX_BPS
    status_in: tuple[str, ...] = DEFAULT_STATUS_IN
    stale_after_hours: float = DEFAULT_STALE_AFTER_HOURS
    lock_max_age_hours: float = DEFAULT_LOCK_MAX_AGE_HOURS
    browser_port: int = DEFAULT_BROWSER_PORT
    browser_user_data_dir: str = ""
    browser_edge_exe: str = ""
    browser_launch: bool = DEFAULT_BROWSER_LAUNCH
    browser_startup_timeout_ms: int = DEFAULT_BROWSER_STARTUP_TIMEOUT_MS
    browser_profile_dir: str = DEFAULT_BROWSER_PROFILE_DIR
    browser_channel: str = DEFAULT_BROWSER_CHANNEL
    browser_headless: bool = DEFAULT_BROWSER_HEADLESS
    # `collect_org.organizations` em settings/scraper.yaml: slugs/URLs crus
    # (a resolução/validação de slug vive em sources/org.py, não aqui).
    # `clippia scraper collect-org` sem argumentos roda esta lista.
    collect_organizations: tuple[str, ...] = ()


def _mapa(valor: Any, campo: str) -> dict:
    if valor is None:
        return {}
    if not isinstance(valor, dict):
        raise ScraperConfigError(campo, f"esperado mapa, veio {type(valor).__name__}")
    return valor


def _inteiro(valor: Any, campo: str, *, minimo: int, maximo: int | None = None) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ScraperConfigError(campo, f"esperado inteiro, veio {type(valor).__name__}: {valor!r}")
    if valor < minimo or (maximo is not None and valor > maximo):
        faixa = f">= {minimo}" if maximo is None else f"entre {minimo} e {maximo}"
        raise ScraperConfigError(campo, f"fora da faixa ({faixa}): {valor}")
    return valor


def _horas(valor: Any, campo: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ScraperConfigError(campo, f"esperado número > 0, veio {type(valor).__name__}: {valor!r}")
    if float(valor) <= 0:
        raise ScraperConfigError(campo, f"deve ser > 0: {valor!r}")
    return float(valor)


def _searches(valor: Any) -> tuple[str, ...]:
    if valor is None:
        return DEFAULT_SEARCHES
    if not isinstance(valor, list):
        raise ScraperConfigError("discover.searches", f"esperada lista, veio {type(valor).__name__}")
    termos: list[str] = []
    for i, item in enumerate(valor):
        campo = f"discover.searches[{i}].term"
        if not isinstance(item, dict) or not isinstance(item.get("term"), str) or not item["term"].strip():
            raise ScraperConfigError(campo, "term é obrigatório e deve ser texto não vazio")
        termo = item["term"].strip()
        if termo not in termos:
            termos.append(termo)
    return tuple(termos)


def _texto_opcional(mapa: dict, chave: str, campo: str) -> str:
    if chave not in mapa:
        return ""
    valor = mapa[chave]
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise ScraperConfigError(campo, f"esperado texto, veio {type(valor).__name__}: {valor!r}")
    return valor.strip()


def _texto_browser_playwright(mapa: dict, chave: str, campo: str,
                              padrao: str, *, obrigatorio: bool) -> str:
    """Texto do bloco F12: ausente/None = default; tipo errado = erro nomeado.

    ``profile_dir`` aceita vazio explícito (= sem perfil configurado; quem
    consome decide a recusa nomeada); ``channel`` exige texto não vazio.
    """
    if chave not in mapa or mapa[chave] is None:
        return padrao
    valor = mapa[chave]
    if not isinstance(valor, str):
        raise ScraperConfigError(campo, f"esperado texto, veio {type(valor).__name__}: {valor!r}")
    limpo = valor.strip()
    if obrigatorio and not limpo:
        raise ScraperConfigError(campo, "deve ser texto não vazio")
    return limpo


def _booleano(mapa: dict, chave: str, campo: str, atual: bool) -> bool:
    if chave not in mapa:
        return atual
    valor = mapa[chave]
    if not isinstance(valor, bool):
        raise ScraperConfigError(campo, f"esperado booleano, veio {type(valor).__name__}: {valor!r}")
    return valor


def _collect_organizations(valor: Any) -> tuple[str, ...]:
    """``collect_org.organizations``: lista de slugs/URLs ou mapas {slug|url}.

    Agência nova = 1 item aqui. Item sem texto/forma reconhecível = erro
    nomeado no campo (nunca silêncio); duplicata exata cai fora preservando
    a ordem (dedupe por slug resolvido continua na rota collect-org).
    """
    if valor is None:
        return ()
    if not isinstance(valor, list):
        raise ScraperConfigError(
            "collect_org.organizations", f"esperada lista, veio {type(valor).__name__}")
    out: list[str] = []
    for i, item in enumerate(valor):
        campo = f"collect_org.organizations[{i}]"
        if isinstance(item, str):
            texto = item.strip()
        elif isinstance(item, dict):
            texto = ""
            for chave in ("slug", "url", "organization", "org"):
                bruto = item.get(chave)
                if isinstance(bruto, str) and bruto.strip():
                    texto = bruto.strip()
                    break
                if bruto is not None and not isinstance(bruto, str):
                    raise ScraperConfigError(campo, f"{chave} deve ser texto")
        else:
            raise ScraperConfigError(campo, "esperado texto ou mapa {slug: ...}")
        if not texto:
            raise ScraperConfigError(campo, "slug/url da organização é obrigatório e não vazio")
        if texto not in out:
            out.append(texto)
    return tuple(out)


def _status_in(valor: Any) -> tuple[str, ...]:
    if valor is None:
        return DEFAULT_STATUS_IN
    if not isinstance(valor, list) or not valor:
        raise ScraperConfigError("filters.status_in", "esperada lista não vazia de textos")
    out: list[str] = []
    for item in valor:
        if not isinstance(item, str) or not item.strip():
            raise ScraperConfigError("filters.status_in", f"status inválido: {item!r}")
        limpo = item.strip()
        if limpo not in out:
            out.append(limpo)
    return tuple(out)


def load_scraper_config(path: Path | str | None = None) -> ScraperConfig:
    """Lê ``settings/scraper.yaml``; ausente (ou ``path=None``) = defaults."""
    padrao = ScraperConfig()
    if path is None:
        return padrao
    caminho = Path(path)
    if not caminho.is_file():
        return padrao
    try:
        import yaml

        dados = yaml.safe_load(caminho.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise ScraperConfigError("raiz", f"YAML ilegível em {caminho}: {exc}") from exc
    if dados is None:
        return padrao
    if not isinstance(dados, dict):
        raise ScraperConfigError("raiz", f"esperado mapa no topo, veio {type(dados).__name__}")
    schema = dados.get("schema")
    if schema is not None and schema != SCHEMA:
        raise ScraperConfigError("schema", f"esperado {SCHEMA!r}, veio {schema!r}")

    discover = _mapa(dados.get("discover"), "discover")
    collect_org = _mapa(dados.get("collect_org"), "collect_org")
    filters = _mapa(dados.get("filters"), "filters")
    tick = _mapa(dados.get("tick"), "tick")
    browser = _mapa(dados.get("browser"), "browser")

    def inteiro(mapa: dict, chave: str, campo: str, atual: int, *,
                minimo: int = 0, maximo: int | None = None) -> int:
        return _inteiro(mapa[chave], campo, minimo=minimo, maximo=maximo) if chave in mapa else atual

    budget_total_min_cents = inteiro(
        filters, "budget_total_min_cents", "filters.budget_total_min_cents",
        padrao.budget_total_min_cents)
    budget_total_max_cents = inteiro(
        filters, "budget_total_max_cents", "filters.budget_total_max_cents",
        padrao.budget_total_max_cents)
    if budget_total_min_cents > budget_total_max_cents:
        raise ScraperConfigError(
            "filters.budget_total_min_cents",
            f"maior que filters.budget_total_max_cents "
            f"({budget_total_max_cents}): {budget_total_min_cents}")

    return ScraperConfig(
        searches=_searches(discover.get("searches")),
        max_new_folders_per_run=inteiro(
            discover, "max_new_folders_per_run", "discover.max_new_folders_per_run", padrao.max_new_folders_per_run),
        max_detail_fetches_per_run=inteiro(
            discover, "max_detail_fetches_per_run", "discover.max_detail_fetches_per_run", padrao.max_detail_fetches_per_run),
        max_refresh_fetches_per_run=inteiro(
            discover, "max_refresh_fetches_per_run", "discover.max_refresh_fetches_per_run", padrao.max_refresh_fetches_per_run),
        cpm_max_min_cents=inteiro(
            filters, "cpm_max_min_cents", "filters.cpm_max_min_cents", padrao.cpm_max_min_cents),
        budget_total_min_cents=budget_total_min_cents,
        budget_total_max_cents=budget_total_max_cents,
        budget_remaining_min_cents=inteiro(
            filters, "budget_remaining_min_cents", "filters.budget_remaining_min_cents", padrao.budget_remaining_min_cents),
        budget_progress_max_bps=inteiro(
            filters, "budget_progress_max_bps", "filters.budget_progress_max_bps",
            padrao.budget_progress_max_bps, minimo=0, maximo=10_000),
        status_in=_status_in(filters.get("status_in")),
        stale_after_hours=_horas(tick["stale_after_hours"], "tick.stale_after_hours")
        if "stale_after_hours" in tick else padrao.stale_after_hours,
        lock_max_age_hours=_horas(tick["lock_max_age_hours"], "tick.lock_max_age_hours")
        if "lock_max_age_hours" in tick else padrao.lock_max_age_hours,
        browser_port=inteiro(
            browser, "port", "browser.port", padrao.browser_port, minimo=1, maximo=65_535),
        browser_user_data_dir=_texto_opcional(browser, "user_data_dir", "browser.user_data_dir"),
        browser_edge_exe=_texto_opcional(browser, "edge_exe", "browser.edge_exe"),
        browser_launch=_booleano(browser, "launch", "browser.launch", padrao.browser_launch),
        browser_startup_timeout_ms=inteiro(
            browser, "startup_timeout_ms", "browser.startup_timeout_ms",
            padrao.browser_startup_timeout_ms, minimo=1, maximo=120_000),
        browser_profile_dir=_texto_browser_playwright(
            browser, "profile_dir", "browser.profile_dir",
            padrao.browser_profile_dir, obrigatorio=False),
        browser_channel=_texto_browser_playwright(
            browser, "channel", "browser.channel",
            padrao.browser_channel, obrigatorio=True),
        browser_headless=_booleano(browser, "headless", "browser.headless", padrao.browser_headless),
        collect_organizations=_collect_organizations(collect_org.get("organizations")),
    )
