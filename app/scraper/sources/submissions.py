"""Envios do CR (``/c/submissions``): extração embutida + normalização (F9).

Fonte única: as queries React Query embutidas no HTML da página logada,
reconhecidas pelo extractor F1/F2 (``parse.embedded.extract_queries`` com
âncora ``queryKey`` + brace-balance — nunca regex ad-hoc no HTML):

- ``submissions/counts/clip`` → ``{approved, deleted, pending, rejected}``;
- ``submissions/feed/pending/newest/clip`` → ``{pages: [{entries: [...]}]}``.

Shape do recon (2026-12-14): cada entry traz ``id``, ``campaignId``,
``cpmTerms`` (valores string; ``viewsToMinimum`` é o limiar de MVR),
``createdAt``, ``reviewStatus``, ``status``, ``isDeleted`` e
``socialMediaPost`` (plataforma, ``postUrl``/``postId``, ``postedAt``,
``durationSeconds`` e contadores como string).

Regras que este módulo garante:

- ids pessoais da plataforma (``authorId``/``userId``/``organizationId``/
  ``referenceId``) **nunca** são lidos para os artefatos — nem entram no
  ``SubmissionRecord``;
- contador string vazia/ausente/inválida vira ``None``, nunca ``0`` (0 é um
  valor observado; ``None`` é "não observado");
- dedupe por submission id entre páginas: a 1ª ocorrência vence e a
  repetida vira warning ``submission_duplicada:<id>``;
- ``pagination_partial`` quando os registros canônicos ``pending``
  extraídos (pré-filtro de campanha, dedupeados) são **menos** que
  ``counts.pending`` — o feed embutido é o de ``pending`` (recon F9 fix
  round 1: approved/rejected/deleted ficam fora dele por desenho, então
  comparar contra o total marcaria parcial para sempre). Sem
  ``counts.pending`` observado não há comparação inventada: warning
  ``counts_pending_ausente`` e flag False.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from ..parse.embedded import extract_queries

COUNTS_QUERY_KEY = "submissions/counts/clip"
FEED_QUERY_KEY = "submissions/feed/pending/newest/clip"

_STATUS_CANONICOS = ("pending", "approved", "rejected", "deleted")


def _int_or_none(value: Any) -> int | None:
    """Inteiro observado ou ``None``; string vazia/ausente/inválida = ``None``."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return int(text)
        except ValueError:
            pass
        # Agrupamento de milhar ("1,349") é o único desvio aceito além do
        # decimal ".0" de ``embedded._integer`` (contadores são inteiros).
        sem_milhar = text.replace(",", "")
        try:
            return int(sem_milhar)
        except ValueError:
            if "." in sem_milhar:
                whole, fraction = sem_milhar.split(".", 1)
                if fraction and set(fraction) == {"0"}:
                    try:
                        return int(whole or "0")
                    except ValueError:
                        return None
            return None
    return None


def _bool_or_none(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"true", "1", "yes", "sim"}:
            return True
        if text in {"false", "0", "no", "nao", "não"}:
            return False
    return None


def _is_truthy(value: Any) -> bool:
    return _bool_or_none(value) is True


def _texto(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def canonical_status(raw_status: Any, *, is_deleted: Any = False) -> str:
    """Status canônico a partir de ``status``/``isDeleted`` (regra documentada).

    1. ``isDeleted`` truthy → ``deleted`` (precedência sobre qualquer status);
    2. ``status`` normalizado (strip/lower) em
       ``pending|approved|rejected|deleted`` → ele mesmo;
    3. qualquer outro valor (incl. ``reviewStatus="tracking"``, vazio ou
       ausente) → ``unknown`` — nunca ``pending`` por chute: mapear tracking
       ou vazio para pending fabricaria um estado que a plataforma não deu.

    ``reviewStatus`` não deriva o canônico (no recon ele vem ``tracking``
    justamente com ``status="pending"``; usá-lo misturaria dois eixos).
    """
    if _is_truthy(is_deleted):
        return "deleted"
    normalized = _texto(raw_status).lower()
    if normalized in _STATUS_CANONICOS:
        return normalized
    return "unknown"


@dataclass(frozen=True)
class CpmTerms:
    """Termos CPM do envio; valores string do payload viram int|None."""

    rate_cents: int | None = None
    min_payout_cents: int | None = None
    max_payout_cents: int | None = None
    views_at_cap: int | None = None
    views_to_minimum: int | None = None  # limiar de MVR (views)
    recurring_open: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "rate_cents": self.rate_cents,
            "min_payout_cents": self.min_payout_cents,
            "max_payout_cents": self.max_payout_cents,
            "views_at_cap": self.views_at_cap,
            "views_to_minimum": self.views_to_minimum,
            "recurring_open": self.recurring_open,
        }


