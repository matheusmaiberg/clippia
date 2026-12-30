"""Configuração do tick da prateleira (``clippia/scraper-config/1``, §7.12.1).

Loader puro: lê o YAML quando existe; arquivo ausente = defaults abaixo
(documentados no código). Valor presente com tipo/faixa inválido levanta
``ScraperConfigError`` nomeando o campo (`filters.cpm_max_min_cents` etc.) —
nunca silêncio nem chute. Dinheiro em centavos inteiros, progresso em bps.
"""
from __future__ import annotations

from dataclasses import dataclass, field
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
# F1 aquecimento: plano puro por conta (warmup-plan/1); seção ausente =
# desligado/vazio. Defaults conservadores (§7.2 do PRD aquecimento-contas).
WARMUP_PLATAFORMAS: tuple[str, ...] = ("tiktok", "instagram", "youtube", "x")


@dataclass(frozen=True)
class WarmupFaixas:
    """Faixas de sorteio do aquecimento (§7.2): pares [min, max] em segundos."""

    gap_entre_acoes_s: tuple[int, int] = (6, 40)
    dwell_watch_s: tuple[int, int] = (15, 90)
    dwell_scroll_s: tuple[int, int] = (3, 12)
    duracao_sessao_min_s: tuple[int, int] = (480, 900)


@dataclass(frozen=True)
class WarmupTetos:
    """Tetos globais do aquecimento (§7.2, RF13); defaults conservadores."""

    max_sessoes_dia: int = 1
    gap_min_horas_entre_sessoes: int = 20
    dias_descanso_prob: float = 0.15
    max_like_sessao: int = 1
    max_follow_sessao: int = 1
    cooldown_like_h: int = 72
    cooldown_follow_h: int = 8760


# Alias descritivo do bloco `tetos_globais:` na config.
WarmupTetosGlobais = WarmupTetos


@dataclass(frozen=True)
class WarmupComentarios:
    """Comentários F2b (§7.7): nasce desligado; tetos próprios por conta."""

    enabled: bool = False
    max_por_sessao: int = 1
    max_por_dia: int = 1
    cooldown_alvo_h: int = 168
    reply_so_criador_ou_pinado: bool = True
    max_comentarios_contexto: int = 10
    validade_rascunho_h: int = 24
    dwell_ler_comentarios_s: tuple[int, int] = (20, 60)


@dataclass(frozen=True)
class WarmupAlvo:
    """Um alvo oficial da allowlist de uma conta de aquecimento."""

    handle: str = ""
    url: str = ""


@dataclass(frozen=True)
class WarmupConta:
    """Conta aquecível: trava browser+username (RF1) e allowlist de oficiais."""

    plataforma: str = ""
    browser: str = ""
    username_esperado: str = ""
    enabled: bool = True
    allowlist: tuple[WarmupAlvo, ...] = ()


@dataclass(frozen=True)
class WarmupConfig:
    """Seção ``warmup:`` inteira; ausente no YAML = desligada/sem contas."""

    enabled: bool = False
    passivo_pct: int = 80
    faixas: WarmupFaixas = field(default_factory=WarmupFaixas)
    tetos_globais: WarmupTetos = field(default_factory=WarmupTetos)
    comentarios: WarmupComentarios = field(default_factory=WarmupComentarios)
    contas: dict[str, WarmupConta] = field(default_factory=dict)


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
    # `warmup:` (aquecimento de contas, §7.2): ausente = desligado/sem contas.
    warmup: WarmupConfig = field(default_factory=WarmupConfig)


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


def _rejeitar_desconhecidos(mapa: dict, permitidos: set[str], prefixo: str) -> None:
    for chave in sorted(mapa, key=str):
        if chave not in permitidos:
            raise ScraperConfigError(f"{prefixo}.{chave}", "campo desconhecido")


def _faixa_warmup(valor: Any, campo: str) -> tuple[int, int]:
    """Faixa [min, max] de inteiros com 0 < min <= max; tipo errado = erro."""
    if not isinstance(valor, (list, tuple)) or len(valor) != 2:
        raise ScraperConfigError(campo, f"esperada faixa [min, max] de 2 inteiros, veio {valor!r}")
    lo = _inteiro(valor[0], campo, minimo=1)
    hi = _inteiro(valor[1], campo, minimo=1)
    if lo > hi:
        raise ScraperConfigError(campo, f"mínimo maior que o máximo: [{lo}, {hi}]")
    return (lo, hi)


