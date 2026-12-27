"""Listagem de campanhas de uma organização do CR (rota ``collect-org``).

Fonte primária (recon ao vivo 2026-12-23, página ``/reach``): a API
``GET /api/campaign/campaigns?organizationId=<uuid>&limit=100[&cursor=...]``
devolve TODAS as campanhas da organização (ativas e pausadas; na Reach,
110 itens em 2 páginas — superset dos 80 links renderizados na página, que
mostra "Showing 80 of 108 public campaigns"). O ``organizationId`` vem do
fragmento RSC embutido no HTML da página da org (``"handle":"<slug>"`` …
``"organizationId":"<uuid>"``), nunca de chute pela URL.

Sem ``fetch_json``/sem ``organizationId`` no HTML, o fallback nomeado são
os links ``/c/campaigns/<uuid>`` renderizados (padrão ``montar_cards`` da
descoberta): lista pode vir menor que o total público — o chamador recebe
``public_total``/``launched`` p/ o relatório divergir explicitamente.
Nunca zero silencioso: listagem vazia levanta ``OrgUnavailable``.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import parse_qs, quote, urlparse

from core.ids import UUID_RE as _UUID_RE
from core.ids import external_id_from_url

from ..parse.campaign import map_status
from ..ports import BrowserProvider
from .discover import canonical_campaign_url, sanitize_links

DEFAULT_BASE_URL = "https://contentrewards.com"
_ORG_PAGE_SIZE = 100
_MAX_PAGES = 50
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_HANDLE_RE = re.compile(r'handle\\?":\s*\\?"([^"\\]{1,80})')
_ORG_ID_RE = re.compile(r'organizationId\\?":\s*\\?"([0-9a-fA-F-]{36})')
_TOTAL_PUBLICO_RES = (
    re.compile(r"Showing\s+[\d.,]+\s+of\s+([\d.,]+)\s+public campaigns", re.I),
    re.compile(r"Mostrando\s+[\d.,]+\s+de\s+([\d.,]+)\s+campanhas\s+p[úu]blicas", re.I),
)


class OrgUnavailable(RuntimeError):
    """Organização sem fonte de campanhas: API indisponível E links vazios."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class OrgCampaignRef:
    """Folha leve da listagem da org: identidade + título/status da listagem."""

    external_id: str
    url: str
    title: str = ""
    status: str | None = None


@dataclass
class OrgListing:
    slug: str
    url: str
    refs: list[OrgCampaignRef] = field(default_factory=list)
    source: str = ""  # "api" | "links"
    organization_id: str | None = None
    campaigns_launched: int | None = None
    public_total: int | None = None
    warnings: list[str] = field(default_factory=list)


def resolver_org_target(target: str, base_url: str = DEFAULT_BASE_URL) -> tuple[str, str]:
    """(slug, URL da página da org) de slug puro ou URL CR; inválido = ValueError nomeado.

    Aceita ``reach``, ``/reach``, ``https://contentrewards.com/reach`` e a
    forma ``/c/reach`` (mesma página logada). Recusa URL de campanha
    (``/c/campaigns/<uuid>`` — isso é rota do ``collect``), host estranho,
    caminho com mais de um segmento e qualquer coisa fora do slug simples.
    """
    bruto = str(target or "").strip()
    if not bruto:
        raise ValueError("org_invalido: alvo vazio (slug ou URL da organização)")
    parsed = urlparse(bruto)
    if parsed.scheme or parsed.netloc:
        host = (parsed.hostname or "").lower()
        base_host = (urlparse(base_url).hostname or "").lower()
        if host != base_host:
            raise ValueError(f"org_invalido: host fora do Content Rewards: {bruto!r}")
        caminho = parsed.path
    else:
        caminho = bruto.split("?", 1)[0].split("#", 1)[0]
    segmentos = [s for s in caminho.strip("/").split("/") if s]
    if segmentos[:1] == ["c"]:
        segmentos = segmentos[1:]
    if len(segmentos) != 1:
        raise ValueError(
            f"org_invalido: esperado slug de organização (1 segmento), veio {bruto!r}")
    slug = segmentos[0].strip().lower()
    if not _SLUG_RE.fullmatch(slug) or slug == "campaigns":
        raise ValueError(f"org_invalido: slug de organização inválido: {bruto!r}")
    return slug, f"{base_url.rstrip('/')}/{slug}"