@dataclass(frozen=True)
class SubmissionCounts:
    """Contagens da query ``submissions/counts/clip`` (tipado; None = ausente)."""

    approved: int | None = None
    deleted: int | None = None
    pending: int | None = None
    rejected: int | None = None

    @property
    def total(self) -> int | None:
        """Soma dos 4 status; ``None`` se algum deles não foi observado."""
        valores = (self.approved, self.deleted, self.pending, self.rejected)
        if any(v is None for v in valores):
            return None
        return sum(v for v in valores if v is not None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "approved": self.approved,
            "deleted": self.deleted,
            "pending": self.pending,
            "rejected": self.rejected,
            "total": self.total,
        }


@dataclass(frozen=True)
class SubmissionRecord:
    """Um envio normalizado; sem nenhum id pessoal de plataforma."""

    submission_id: str
    campaign_id: str = ""
    campaign_name: str = ""
    post_id: str = ""
    platform: str = ""
    post_url: str = ""
    posted_at: str = ""
    created_at: str = ""
    status_raw: str = ""
    status: str = "unknown"  # canônico (canonical_status)
    views: int | None = None
    likes: int | None = None
    comments: int | None = None
    shares: int | None = None
    duration_seconds: int | None = None
    cpm_terms: CpmTerms = field(default_factory=CpmTerms)

    def to_dict(self) -> dict[str, Any]:
        return {
            "submission_id": self.submission_id,
            "campaign_id": self.campaign_id,
            "campaign_name": self.campaign_name,
            "post_id": self.post_id,
            "platform": self.platform,
            "post_url": self.post_url,
            "posted_at": self.posted_at,
            "created_at": self.created_at,
            "status_raw": self.status_raw,
            "status": self.status,
            "views": self.views,
            "likes": self.likes,
            "comments": self.comments,
            "shares": self.shares,
            "duration_seconds": self.duration_seconds,
            "cpm_terms": self.cpm_terms.to_dict(),
        }


@dataclass
class SubmissionsExtraction:
    """Resultado puro da extração: registros únicos + counts + warnings."""

    records: tuple[SubmissionRecord, ...] = ()
    counts: SubmissionCounts | None = None
    pagination_partial: bool = False
    warnings: list[str] = field(default_factory=list)


def _entries_de_feed(data: Any, warnings: list[str]) -> list[Any]:
    """Achata ``{pages:[{entries}]}`` (shape do recon) na ordem das páginas."""
    entries: list[Any] = []

    def _de_pagina(pagina: Any) -> None:
        if isinstance(pagina, Mapping):
            lista = pagina.get("entries")
            if isinstance(lista, list):
                entries.extend(lista)
            else:
                warnings.append("feed_pagina_sem_entries")
            return
        if isinstance(pagina, list):
            entries.extend(pagina)

    if isinstance(data, Mapping):
        pages = data.get("pages")
        if isinstance(pages, list):
            for pagina in pages:
                _de_pagina(pagina)
            return entries
        lista = data.get("entries")
        if isinstance(lista, list):
            return list(lista)
        if "id" in data:
            return [data]
        warnings.append("feed_sem_pages_nem_entries")
        return entries
    if isinstance(data, list):
        for item in data:
            if isinstance(item, Mapping) and "entries" in item:
                _de_pagina(item)
            elif isinstance(item, Mapping) and "id" in item:
                entries.append(item)
            elif isinstance(item, list):
                _de_pagina(item)
        return entries
    warnings.append("feed_data_invalida")
    return entries


