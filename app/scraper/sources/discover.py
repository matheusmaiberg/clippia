"""Listagem discover do CR (F10 + fix round 1): API primária, embedded fallback.

Recon ao vivo: o HTML inicial de ``/c/discover`` não traz payloads dos cards —
eles vêm de ``POST /api/campaign/campaigns/discover/search`` (`coletar_discover`,
via porta `fetch_json`). O caminho embedded (`montar_cards`) fica como
fallback nomeado: casa TODAS as entradas ``campaigns/discover-card`` do HTML
(nunca só a última) com os links — identidade e agrupado vêm do LINK (UUID do
caminho; ``group``/``match`` na URL); o payload casa pelo id. Card agrupado
tem os números do grupo — por desenho eles NUNCA viram campos canônicos aqui
(ficam ``None`` e exigem detalhe antes de qualquer decisão de
filtro/criação). Card vindo da API não traz group/match: é candidato próprio
pelos campos dele, e o detalhe de criação confirma.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence
from urllib.parse import parse_qs, parse_qsl, quote_plus, urlencode, urlparse, urlunparse

from ..parse.campaign import cpm_max_rate_cents, map_status
from ..parse.embedded import extract_queries, normalize_queries
from ..ports import BrowserProvider

DEFAULT_BASE_URL = "https://contentrewards.com"
_UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
_LINK_PARAMS_TO_DROP = {"ouid"}


@dataclass(frozen=True)
class DiscoverCard:
    """Folha leve da listagem: identidade pelo UUID do caminho, nunca Campaign.

    Campos canônicos (``cpm_max_rate_cents``/``budget_*``/``status``) só são
    preenchidos a partir do payload embutido de card NÃO agrupado; ausente no
    payload = ``None`` (quem decide é o tick: detalhe conta no teto).
    """

    external_id: str
    url: str
    title: str
    grouped: bool = False
    match_id: str | None = None
    cpm_max_rate_cents: int | None = None
    budget_total_cents: int | None = None
    budget_spent_cents: int | None = None
    budget_remaining_cents: int | None = None
    budget_progress_bps: int | None = None
    status: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass
class DiscoverListing:
    cards: list[DiscoverCard] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def sanitize_links(links) -> list[dict[str, str]]:
    """Remove identificadores de viewer (``ouid``) antes de snapshot/parse."""
    out: list[dict[str, str]] = []
    for link in links:
        href = str(link.get("href", "")).strip()
        if href:
            parsed = urlparse(href)
            if parsed.query:
                pairs = [
                    (k, v)
                    for k, v in parse_qsl(parsed.query, keep_blank_values=True)
                    if k.lower() not in _LINK_PARAMS_TO_DROP
                ]
                href = urlunparse(parsed._replace(query=urlencode(pairs)))
        out.append({"href": href, "text": str(link.get("text", ""))})
    return out


def canonical_campaign_url(external_id: str, base_url: str = DEFAULT_BASE_URL) -> str:
    return f"{base_url.rstrip('/')}/c/campaigns/{external_id}"


def external_id_from_url(url: str) -> str | None:
    match = _UUID_RE.search(urlparse(url).path)
    return match.group(0) if match else None


def _id_do_payload(dados: Mapping[str, Any]) -> str | None:
    for chave in ("id", "campaignId", "campaign_id"):
        valor = dados.get(chave)
        if isinstance(valor, str) and valor.strip():
            achado = _UUID_RE.search(valor)
            return achado.group(0) if achado else valor.strip()
    for chave in ("url", "href", "canonicalUrl", "canonical_url"):
        valor = dados.get(chave)
        if isinstance(valor, str) and valor.strip():
            achado = _UUID_RE.search(urlparse(valor).path or valor)
            if achado:
                return achado.group(0)
    return None


def _campos_do_payload(dados: Mapping[str, Any]) -> dict[str, Any]:
    """Campos canônicos de UM discover-card (só card simples chega aqui)."""
    avisos: list[str] = []
    normalizado = normalize_queries(
        {"campaigns/detail": [dados], "campaigns/discover-card": [dados]}, warnings=avisos)
    total = spent = restante = None
    if normalizado.budget is not None:
        total = normalizado.budget.total_cents
        spent = normalizado.budget.spent_cents
        restante = total - spent
    progresso = normalizado.metrics.get("budget_progress_bps")
    if progresso is None and total is not None and spent is not None and total > 0:
        progresso = spent * 10_000 // total
    bruto = dados.get("status")
    status = map_status(bruto) if isinstance(bruto, str) and bruto.strip() else None
    return {
        "cpm_max_rate_cents": cpm_max_rate_cents(
            dados, {}, [row.cpm_cents for row in normalizado.payout]),
        "budget_total_cents": total,
        "budget_spent_cents": spent,
        "budget_remaining_cents": restante,
        "budget_progress_bps": progresso,
        "status": status,
    }


def montar_cards(html: str, links: Sequence[Mapping[str, str]], *,
                 base_url: str = DEFAULT_BASE_URL) -> DiscoverListing:
    """Casa links (identidade/grouped) com TODOS os discover-cards do HTML."""
    listing = DiscoverListing()
    base: dict[str, DiscoverCard] = {}
    ordem: list[str] = []
    for link in sanitize_links(links):
        href = str(link.get("href", "")).strip()
        if not href:
            continue
        external_id = external_id_from_url(href)
        if not external_id or external_id in base:
            continue  # 1ª ocorrência vence (link simples ou agrupado)
        parsed = urlparse(href)
        params = parse_qs(parsed.query, keep_blank_values=True)
        match_values = params.get("match") or []
        grouped = "group" in params or bool(match_values) or "/group/" in parsed.path
        base[external_id] = DiscoverCard(
            external_id=external_id,
            url=canonical_campaign_url(external_id, base_url),
            title=str(link.get("text", "")).strip(),
            grouped=grouped,
            match_id=match_values[0] if match_values else None,
        )
        ordem.append(external_id)

    payloads = extract_queries(html).get("campaigns/discover-card", []) if html else []
    enriquecidos: dict[str, DiscoverCard] = {}
    for dados in payloads:
        if not isinstance(dados, Mapping):
            continue
        pid = _id_do_payload(dados)
        if not pid:
            listing.warnings.append("discover_card_sem_id")
            continue
        if pid not in base:
            # Link é a autoridade de identidade/grouped; payload órfão não vira card.
            listing.warnings.append(f"discover_card_sem_link:{pid}")
            continue
        if pid in enriquecidos:
            listing.warnings.append(f"discover_card_duplicado:{pid}")
            continue
        card = base[pid]
        if card.grouped:
            enriquecidos[pid] = DiscoverCard(
                external_id=card.external_id, url=card.url, title=card.title,
                grouped=True, match_id=card.match_id,
                warnings=("group_match_divergente",),
            )
            continue
        campos = _campos_do_payload(dados)
        titulo_payload = dados.get("name") or dados.get("title")
        enriquecidos[pid] = DiscoverCard(
            external_id=card.external_id, url=card.url,
            title=card.title or (str(titulo_payload).strip() if isinstance(titulo_payload, str) else ""),
            grouped=False, match_id=card.match_id,
            cpm_max_rate_cents=campos["cpm_max_rate_cents"],
            budget_total_cents=campos["budget_total_cents"],
            budget_spent_cents=campos["budget_spent_cents"],
            budget_remaining_cents=campos["budget_remaining_cents"],
            budget_progress_bps=campos["budget_progress_bps"],
            status=campos["status"],
        )
    listing.cards = [enriquecidos.get(cid, base[cid]) for cid in ordem]
    return listing


class DiscoverUnavailable(RuntimeError):
    """Descoberta sem fonte de cards: API indisponível/inválida E embedded vazio.

    Nunca zero silencioso (fix round 1): o tick registra a falha nomeada no
    run em vez de fingir que a listagem veio vazia.
    """

    code = "discover_indisponivel"


def _codigo(exc: BaseException) -> str:
    return str(getattr(exc, "code", "") or type(exc).__name__)


def _cards_da_api(resposta: Any, base_url: str) -> DiscoverListing | None:
    """Mapeia ``{data:{results:[{campaign:{...}}]}}`` pelos campos canônicos F2.

    O objeto `campaign` da API traz `budgetCents`/`cpmMaxRateCents` no topo e
    `metrics{budgetSpentCents,budgetProgressBps,...}` aninhado — os mesmos
    nomes que `_campos_do_payload` já lê do detalhe. A API não traz
    group/match: resultado é candidato próprio (grouped=False); o detalhe de
    criação confirma os números antes da pasta nascer.
    """
    if not isinstance(resposta, Mapping):
        return None
    dados = resposta.get("data")
    resultados = dados.get("results") if isinstance(dados, Mapping) else None
    if not isinstance(resultados, list):
        return None
    listing = DiscoverListing()
    vistos: set[str] = set()
    for item in resultados:
        campanha = item.get("campaign") if isinstance(item, Mapping) else None
        if not isinstance(campanha, Mapping):
            listing.warnings.append("discover_resultado_sem_campaign")
            continue
        external_id = _id_do_payload(campanha)
        if not external_id:
            listing.warnings.append("discover_resultado_sem_id")
            continue
        if external_id in vistos:
            listing.warnings.append(f"discover_card_duplicado:{external_id}")
            continue
        vistos.add(external_id)
        campos = _campos_do_payload(campanha)
        titulo = campanha.get("name") or campanha.get("title") or ""
        listing.cards.append(DiscoverCard(
            external_id=external_id,
            url=canonical_campaign_url(external_id, base_url),
            title=str(titulo).strip() if isinstance(titulo, str) else "",
            grouped=False,
            cpm_max_rate_cents=campos["cpm_max_rate_cents"],
            budget_total_cents=campos["budget_total_cents"],
            budget_spent_cents=campos["budget_spent_cents"],
            budget_remaining_cents=campos["budget_remaining_cents"],
            budget_progress_bps=campos["budget_progress_bps"],
            status=campos["status"],
        ))
    return listing


def coletar_discover(
    provider: BrowserProvider,
    term: str,
    *,
    base_url: str = DEFAULT_BASE_URL,
    timeout_ms: int = 30_000,
) -> DiscoverListing:
    """Descoberta primária via API de busca; embedded vira fallback nomeado.

    Recon ao vivo (fix round 1): o HTML inicial de `/c/discover` NÃO traz os
    payloads dos cards — eles vêm de `POST /api/campaign/campaigns/discover/search`
    na sessão logada. Sequência: navega a página p/ sessão/esquenta, espera o
    texto real da busca com timeout curto quando o provider expõe
    `wait_for_text` (falha/timeout é tolerada — o `fetch_json` dispensa o DOM,
    ruling registrado aqui), depois POST na API pelos `fetch_json`. Sem
    provider capaz ou com a API falhando, cai p/ o caminho embedded/link
    (`montar_cards`) com warning `discover_fallback_embedded`; se o fallback
    também vier vazio, levanta `DiscoverUnavailable` (nunca zero silencioso).
    """
    base = base_url.rstrip("/")
    url = f"{base}/c/discover?q={quote_plus(term)}"
    provider.navigate(url, timeout_ms=timeout_ms)
    provider.wait_for("body", timeout_ms=timeout_ms)
    try:
        provider.wait_for_text(
            ("Campaigns", "Campanhas", "campaigns", "campanhas"),
            timeout_ms=min(timeout_ms, 5_000),
        )
    except Exception:
        pass  # timeout curto/texto ausente: a API abaixo não depende do DOM

    avisos_api: list[str] = []
    fetch_json = getattr(provider, "fetch_json", None)
    if callable(fetch_json):
        payload = {
            "presets": {
                "categories": [], "contentTags": [], "numeric": [],
                "payoutTypes": [], "platforms": [],
            },
            "query": term,
        }
        try:
            listing_api = _cards_da_api(
                fetch_json(f"{base}/api/campaign/campaigns/discover/search", payload), base)
        except Exception as exc:
            avisos_api.append(f"discover_api_falhou:{_codigo(exc)}")
            listing_api = None
        if listing_api is not None:
            return listing_api
        if not avisos_api:
            avisos_api.append("discover_api_resposta_invalida")
    else:
        avisos_api.append("discover_api_falhou:fetch_json_ausente")

    listing = montar_cards(provider.html(), provider.links(), base_url=base)
    listing.warnings = avisos_api + ["discover_fallback_embedded"] + listing.warnings
    if not listing.cards:
        raise DiscoverUnavailable(
            f"descoberta sem cards p/ {term!r}: API indisponível/inválida "
            f"({'; '.join(avisos_api)}) e fallback embedded vazio"
        )
    return listing