def extrair_organization_id(html: str, slug: str) -> str | None:
    """UUID da org do fragmento RSC: janela após ``"handle":"<slug>"``.

    Aceita a forma crua e a escapada de string JS/RSC (``\\"handle\\":\\"x\\"``);
    a janela de 600 chars depois do handle casa o objeto da org sem varrer o
    HTML inteiro por regex solta. Sem handle casado = ``None`` (fallback).
    """
    if not html:
        return None
    for match in _HANDLE_RE.finditer(html):
        if match.group(1).strip().lower() != slug:
            continue
        achado = _ORG_ID_RE.search(html, match.end(), match.end() + 600)
        if achado:
            return achado.group(1).lower()
    return None


def extrair_public_total(texto: str) -> int | None:
    """Total público anunciado ("Showing 80 of 108 public campaigns"), en/pt."""
    for padrao in _TOTAL_PUBLICO_RES:
        match = padrao.search(texto or "")
        if match:
            digitos = re.sub(r"[^\d]", "", match.group(1))
            if digitos:
                return int(digitos)
    return None


def extrair_launched(html: str, slug: str) -> int | None:
    """``campaignsLaunched`` do mesmo fragmento RSC da org (best-effort)."""
    if not html:
        return None
    for match in _HANDLE_RE.finditer(html):
        if match.group(1).strip().lower() != slug:
            continue
        janela = html[max(0, match.start() - 200):match.end() + 600]
        achado = re.search(r'campaignsLaunched\\?":\s*\\?"?(\d+)', janela)
        if achado:
            return int(achado.group(1))
    return None


def refs_dos_links(links: Sequence[Mapping[str, str]], slug: str, *,
                   base_url: str = DEFAULT_BASE_URL) -> list[OrgCampaignRef]:
    """Dedupe dos links de campanha renderizados (1ª ocorrência vence)."""
    refs: list[OrgCampaignRef] = []
    vistos: set[str] = set()
    for link in sanitize_links(links):
        external_id = external_id_from_url(str(link.get("href", "")).strip())
        if not external_id or external_id in vistos:
            continue
        vistos.add(external_id)
        titulo = str(link.get("text", "")).strip().splitlines()[0].strip() if link.get("text") else ""
        # Card traz "<Org> · <quando> <Título> …": o título limpo é best-effort
        # p/ relatório; o título canônico vem do detalhe coletado.
        if "·" in titulo:
            titulo = titulo.split("·", 1)[1].strip()
            titulo = titulo.split(" ", 2)[-1] if len(titulo.split()) > 2 else titulo
        refs.append(OrgCampaignRef(
            external_id=external_id,
            url=canonical_campaign_url(external_id, base_url),
            title=titulo,
        ))
    return refs


def _refs_da_api(resposta: Any, base_url: str) -> tuple[list[OrgCampaignRef], str | None, list[str]]:
    """Página ``{data:[{id,name,status,...}], pagination:{nextCursor}}`` da API."""
    refs: list[OrgCampaignRef] = []
    warnings: list[str] = []
    if not isinstance(resposta, Mapping):
        return refs, None, ["org_api_resposta_invalida"]
    dados = resposta.get("data")
    if not isinstance(dados, list):
        return refs, None, ["org_api_resposta_invalida"]
    for item in dados:
        if not isinstance(item, Mapping):
            warnings.append("org_item_sem_id")
            continue
        bruto_id = item.get("id") or item.get("campaignId") or item.get("campaign_id")
        match = _UUID_RE.search(str(bruto_id or ""))
        if not match:
            warnings.append("org_item_sem_id")
            continue
        external_id = match.group(0)
        titulo = item.get("name") or item.get("title") or ""
        status_bruto = item.get("status")
        refs.append(OrgCampaignRef(
            external_id=external_id,
            url=canonical_campaign_url(external_id, base_url),
            title=str(titulo).strip() if isinstance(titulo, str) else "",
            status=map_status(status_bruto) if isinstance(status_bruto, str) and status_bruto.strip() else None,
        ))
    paginacao = resposta.get("pagination")
    next_cursor = paginacao.get("nextCursor") if isinstance(paginacao, Mapping) else None
    return refs, str(next_cursor) if next_cursor else None, warnings


def _codigo(exc: BaseException) -> str:
    return str(getattr(exc, "code", "") or type(exc).__name__)