def _counts_de(queries: Mapping[str, Sequence[Any]], warnings: list[str]) -> SubmissionCounts | None:
    """Último mapping de counts na ordem do documento (mesma regra do detail)."""
    for value in reversed(list(queries.get(COUNTS_QUERY_KEY, []) or [])):
        if isinstance(value, Mapping):
            return SubmissionCounts(
                approved=_int_or_none(value.get("approved")),
                deleted=_int_or_none(value.get("deleted")),
                pending=_int_or_none(value.get("pending")),
                rejected=_int_or_none(value.get("rejected")),
            )
    warnings.append("counts_ausente")
    return None


def _record_de(entry: Any, warnings: list[str]) -> SubmissionRecord | None:
    if not isinstance(entry, Mapping):
        warnings.append("submission_invalida")
        return None
    submission_id = _texto(entry.get("id"))
    if not submission_id:
        warnings.append("submission_sem_id")
        return None

    post = entry.get("socialMediaPost")
    post = post if isinstance(post, Mapping) else {}
    terms_raw = entry.get("cpmTerms")
    terms_raw = terms_raw if isinstance(terms_raw, Mapping) else {}
    status_raw = _texto(entry.get("status"))

    return SubmissionRecord(
        submission_id=submission_id,
        campaign_id=_texto(entry.get("campaignId")),
        campaign_name=_texto(entry.get("campaignName")),
        post_id=_texto(post.get("postId")),
        platform=_texto(post.get("platform")).lower(),
        post_url=_texto(post.get("postUrl")),
        posted_at=_texto(post.get("postedAt")),
        created_at=_texto(entry.get("createdAt")),
        status_raw=status_raw,
        status=canonical_status(status_raw, is_deleted=entry.get("isDeleted")),
        views=_int_or_none(post.get("views")),
        likes=_int_or_none(post.get("likes")),
        comments=_int_or_none(post.get("comments")),
        shares=_int_or_none(post.get("shares")),
        duration_seconds=_int_or_none(post.get("durationSeconds")),
        cpm_terms=CpmTerms(
            rate_cents=_int_or_none(terms_raw.get("rateCents")),
            min_payout_cents=_int_or_none(terms_raw.get("minPayoutCents")),
            max_payout_cents=_int_or_none(terms_raw.get("maxPayoutCents")),
            views_at_cap=_int_or_none(terms_raw.get("viewsAtCap")),
            views_to_minimum=_int_or_none(terms_raw.get("viewsToMinimum")),
            recurring_open=_bool_or_none(terms_raw.get("recurringOpen")),
        ),
    )


def parse_submissions_queries(
    queries: Mapping[str, Sequence[Any]],
) -> SubmissionsExtraction:
    """Normaliza queries já extraídas (counts + feed) com dedupe por id."""
    warnings: list[str] = []
    counts = _counts_de(queries, warnings)

    records: list[SubmissionRecord] = []
    seen: set[str] = set()
    for data in queries.get(FEED_QUERY_KEY, []) or []:
        for entry in _entries_de_feed(data, warnings):
            record = _record_de(entry, warnings)
            if record is None:
                continue
            if record.submission_id in seen:
                warnings.append(f"submission_duplicada:{record.submission_id}")
                continue
            seen.add(record.submission_id)
            records.append(record)

    # Fix round 1 (Important 2): o feed embutido é o de pending — a
    # completude se mede contra counts.pending, nunca contra o total
    # (62 total > 54 pending mesmo com o feed pending completo).
    if counts is None or counts.pending is None:
        warnings.append("counts_pending_ausente")
        pagination_partial = False
    else:
        pendings_extraidos = sum(1 for r in records if r.status == "pending")
        pagination_partial = pendings_extraidos < counts.pending
    return SubmissionsExtraction(
        records=tuple(records),
        counts=counts,
        pagination_partial=pagination_partial,
        warnings=warnings,
    )


def parse_submissions(document: str) -> SubmissionsExtraction:
    """Extrai counts+feed do HTML de ``/c/submissions`` via extractor F1/F2."""
    queries = extract_queries(
        document, allowlist=[COUNTS_QUERY_KEY, FEED_QUERY_KEY]
    )
    return parse_submissions_queries(queries)
