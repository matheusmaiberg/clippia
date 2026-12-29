"""Collector Content Rewards sobre ``BrowserProvider`` (único dono de URL/DOM do CR).

Fluxo de coleta: navega a URL canônica, espera a condição ("Orçamento"/
"Budget" no texto ou payload de budget no HTML), busca o detalhe via API
(``GET /api/campaign/campaigns/{id}`` — fonte real pós-2026-12-15, ver
``collect``) com fallback para as queries embutidas no HTML, lê
HTML/texto/links, grava snapshot imutável + ``atual.json`` no ``SnapshotStore``
injetado e devolve o ``Campaign`` normalizado. Bot-check/2FA é sinalizado
pelo adaptador do browser; aqui, condição ausente vira ``CollectionError``
nomeado, sem escrita e sem retry em loop.
"""
from __future__ import annotations

import hashlib
import ipaddress
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Mapping
from urllib.parse import parse_qs, urlparse

from core.ids import UUID_RE as _UUID_RE  # noqa: F401  (alias histórico do módulo)
from core.ids import external_id_from_url, extract_uuid  # noqa: F401

from ..models import Campaign, Episode, _NumeroJson
from ..parse.campaign import SubmissionsSummary, detect_locale, parse_campaign
from ..parse.embedded import (
    diagnostico_extracao,
    extract_public_metrics,
    extract_queries_with_warnings,
)
from ..parse.episodes import (
    extract_episode_refs,
    merge_episode_refs,
    sanitize_url,
    sanitize_urls_in_text,
)
from ..ports import BrowserProvider, Fetcher, PostizReader, SnapshotStore
from .discover import DiscoverCard, montar_cards, sanitize_links
from .gdoc import GdocUnavailable, doc_id_from_url, fetch_gdoc_text
from .postiz import suggest_channels
from .webtext import WebtextUnavailable, fetch_webtext

DEFAULT_BASE_URL = "https://contentrewards.com"


class CollectionError(RuntimeError):
    """Falha nomeada da coleta; ``code`` é estável para log/testes.

    ``diagnostic`` é o resumo só-nomes/contagens da falha (sem HTML cru,
    sem URL com query): o tick o anexa ao warning ``coleta_falhou:<id>:<code>``
    sem trocar o código — ``_codigo`` segue lendo só ``exc.code``.
    """

    def __init__(self, code: str, message: str, *, diagnostic: str = ""):
        super().__init__(message)
        self.code = code
        self.diagnostic = diagnostic


@dataclass(frozen=True)
class FetchedBrief:
    """Brief externo já buscado e sanitizado (F4).

    ``text`` é o texto público do brief com parâmetros token-like removidos
    das URLs (``parse.episodes.sanitize_urls_in_text``); ``sha256`` é o hash
    desse texto sanitizado — replay/dedupe sem re-fetch. Credencial/token
    nunca entra: nem no texto, nem em ``source_url``.
    """

    origin: str  # "gdoc" | "rules_page"
    source_url: str
    text: str
    sha256: str


@dataclass(frozen=True)
class CollectResult:
    campaign: Campaign
    snapshot_ref: str
    snapshot_path: Path
    warnings: list[str]
    budget_progress_bps: int | None = None
    cpm_max_rate_cents: int | None = None
    submissions_summary: SubmissionsSummary | None = None
    briefs: tuple[FetchedBrief, ...] = ()
    top_clips: tuple = ()
    leaderboard: tuple = ()


# DiscoverCard vive em sources/discover.py (F10: casado link × payload);
# re-exportado aqui p/ manter o caminho de import da F2.


def canonical_campaign_url(external_id: str, base_url: str = DEFAULT_BASE_URL) -> str:
    return f"{base_url.rstrip('/')}/c/campaigns/{external_id}"


def _is_group_match(url: str) -> bool:
    parsed = urlparse(url)
    params = parse_qs(parsed.query, keep_blank_values=True)
    return "group" in params or "match" in params or "/group/" in parsed.path


# Fix round 1 (I4): brief só via https público — host privado/loopback/literal
# é bloqueado na seleção (lexical, sem resolver DNS e sem allowlist).
_URL_TOKEN_RE = re.compile(r"https?://[^\s<>\"']+")
_PRIVATE_NETS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "0.0.0.0/32",
    )
)


