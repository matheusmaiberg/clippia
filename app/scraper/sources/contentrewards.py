"""Collector Content Rewards sobre ``BrowserProvider`` (único dono de URL/DOM do CR).

Fluxo de coleta: navega a URL canônica, espera a condição ("Orçamento"/
"Budget" no texto ou payload de budget no HTML), lê HTML/texto/links, extrai as queries
embutidas, grava snapshot imutável + ``atual.json`` no ``SnapshotStore``
injetado e devolve o ``Campaign`` normalizado. Bot-check/2FA é sinalizado
pelo adaptador do browser; aqui, condição ausente vira ``CollectionError``
nomeado, sem escrita e sem retry em loop.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Mapping
from urllib.parse import parse_qs, parse_qsl, urlencode, urlparse, urlunparse

from ..models import Campaign
from ..parse.campaign import SubmissionsSummary, detect_locale, parse_campaign
from ..parse.embedded import extract_queries
from ..ports import BrowserProvider, SnapshotStore

DEFAULT_BASE_URL = "https://contentrewards.com"
_UUID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


class CollectionError(RuntimeError):
    """Falha nomeada da coleta; ``code`` é estável para log/testes."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class CollectResult:
    campaign: Campaign
    snapshot_ref: str
    snapshot_path: Path
    warnings: list[str]
    budget_progress_bps: int | None = None
    cpm_max_rate_cents: int | None = None
    submissions_summary: SubmissionsSummary | None = None


@dataclass(frozen=True)
class DiscoverCard:
    """Folha leve da listagem: identidade pelo UUID do caminho, nunca Campaign."""

    external_id: str
    url: str
    title: str
    grouped: bool = False
    match_id: str | None = None


def external_id_from_url(url: str) -> str | None:
    match = _UUID_RE.search(urlparse(url).path)
    return match.group(0) if match else None


def canonical_campaign_url(external_id: str, base_url: str = DEFAULT_BASE_URL) -> str:
    return f"{base_url.rstrip('/')}/c/campaigns/{external_id}"


def _is_group_match(url: str) -> bool:
    parsed = urlparse(url)
    params = parse_qs(parsed.query, keep_blank_values=True)
    return "group" in params or "match" in params or "/group/" in parsed.path


_LINK_PARAMS_TO_DROP = {"ouid"}


def _sanitize_links(links) -> list[dict[str, str]]:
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


def _resolve_target(target: str, base_url: str) -> tuple[str, str, bool]:
    """(external_id, url canônica, grouped) a partir de URL ou UUID puro."""
    text = (target or "").strip()
    if _UUID_RE.fullmatch(text):
        return text, canonical_campaign_url(text, base_url), False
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
    ):
        self._browser = browser
        self._store = store
        self._clock = clock or (lambda: datetime.now().astimezone())
        self._base_url = base_url
        self._timeout_ms = timeout_ms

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

        document = self._browser.html()
        text = self._browser.inner_text()
        links = _sanitize_links(self._browser.links())
        queries = extract_queries(document)
        def _has_payload(name: str) -> bool:
            return any(isinstance(v, Mapping) for v in queries.get(name, []))

        if not _has_payload("campaigns/detail") and not _has_payload("campaigns/discover-card"):
            # HTML fora do formato esperado: nada é gravado — um atual.json
            # bom anterior continua válido (rollback da F2 no plano).
            raise CollectionError(
                "payload_ausente",
                "nenhum payload campaigns/detail ou discover-card extraível do HTML: "
                f"{url}",
            )

        stamp = captured_at[:19].replace(":", "")  # 2026-12-14T021114 (sem fuso)
        snapshot_id = f"{stamp}_{external_id[:8]}"
        snapshot_ref = f".clippia/scraper/snapshots/{snapshot_id}.json"
        parsed = parse_campaign(
            queries,
            external_id=external_id,
            url=url,
            captured_at=captured_at,
            raw_ref=snapshot_ref,
            inner_text=text,
            links=links,
            group_match=grouped,
        )
        campaign_model = parsed.campaign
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
        )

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
        cards: dict[str, DiscoverCard] = {}
        for link in _sanitize_links(self._browser.links()):
            href = str(link.get("href", "")).strip()
            if not href:
                continue
            external_id = external_id_from_url(href)
            if not external_id or external_id in cards:
                continue
            parsed = urlparse(href)
            params = parse_qs(parsed.query, keep_blank_values=True)
            match_values = params.get("match") or []
            grouped = "group" in params or bool(match_values) or "/group/" in parsed.path
            cards[external_id] = DiscoverCard(
                external_id=external_id,
                url=canonical_campaign_url(external_id, self._base_url),
                title=str(link.get("text", "")).strip(),
                grouped=grouped,
                match_id=match_values[0] if match_values else None,
            )
        return list(cards.values())