def _probabilidade(valor: Any, campo: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ScraperConfigError(campo, f"esperado número entre 0 e 1, veio {type(valor).__name__}: {valor!r}")
    prob = float(valor)
    if not 0.0 <= prob <= 1.0:
        raise ScraperConfigError(campo, f"fora da faixa (entre 0 e 1): {valor!r}")
    return prob


def _texto_obrigatorio(mapa: dict, chave: str, campo: str) -> str:
    valor = mapa.get(chave)
    if not isinstance(valor, str) or not valor.strip():
        raise ScraperConfigError(campo, "é obrigatório e deve ser texto não vazio")
    return valor.strip()


def _warmup_de(valor: Any) -> WarmupConfig:
    """Seção ``warmup:`` (§7.2): ausente = desligada/vazia; inválida = erro nomeado."""
    mapa = _mapa(valor, "warmup")
    _rejeitar_desconhecidos(
        mapa, {"enabled", "passivo_pct", "faixas", "tetos_globais", "comentarios", "contas"},
        "warmup")
    padrao = WarmupConfig()

    def inteiro(m: dict, chave: str, campo: str, atual: int) -> int:
        return _inteiro(m[chave], campo, minimo=0) if chave in m else atual

    faixas_mapa = _mapa(mapa.get("faixas"), "warmup.faixas")
    _rejeitar_desconhecidos(
        faixas_mapa,
        {"gap_entre_acoes_s", "dwell_watch_s", "dwell_scroll_s", "duracao_sessao_min_s"},
        "warmup.faixas")

    def faixa(m: dict, chave: str, campo: str, atual: tuple[int, int]) -> tuple[int, int]:
        return _faixa_warmup(m[chave], campo) if chave in m else atual

    tetos_mapa = _mapa(mapa.get("tetos_globais"), "warmup.tetos_globais")
    _rejeitar_desconhecidos(
        tetos_mapa,
        {"max_sessoes_dia", "gap_min_horas_entre_sessoes", "dias_descanso_prob",
         "max_like_sessao", "max_follow_sessao", "cooldown_like_h", "cooldown_follow_h"},
        "warmup.tetos_globais")
    com_mapa = _mapa(mapa.get("comentarios"), "warmup.comentarios")
    _rejeitar_desconhecidos(
        com_mapa,
        {"enabled", "max_por_sessao", "max_por_dia", "cooldown_alvo_h",
         "reply_so_criador_ou_pinado", "max_comentarios_contexto",
         "validade_rascunho_h", "dwell_ler_comentarios_s"},
        "warmup.comentarios")

    contas_raw = mapa.get("contas")
    if contas_raw is None:
        contas_raw = {}
    if not isinstance(contas_raw, dict):
        raise ScraperConfigError(
            "warmup.contas", f"esperado mapa de contas, veio {type(contas_raw).__name__}")
    contas: dict[str, WarmupConta] = {}
    for conta_id, bruto in contas_raw.items():
        if not isinstance(conta_id, str) or not conta_id.strip():
            raise ScraperConfigError("warmup.contas", "id de conta deve ser texto não vazio")
        campo_conta = f"warmup.contas.{conta_id.strip()}"
        conta_mapa = _mapa(bruto, campo_conta)
        _rejeitar_desconhecidos(
            conta_mapa,
            {"plataforma", "browser", "username_esperado", "enabled", "allowlist"},
            campo_conta)
        plataforma = _texto_obrigatorio(conta_mapa, "plataforma", f"{campo_conta}.plataforma").lower()
        if plataforma not in WARMUP_PLATAFORMAS:
            raise ScraperConfigError(
                f"{campo_conta}.plataforma",
                f"esperado uma de {WARMUP_PLATAFORMAS}, veio {plataforma!r}")
        if "allowlist" not in conta_mapa:
            raise ScraperConfigError(f"{campo_conta}.allowlist", "allowlist é obrigatória e não vazia")
        allowlist_raw = conta_mapa["allowlist"]
        if not isinstance(allowlist_raw, list) or not allowlist_raw:
            raise ScraperConfigError(
                f"{campo_conta}.allowlist", "esperada lista não vazia de {handle, url}")
        alvos: list[WarmupAlvo] = []
        for i, item in enumerate(allowlist_raw):
            campo_item = f"{campo_conta}.allowlist[{i}]"
            if not isinstance(item, dict):
                raise ScraperConfigError(campo_item, "esperado mapa {handle, url}")
            _rejeitar_desconhecidos(item, {"handle", "url"}, campo_item)
            alvos.append(WarmupAlvo(
                handle=_texto_obrigatorio(item, "handle", f"{campo_item}.handle"),
                url=_texto_obrigatorio(item, "url", f"{campo_item}.url"),
            ))
        contas[conta_id.strip()] = WarmupConta(
            plataforma=plataforma,
            browser=_texto_obrigatorio(conta_mapa, "browser", f"{campo_conta}.browser"),
            username_esperado=_texto_obrigatorio(
                conta_mapa, "username_esperado", f"{campo_conta}.username_esperado"),
            enabled=_booleano(conta_mapa, "enabled", f"{campo_conta}.enabled", True),
            allowlist=tuple(alvos),
        )

    return WarmupConfig(
        enabled=_booleano(mapa, "enabled", "warmup.enabled", padrao.enabled),
        passivo_pct=inteiro(mapa, "passivo_pct", "warmup.passivo_pct", padrao.passivo_pct)
        if "passivo_pct" not in mapa else _inteiro(
            mapa["passivo_pct"], "warmup.passivo_pct", minimo=0, maximo=100),
        faixas=WarmupFaixas(
            gap_entre_acoes_s=faixa(
                faixas_mapa, "gap_entre_acoes_s", "warmup.faixas.gap_entre_acoes_s",
                padrao.faixas.gap_entre_acoes_s),
            dwell_watch_s=faixa(
                faixas_mapa, "dwell_watch_s", "warmup.faixas.dwell_watch_s",
                padrao.faixas.dwell_watch_s),
            dwell_scroll_s=faixa(
                faixas_mapa, "dwell_scroll_s", "warmup.faixas.dwell_scroll_s",
                padrao.faixas.dwell_scroll_s),
            duracao_sessao_min_s=faixa(
                faixas_mapa, "duracao_sessao_min_s", "warmup.faixas.duracao_sessao_min_s",
                padrao.faixas.duracao_sessao_min_s),
        ),
        tetos_globais=WarmupTetos(
            max_sessoes_dia=inteiro(
                tetos_mapa, "max_sessoes_dia", "warmup.tetos_globais.max_sessoes_dia",
                padrao.tetos_globais.max_sessoes_dia),
            gap_min_horas_entre_sessoes=inteiro(
                tetos_mapa, "gap_min_horas_entre_sessoes",
                "warmup.tetos_globais.gap_min_horas_entre_sessoes",
                padrao.tetos_globais.gap_min_horas_entre_sessoes),
            dias_descanso_prob=_probabilidade(
                tetos_mapa["dias_descanso_prob"], "warmup.tetos_globais.dias_descanso_prob")
            if "dias_descanso_prob" in tetos_mapa else padrao.tetos_globais.dias_descanso_prob,
            max_like_sessao=inteiro(
                tetos_mapa, "max_like_sessao", "warmup.tetos_globais.max_like_sessao",
                padrao.tetos_globais.max_like_sessao),
            max_follow_sessao=inteiro(
                tetos_mapa, "max_follow_sessao", "warmup.tetos_globais.max_follow_sessao",
                padrao.tetos_globais.max_follow_sessao),
            cooldown_like_h=inteiro(
                tetos_mapa, "cooldown_like_h", "warmup.tetos_globais.cooldown_like_h",
                padrao.tetos_globais.cooldown_like_h),
            cooldown_follow_h=inteiro(
                tetos_mapa, "cooldown_follow_h", "warmup.tetos_globais.cooldown_follow_h",
                padrao.tetos_globais.cooldown_follow_h),
        ),
        comentarios=WarmupComentarios(
            enabled=_booleano(
                com_mapa, "enabled", "warmup.comentarios.enabled",
                padrao.comentarios.enabled),
            max_por_sessao=inteiro(
                com_mapa, "max_por_sessao", "warmup.comentarios.max_por_sessao",
                padrao.comentarios.max_por_sessao),
            max_por_dia=inteiro(
                com_mapa, "max_por_dia", "warmup.comentarios.max_por_dia",
                padrao.comentarios.max_por_dia),
            cooldown_alvo_h=inteiro(
                com_mapa, "cooldown_alvo_h", "warmup.comentarios.cooldown_alvo_h",
                padrao.comentarios.cooldown_alvo_h),
            reply_so_criador_ou_pinado=_booleano(
                com_mapa, "reply_so_criador_ou_pinado",
                "warmup.comentarios.reply_so_criador_ou_pinado",
                padrao.comentarios.reply_so_criador_ou_pinado),
            max_comentarios_contexto=inteiro(
                com_mapa, "max_comentarios_contexto",
                "warmup.comentarios.max_comentarios_contexto",
                padrao.comentarios.max_comentarios_contexto),
            validade_rascunho_h=inteiro(
                com_mapa, "validade_rascunho_h", "warmup.comentarios.validade_rascunho_h",
                padrao.comentarios.validade_rascunho_h),
            dwell_ler_comentarios_s=faixa(
                com_mapa, "dwell_ler_comentarios_s",
                "warmup.comentarios.dwell_ler_comentarios_s",
                padrao.comentarios.dwell_ler_comentarios_s),
        ),
        contas=contas,
    )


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
        warmup=_warmup_de(dados.get("warmup")),
    )