def _host_privado(hostname: str) -> bool:
    """True p/ localhost e IPs literais loopback/privados/não-especificados."""
    host = (hostname or "").strip().lower().strip("[]")
    if host in {"localhost", "::1", "0.0.0.0"} or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(ip in net for net in _PRIVATE_NETS)


def _strip_url_suffix(token: str) -> str:
    """Tira pontuação de fim de frase e fechamentos desbalanceados do token."""
    changed = True
    while changed and token:
        changed = False
        while token and token[-1] in ".,;:!?":
            token = token[:-1]
            changed = True
        for close, open_ in ((")", "("), ("]", "["), ("}", "{")):
            while token.endswith(close) and token.count(close) > token.count(open_):
                token = token[:-1]
                changed = True
    return token


def _sanitize_links(links) -> list[dict[str, str]]:
    """Remove identificadores de viewer (``ouid``) antes de snapshot/parse (F10: delega)."""
    return sanitize_links(links)


def _detalhe_api_valido(dados: Mapping, external_id: str) -> bool:
    """Forma do detalhe da API: ``configuration``+``metrics`` presentes e
    NÃO-vazios (Mappings com len>0); com ``id``, ele casa o alvo.

    A guarda rejeita por desenho a resposta do discover/search
    (``data.results`` sem id de campanha no topo) e o payload raso
    (``id``+``cpmMaxRateCents``+``metrics`` sem ``configuration``, ou
    ``configuration`` vazio) se um provider os devolver para a URL de
    detalhe — nesse caso quem manda é o poll embedded abaixo, que pode
    trazer o detalhe bom. Sem ``id``, vale o mesmo par estrutural.
    """
    configuration = dados.get("configuration")
    metrics = dados.get("metrics")
    if not (isinstance(configuration, Mapping) and len(configuration) > 0):
        return False
    if not (isinstance(metrics, Mapping) and len(metrics) > 0):
        return False
    if "id" in dados:
        return str(dados.get("id") or "") == external_id
    return True