def coletar_campanhas_org(
    provider: BrowserProvider,
    target: str,
    *,
    base_url: str = DEFAULT_BASE_URL,
    timeout_ms: int = 30_000,
    poll_interval_s: float = 0.35,
    sleep: Callable[[float], None] | None = None,
    monotonic: Callable[[], float] | None = None,
) -> OrgListing:
    """Campanhas da organização: API paginada por cursor; links = fallback nomeado.

    Navega a página pública da org na sessão (SSR traz o ``organizationId`` no
    HTML e os links dos cards), resolve o id e pagina
    ``GET /api/campaign/campaigns?organizationId=…&limit=100&cursor=…``
    (dedupe por UUID entre páginas; cursor repetido/sem progresso para).
    Campanha linkada na página mas fora da API NÃO entra quando a API
    respondeu — a API filtra pela organização no servidor e é a fonte dela;
    divergência vira warning ``org_links_fora_da_api:<n>``. Sem os dois =
    ``OrgUnavailable`` (nunca zero silencioso).
    """
    slug, url = resolver_org_target(target, base_url)
    base = base_url.rstrip("/")
    provider.navigate(url, timeout_ms=timeout_ms)
    provider.wait_for("body", timeout_ms=timeout_ms)
    try:
        provider.wait_for_text(
            ("Campanhas", "Campaigns"), timeout_ms=min(timeout_ms, 5_000))
    except Exception:
        pass  # timeout curto tolerado: o SSR já está no HTML/links abaixo

    # Poll do SSR (mesmo espírito do poll de payload do collector de campanha):
    # logo após o wait_for_text a página ainda pode não ter o fragmento RSC
    # nem todos os links; relê até organizationId OU ≥1 link de campanha
    # aparecer, com deadline = o mesmo timeout do navigate (nenhum nº mágico).
    # Sem nada ao fim do prazo, segue com o que houver (fallback/erros abaixo).
    _agora = monotonic or time.monotonic
    _dormir = sleep or time.sleep
    _intervalo = max(float(poll_interval_s), 0.001)
    deadline = _agora() + max(timeout_ms, 0) / 1000.0
    html = ""
    refs_links: list[OrgCampaignRef] = []
    organization_id: str | None = None
    while True:
        html = provider.html() or ""
        organization_id = extrair_organization_id(html, slug)
        refs_links = refs_dos_links(provider.links() or [], slug, base_url=base)
        if organization_id or refs_links:
            break
        restante = deadline - _agora()
        if restante <= 0:
            break
        _dormir(min(_intervalo, restante))
    texto = ""
    try:
        texto = provider.inner_text() or ""
    except Exception:
        texto = ""
    listing = OrgListing(
        slug=slug, url=url,
        organization_id=organization_id,
        campaigns_launched=extrair_launched(html, slug),
        public_total=extrair_public_total(texto) or extrair_public_total(html),
    )

    fetch_json = getattr(provider, "fetch_json", None)
    if listing.organization_id and callable(fetch_json):
        refs_api: list[OrgCampaignRef] = []
        vistos_api: set[str] = set()
        cursor: str | None = None
        avisos_api: list[str] = []
        for _pagina in range(_MAX_PAGES):
            endpoint = (
                f"{base}/api/campaign/campaigns?organizationId={listing.organization_id}"
                f"&limit={_ORG_PAGE_SIZE}"
            )
            if cursor:
                endpoint += f"&cursor={quote(cursor, safe='')}"
            try:
                pagina_refs, next_cursor, avisos = _refs_da_api(
                    fetch_json(endpoint), base)
            except Exception as exc:
                avisos_api.append(f"org_api_falhou:{_codigo(exc)}")
                break
            avisos_api.extend(avisos)
            novas = 0
            for ref in pagina_refs:
                if ref.external_id in vistos_api:
                    avisos_api.append(f"org_campanha_duplicada:{ref.external_id}")
                    continue
                vistos_api.add(ref.external_id)
                refs_api.append(ref)
                novas += 1
            if not next_cursor or next_cursor == cursor or (not pagina_refs and not novas):
                break
            cursor = next_cursor
        else:
            avisos_api.append("org_api_teto_paginas")
        if refs_api:
            listing.source = "api"
            listing.refs = refs_api
            listing.warnings.extend(avisos_api)
            fora = [r for r in refs_links if r.external_id not in vistos_api]
            if fora:
                listing.warnings.append(f"org_links_fora_da_api:{len(fora)}")
            return listing
        listing.warnings.extend(avisos_api or ["org_api_vazia"])
    elif not callable(fetch_json):
        listing.warnings.append("org_api_falhou:fetch_json_ausente")

    listing.warnings.append("org_fallback_links")
    listing.source = "links"
    listing.refs = refs_links
    if not listing.refs:
        raise OrgUnavailable(
            "org_indisponivel",
            f"organização {slug!r} sem campanhas: API indisponível/sem "
            f"organizationId ({'; '.join(listing.warnings)}) e nenhum link "
            f"de campanha na página {url}",
        )
    return listing