def _decimais_exatos(value: Any) -> Any:
    """Provider devolve decimais como float (json.loads comum); o snapshot exige decimal exato."""
    if isinstance(value, float):
        return _NumeroJson(repr(value))
    if isinstance(value, Mapping):
        return {key: _decimais_exatos(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_decimais_exatos(item) for item in value]
    return value


_WHOP_ID_RE = re.compile(r"prod_[A-Za-z0-9]+")


def whop_campaign_id(target: str) -> str | None:
    """Id Whop (`prod_...`) de um alvo: URL em host *.whop.site/*.whop.com com
    `/campaigns/<id>` ou id puro `prod_...`. None se não é alvo Whop."""
    text = str(target or "").strip()
    if not text:
        return None
    if _WHOP_ID_RE.fullmatch(text):
        return text
    try:
        parsed = urlparse(text)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if host in ("whop.site", "whop.com") or host.endswith(".whop.site") or host.endswith(".whop.com"):
        achado = _WHOP_ID_RE.search(parsed.path or "")
        return achado.group(0) if achado else None
    return None


def mensagem_alvo_whop(target: str) -> str:
    """Erro nomeado do caminho Whop: o collector CR (API `/api/campaign/campaigns/<UUID>`
    + payload RSC `campaigns/detail`) não coleta Whop — lá a submissão é DOM
    (`factories.campaign.whopsubmit`), sem API equivalente no repo. Fabricar um
    snapshot CR para Whop seria gambiarra; o caminho correto é o `campanha.yaml`
    mínimo que `destino_submissao` já lê."""
    cid = whop_campaign_id(target) or "prod_..."
    url = str(target or "").strip()
    if not url.startswith("http"):
        url = f"https://reachclipping.whop.site/campaigns/{cid}"
    return (
        f"alvo_whop: {target!r} é campanha Whop/Reach (external_id {cid}), não Content "
        "Rewards — `scraper collect` só coleta CR (UUID + API campaigns/detail). "
        "Caminho Whop: crie/edite documentos/campanha.yaml da campanha com "
        f"`source: reach-whop`, `external_id: {cid}`, `url: {url}` e o briefing/regras "
        "copiados da página Whop; a submissão é via post-send (DOM Whop), não pelo scraper."
    )


def _resolve_target(target: str, base_url: str) -> tuple[str, str, bool]:
    """(external_id, url canônica, grouped) a partir de URL ou UUID puro."""
    text = (target or "").strip()
    if extract_uuid(text, full=True):
        return text, canonical_campaign_url(text, base_url), False
    if whop_campaign_id(text):
        raise CollectionError("alvo_whop", mensagem_alvo_whop(text))
    external_id = external_id_from_url(text)
    if not external_id:
        raise CollectionError(
            "target_invalido",
            f"target sem UUID de campanha (URL CR ou id puro): {target!r}",
        )
    return external_id, canonical_campaign_url(external_id, base_url), _is_group_match(text)


class ContentRewardsCollector:
    """Coleta uma campanha (ou a listagem discover) via porta de browser."""

    def __init__(
        self,
        browser: BrowserProvider,
        store: SnapshotStore,
        *,
        clock: Callable[[], datetime] | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout_ms: int = 30_000,
        fetcher: Fetcher | None = None,
        postiz_reader: PostizReader | None = None,
        postiz_cfg: Mapping | None = None,
        influenciador: str = "",
        monotonic: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
        payload_poll_interval_s: float = 0.35,
    ):
        self._browser = browser
        self._store = store
        self._clock = clock or (lambda: datetime.now().astimezone())
        # Relógio monotônico + sleep injetáveis: o poll do payload usa deadline
        # total sem sono real em teste (costura, não é flag de CLI).
        self._monotonic = monotonic or time.monotonic
        self._sleep = sleep or time.sleep
        self._payload_poll_s = max(float(payload_poll_interval_s), 0.001)
        self._base_url = base_url
        self._timeout_ms = timeout_ms
        self._fetcher = fetcher
        self._postiz_reader = postiz_reader
        self._postiz_cfg = postiz_cfg
        self._influenciador = influenciador

    def _now_iso(self) -> str:
        moment = self._clock()
        if moment.tzinfo is None:
            moment = moment.astimezone()
        return moment.isoformat(timespec="seconds")

    def collect(
        self,
        campaign: str,
        target: str,
        *,
        timeout_ms: int | None = None,
    ) -> CollectResult:
        """Coleta ``target`` (URL CR ou UUID), grava snapshot+atual e normaliza."""
        timeout = self._timeout_ms if timeout_ms is None else timeout_ms
        external_id, url, grouped = _resolve_target(target, self._base_url)
        captured_at = self._now_iso()

        self._browser.navigate(url, timeout_ms=timeout)
        self._browser.wait_for("body", timeout_ms=timeout)
        try:
            # Fix round 1 (Important 3): qualquer-um pt/en — página en não
            # queima mais o timeout inteiro esperando "Orçamento".
            self._browser.wait_for_text(("Orçamento", "Budget"), timeout_ms=timeout)
        except TimeoutError:
            probe = self._browser.html()
            if "campaigns/detail" not in probe and "budgetCents" not in probe and '"budget"' not in probe:
                raise CollectionError(
                    "condicao_nao_atingida",
                    "página sem 'Orçamento'/'Budget' no texto nem budget no HTML "
                    f"(sessão/bot-check?): {url}",
                ) from None

        # Fonte real do detalhe (recon 2026-12-15, pós-refutação do poll):
        # o HTML embutido traz só queries companheiras (intake/status,
        # summary, disclaimer, perfil) — campaigns/detail NÃO é dehydrated
        # no documento, nem no body nem no html integral (contagens
        # idênticas body×html nos ids falhos) e a página não chama API de
        # detalhe (RSC). O detalhe parseável vem de
        # GET /api/campaign/campaigns/{id} na sessão (mesmo prefixo do
        # discover/search): {data: {...}} com o shape de campaigns/detail,
        # alimentando o parse_campaign atual sem parser novo. Ordem
        # explícita: API -> embedded (poll abaixo, como antes) ->
        # payload_ausente nomeado. A sessão/bot-check já foi decidida acima
        # (wait_for_text/probe), antes desta etapa.
        detalhe_api: Mapping | None = None
        api_diagnostico = "api_detalhe=fetch_json_ausente"
        fetch_json = getattr(self._browser, "fetch_json", None)
        if callable(fetch_json):
            try:
                resposta = fetch_json(
                    f"{self._base_url.rstrip('/')}/api/campaign/campaigns/{external_id}")
            except Exception as exc:  # porta externa: forma/código, nunca o corpo
                api_diagnostico = (
                    f"api_detalhe={getattr(exc, 'code', '') or type(exc).__name__}")
            else:
                dados = None
                if isinstance(resposta, Mapping):
                    bruto = resposta.get("data")
                    dados = bruto if isinstance(bruto, Mapping) else resposta
                if (
                    isinstance(dados, Mapping) and len(dados) > 0
                    and _detalhe_api_valido(dados, external_id)
                ):
                    detalhe_api = dados
                    api_diagnostico = "api_detalhe=ok"
                else:
                    api_diagnostico = "api_detalhe=forma_invalida"

        if detalhe_api is not None:
            # Uma leitura do documento: as queries companheiras embutidas
            # seguem no snapshot/parse; o detalhe da API entra como
            # campaigns/detail (o _last_mapping do parse o prefere).
            document = self._browser.html()
            queries, _ = extract_queries_with_warnings(document)
            queries["campaigns/detail"] = [_decimais_exatos(detalhe_api)]
        else:
            # Poll do payload embedded (smoke 2026-12-15: payload RSC pode
            # entrar depois do wait_for_text). Reextrai a cada ~350ms até
            # Mapping NÃO-VAZIO em campaigns/detail OU no fallback
            # campaigns/discover-card (stub RSC {"data": {}} -> [{}] não basta:
            # pararia o poll e persistiria um esqueleto via write_current, F2),
            # com deadline total = o mesmo timeout do navigate/wait deste fluxo
            # (nenhum número mágico novo). Estourou -> uma única falha nomeada.
            def _has_payload(q: Mapping) -> bool:
                return any(
                    isinstance(v, Mapping) and len(v) > 0
                    for name in ("campaigns/detail", "campaigns/discover-card")
                    for v in q.get(name, [])
                )

            deadline = self._monotonic() + max(timeout, 0) / 1000.0
            while True:
                document = self._browser.html()
                queries, extract_warnings = extract_queries_with_warnings(document)
                if _has_payload(queries):
                    break
                restante = deadline - self._monotonic()
                if restante <= 0:
                    # Nada é gravado — um atual.json bom anterior continua
                    # válido (rollback da F2 no plano). Diagnóstico só
                    # nomes/contagens: âncoras, allowlist, warnings e o
                    # desfecho da API de detalhe (só o código).
                    diagnostico = (
                        diagnostico_extracao(document, queries, extract_warnings)
                        + f";{api_diagnostico}"
                    )
                    raise CollectionError(
                        "payload_ausente",
                        "nenhum payload campaigns/detail ou discover-card extraível "
                        f"do HTML após poll de {max(timeout, 0)}ms: {url} [{diagnostico}]",
                        diagnostic=diagnostico,
                    )
                self._sleep(min(self._payload_poll_s, restante))

        # Métricas públicas do Flight (topClips/topEarners): o detalhe da API
        # não as traz; o objeto rico vive nas strings RSC do MESMO documento
        # já lido acima. Sem payload público = {} e nenhuma query (não quebra).
        publico = extract_public_metrics(document)
        if publico:
            queries["campaigns/public-metrics"] = [_decimais_exatos(publico)]

        text = self._browser.inner_text()
        links = _sanitize_links(self._browser.links())

        stamp = captured_at[:19].replace(":", "")  # 2026-12-14T021114 (sem fuso)
        snapshot_id = f"{stamp}_{external_id[:8]}"
        snapshot_ref = f".clippia/scraper/snapshots/{snapshot_id}.json"
        parse_kwargs = dict(
            external_id=external_id,
            url=url,
            captured_at=captured_at,
            raw_ref=snapshot_ref,
            inner_text=text,
            links=links,
            group_match=grouped,
        )
        parsed = parse_campaign(queries, **parse_kwargs)
        campaign_model = parsed.campaign
        briefs: tuple[FetchedBrief, ...] = ()
        if self._fetcher is not None:
            briefs, brief_episodes, brief_warnings = self._fetch_briefs(
                campaign_model, links, text
            )
            if briefs:
                # Fix round 2: os episódios dos briefs entram como episodes=
                # no parse (recebidos primeiro; o parse mescla com os
                # payload_rules e replana o file). Nada de sobrescrever
                # campaign.episodes depois — o live apagava os payload_rules
                # e divergia do replay do mesmo snapshot.
                parsed = parse_campaign(queries, episodes=brief_episodes, **parse_kwargs)
                campaign_model = parsed.campaign
            for code in brief_warnings:
                if code not in campaign_model.warnings:
                    campaign_model.warnings.append(code)
            if briefs and not campaign_model.episodes:
                # Total inclui payload_rules: brief buscado OK mas nenhuma
                # referência em lugar nenhum.
                campaign_model.warnings.append("episodes_missing")
        if self._postiz_reader is not None:
            # F6/RF8: sugestão somente-leitura; falha do reader vira warning
            # `canais_falha:<code>` e a coleta conclui sem sugestões.
            try:
                canais = suggest_channels(
                    campaign_model,
                    self._postiz_cfg,
                    self._postiz_reader,
                    influenciador=self._influenciador,
                )
            except Exception as exc:  # reader é porta externa: nunca derruba a coleta
                code = str(getattr(exc, "code", "") or type(exc).__name__)
                campaign_model.warnings.append(f"canais_falha:{code}")
            else:
                campaign_model.channels.suggested = list(canais.suggestions)
                for code in canais.warnings:
                    if code not in campaign_model.warnings:
                        campaign_model.warnings.append(code)
        snapshot: dict[str, object] = {
            "schema": "clippia/scraper/snapshot/1",
            "source": "contentrewards",
            "external_id": external_id,
            "url": url,
            "captured_at": captured_at,
            "locale": detect_locale(text),
            "title": campaign_model.title,
            "queries": {key: list(values) for key, values in queries.items()},
            "inner_text": text,
            "links": links,
            # Brief público sanitizado (F4): mesmo padrão do inner_text completo
            # no snapshot; sha256 do texto permite replay sem re-fetch.
            "briefs": [
                {
                    "origin": brief.origin,
                    "source_url": brief.source_url,
                    "sha256": brief.sha256,
                    "text": brief.text,
                }
                for brief in briefs
            ],
            "html_sha1": hashlib.sha1(document.encode("utf-8")).hexdigest(),
            "warnings": list(campaign_model.warnings),
        }
        snapshot_path = self._store.write_snapshot(campaign, snapshot_id, snapshot)
        self._store.write_current(campaign, campaign_model)
        self._store.append_history(campaign, campaign_model)
        return CollectResult(
            campaign=campaign_model,
            snapshot_ref=snapshot_ref,
            snapshot_path=Path(snapshot_path),
            warnings=list(campaign_model.warnings),
            budget_progress_bps=parsed.budget_progress_bps,
            cpm_max_rate_cents=parsed.cpm_max_rate_cents,
            submissions_summary=parsed.submissions_summary,
            top_clips=tuple(parsed.top_clips),
            leaderboard=tuple(parsed.leaderboard),
            briefs=briefs,
        )

    def _fetch_briefs(
        self,
        campaign_model: Campaign,
        links: list[dict[str, str]],
        inner_text: str = "",
    ) -> tuple[tuple[FetchedBrief, ...], list[Episode], list[str]]:
        """Briefs externos dos materiais→episódios; falha vira warning, não erro.

        Candidatos (dedupe por URL sanitizada, materiais primeiro): URL de
        Google Doc (``/document/d/<id>``) → ``sources.gdoc``/``origin="gdoc"``;
        página externa cujo título/texto do link cita regras
        (``rules``/``regras``) → ``sources.webtext``/``origin="rules_page"``.
        O corpo (``briefing.description`` + ``inner_text``) também é
        escaneado: URL com ``rules``/``regras`` no entorno de ±120 chars ou
        no path (``rules``/``regras``/``requirements``) vira candidata
        ``rules_page`` (fix round 1/I4). Só ``https`` público é buscado:
        ``http`` e hostname privado/loopback/literal são bloqueados na
        seleção, sem nem tentar o fetcher. Fora isso, nenhum link externo
        arbitrário é buscado. Falha de fetch =
        ``brief_fetch_failed:<hostname>``. O ``episodes_missing`` é decidido
        pelo ``collect`` depois do merge com os ``payload_rules`` (total).
        """
        fetcher = self._fetcher
        if fetcher is None:  # pragma: não deve ocorrer; collect() guarda a chamada
            return (), [], []
        candidates: list[tuple[str, str]] = []
        seen: set[str] = set()

        def _add(url: str, hint: str) -> None:
            # Dedupe por URL normalizada (sanitizada): a mesma URL vinda de
            # material, link ou corpo do texto não é buscada duas vezes.
            clean = sanitize_url((url or "").strip())
            if clean and clean not in seen:
                seen.add(clean)
                candidates.append((clean, hint or ""))

        for material in campaign_model.materials:
            _add(material.url, material.title)
        for link in links:
            _add(str(link.get("href", "")), str(link.get("text", "")))
        for corpo in (campaign_model.briefing.description or "", inner_text or ""):
            if not corpo:
                continue
            limpo = sanitize_urls_in_text(corpo)
            for match in _URL_TOKEN_RE.finditer(limpo):
                token = _strip_url_suffix(match.group(0))
                contexto = limpo[max(0, match.start() - 120) : match.end() + 120]
                path = urlparse(token).path.lower()
                path_hit = any(s in path for s in ("rules", "regras", "requirements"))
                if (
                    path_hit
                    or "rules" in contexto.lower()
                    or "regras" in contexto.lower()
                ):
                    _add(token, ("rules " + contexto) if path_hit else contexto)

        briefs: list[FetchedBrief] = []
        groups: list[list[Episode]] = []
        warnings: list[str] = []
        for url, hint in candidates:
            if not url.startswith("https://"):
                continue
            parsed_url = urlparse(url)
            host = (parsed_url.hostname or "").lower()
            if _host_privado(host):
                continue
            if doc_id_from_url(url):
                origin = "gdoc"
            elif (
                host == "docs.google.com"
                or host.endswith(".docs.google.com")
                or host == "crusercontent.com"
                or host.endswith(".crusercontent.com")
                or host == "contentrewards.com"
                or host.endswith(".contentrewards.com")
                or host == "drive.google.com"
                or host.endswith(".google.com")
            ):
                continue
            elif "rules" in hint.lower() or "regras" in hint.lower():
                origin = "rules_page"
            else:
                continue
            try:
                raw_text = (
                    fetch_gdoc_text(url, fetcher)
                    if origin == "gdoc"
                    else fetch_webtext(url, fetcher)
                )
            except (GdocUnavailable, WebtextUnavailable):
                # hostname (não netloc): porta/userinfo nunca entram no warning.
                warnings.append(
                    f"brief_fetch_failed:{parsed_url.hostname or 'desconhecido'}"
                )
                continue
            text = sanitize_urls_in_text(raw_text)
            briefs.append(
                FetchedBrief(
                    origin=origin,
                    source_url=sanitize_url(url),
                    text=text,
                    sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                )
            )
            groups.append(extract_episode_refs(text, origin=origin))

        # Só os episódios dos briefs: o merge com payload_rules é do parse
        # (episodes= recebidos primeiro), chamado pelo collect.
        episodes = merge_episode_refs(groups)
        return tuple(briefs), episodes, warnings

    def collect_discover(
        self,
        url: str,
        *,
        timeout_ms: int | None = None,
    ) -> list[DiscoverCard]:
        """Cards da listagem: dedupe pelo UUID do caminho, ignorando ``match``.

        Card com ``group``/``match`` na URL é marcado ``grouped`` e guarda o
        ``match_id`` — seus números são do grupo e **não** viram Campaign aqui.
        """
        timeout = self._timeout_ms if timeout_ms is None else timeout_ms
        self._browser.navigate(url, timeout_ms=timeout)
        self._browser.wait_for("body", timeout_ms=timeout)
        # F10: casa TODOS os discover-cards embutidos com os links (identidade/
        # grouped do link); sem payload no HTML, os cards ficam só com campos do link.
        return montar_cards(self._browser.html(), self._browser.links(),
                            base_url=self._base_url).cards
