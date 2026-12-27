"""Normalização de queries CR + texto/links para ``Campaign`` (campaign/1).

Semântica canônica (PRD §7.12.2, já decidida): dinheiro em centavos dos
payloads; CPM de referência = ``cpmMaxRateCents`` ou o máximo dos terms
(com fallback documentado para o máximo já normalizado do payout);
restante = total − gasto; progresso = bps do payload ou cálculo inteiro
sobre o total (total ausente/zero = warning ``budget_missing``, nunca 0);
status mapeado do raw (``active`` → ``active``; pausados → ``paused``;
encerrados → ``ended``; resto → ``unknown``). Campo sem fonte fica
vazio/zero no modelo **com warning nomeado**, nunca valor fictício.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence
from urllib.parse import parse_qs, urlparse

from core.ids import UUID_RE as _UUID_RE

from ..models import Agency, Briefing, Budget, Campaign, Channels, Cover, Episode, Material
from .embedded import normalize_queries
from .episodes import extract_episode_refs, merge_episode_refs
from .numbers import MoneyParseError, parse_money

CR_HOST = "https://crusercontent.com"
_HASHTAG_RE = re.compile(r"#([A-Za-z0-9_\u00c0-\u024f]+)")
_PAIR_RE = re.compile(
    r"(?:US\$|R\$|\$)\s*(\d[\d.,]*[KMkm]?)\s*(?:/|de|of)\s*(?:US\$|R\$|\$)\s*(\d[\d.,]*[KMkm]?)"
)
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif")

_STATUS_PAUSED = {"paused", "pause", "suspended", "hold", "on_hold"}
_STATUS_ENDED = {
    "ended", "end", "completed", "complete", "closed", "close", "finished",
    "expired", "inactive", "cancelled", "canceled",
}


@dataclass(frozen=True)
class SubmissionsSummary:
    submission_count: int | None
    approved_count: int | None
    non_rejected_count: int | None


@dataclass
class ParsedCampaign:
    campaign: Campaign
    budget_progress_bps: int | None = None
    cpm_max_rate_cents: int | None = None
    submissions_summary: SubmissionsSummary | None = None
    metrics: dict[str, int] = field(default_factory=dict)
    top_clips: list = field(default_factory=list)
    leaderboard: list = field(default_factory=list)


def map_status(raw: Any) -> str:
    """Status canônico §7.12.2 a partir do ``status`` cru do payload."""
    if raw is None:
        return "unknown"
    value = str(raw).strip().lower().replace("-", "_").replace(" ", "_")
    if not value:
        return "unknown"
    if value == "active":
        return "active"
    if value in _STATUS_PAUSED:
        return "paused"
    if value in _STATUS_ENDED:
        return "ended"
    return "unknown"


def _last_mapping(queries: Mapping[str, Sequence[Any]], name: str) -> Mapping[str, Any]:
    for value in reversed(list(queries.get(name, []))):
        if isinstance(value, Mapping):
            return value
    return {}


def _int_exact(value: Any) -> int | None:
    if isinstance(value, bool) or value is None or isinstance(value, float):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            if "." in text:
                whole, _, fraction = text.partition(".")
                if fraction and set(fraction) == {"0"}:
                    try:
                        return int(whole or "0")
                    except ValueError:
                        return None
            return None
    return None


def _deep_value(document: Any, names: Sequence[str], *, max_nodes: int = 5_000) -> Any:
    """Busca BFS limitada dentro de um payload já extraído (nunca no HTML)."""
    wanted = set(names)
    queue: list[Any] = [document]
    visited = 0
    while queue and visited < max_nodes:
        current = queue.pop(0)
        visited += 1
        if isinstance(current, Mapping):
            for key, value in current.items():
                if key in wanted:
                    return value
            queue.extend(current.values())
        elif isinstance(current, list):
            queue.extend(current)
    return None


def _get_path(document: Any, dotted: str) -> Any:
    current = document
    for part in dotted.split("."):
        if not isinstance(current, Mapping):
            return None
        current = current.get(part)
    return current


def _first_str(*values: Any) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _canonical_url(url: str | None, external_id: str) -> str:
    if not url:
        return f"https://contentrewards.com/c/campaigns/{external_id}"
    parsed = urlparse(url)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    return url.split("?")[0].split("#")[0]


def _is_group_match(url: str | None) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    params = parse_qs(parsed.query, keep_blank_values=True)
    if "group" in params or "match" in params:
        return True
    return "/group/" in parsed.path or "group&match" in parsed.query


def _abs_cr_url(url: str) -> str:
    if url.startswith(("http://", "https://")):
        return url
    return f"{CR_HOST}/{url.lstrip('/')}"


def _hashtags_from_text(text: Any) -> list[str]:
    if not isinstance(text, str):
        return []
    out: list[str] = []
    for tag in _HASHTAG_RE.findall(text):
        if tag not in out:
            out.append(tag)
    return out


def _normalize_hashtags(raw: Any) -> list[str]:
    out: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                tag = item.strip().lstrip("#")
                if tag and tag not in out:
                    out.append(tag)
    return out


def _material_type(item: Mapping[str, Any], url: str) -> str:
    if "docs.google.com" in url:
        return "gdoc"
    media = str(item.get("mediaType", "")).lower()
    if media in {"png", "jpg", "jpeg", "webp", "gif", "svg", "avif", "image"}:
        return "image"
    if url.split("?")[0].lower().endswith(_IMAGE_EXTS):
        return "image"
    return "external"


def _materials_from_payload(base: Mapping[str, Any]) -> list[Material]:
    raw_list = _deep_value(base, ("referenceMaterial", "reference_material"))
    out: list[Material] = []
    if not isinstance(raw_list, list):
        return out
    for item in raw_list:
        if not isinstance(item, Mapping):
            continue
        url = item.get("url")
        if not isinstance(url, str) or not url:
            continue
        url = _abs_cr_url(url)
        title = _first_str(item.get("name"), item.get("title")) or url.rsplit("/", 1)[-1]
        out.append(Material(type=_material_type(item, url), title=title, url=url))
    return out


_MATERIAL_HOSTS = ("crusercontent.com", "docs.google.com", "drive.google.com")


def _materials_from_links(
    links: Sequence[Mapping[str, str]], existing: list[Material]
) -> list[Material]:
    seen = {m.url for m in existing}
    out = list(existing)
    for link in links:
        href = str(link.get("href", "")).strip()
        if not href or href in seen:
            continue
        host = urlparse(href).netloc
        if not any(host == h or host.endswith("." + h) for h in _MATERIAL_HOSTS):
            continue
        if "thumbnails" in href:
            continue  # capa, não material de referência
        text = str(link.get("text", "")).strip()
        if "docs.google.com" in href:
            kind = "gdoc"
        elif href.split("?")[0].lower().endswith(_IMAGE_EXTS):
            kind = "image"
        else:
            kind = "external"
        out.append(Material(type=kind, title=text or href.rsplit("/", 1)[-1], url=href))
        seen.add(href)
    return out


def _cover_url(base: Mapping[str, Any], card: Mapping[str, Any], links: Sequence[Mapping[str, str]]) -> str:
    for source in (base, card):
        for key in ("banner", "thumbnail", "coverUrl", "cover_url", "imageUrl", "image_url"):
            value = source.get(key)
            if isinstance(value, str) and value:
                return _abs_cr_url(value)
    for link in links:
        href = str(link.get("href", ""))
        if "crusercontent.com" in href and "thumbnails" in href:
            return href
    return ""


def _budget_pair_from_text(text: str, *, locale: str | None = None) -> tuple[int, int] | None:
    """Par gasto/total escrito na tela (fallback); o payload exato vence.

    O ``locale`` detectado é propagado ao parser (fix round 1/Important 1):
    sem isso, ``$1.250`` ambíguo no fallback inverte decimal/milhar (R4).
    """
    if not text:
        return None
    segments = [text]
    lowered = text.lower()
    for marker in ("orçamento", "orcamento", "budget"):
        idx = lowered.find(marker)
        if idx >= 0:
            segments.insert(0, text[idx:])
            break
    for segment in segments:
        for match in _PAIR_RE.finditer(segment):
            try:
                spent = parse_money(f"${match.group(1)}", locale=locale)
                total = parse_money(f"${match.group(2)}", locale=locale)
            except MoneyParseError:
                continue
            if total > 0:
                return spent, total
    return None


def detect_locale(text: str) -> str | None:
    """``pt-BR``/``en`` pelo texto visível ou pelos formatos de moeda; None se neutro."""
    if not text:
        return None
    lowered = text.lower()
    pt = any(word in lowered for word in ("orçamento", "lançada", "lançado", "participando"))
    pt_money = bool(re.search(r"\$\s*\d+,\d{2}\b", text))
    if pt or pt_money:
        return "pt-BR"
    if any(word in lowered for word in ("budget", "launched", "participating")):
        return "en"
    return None


def cpm_max_rate_cents(
    detail_or_card: Mapping[str, Any],
    terms: Mapping[str, Any],
    payout_cpm: Sequence[int],
) -> int | None:
    """Referência canônica §7.12.2: campo explícito, máx dos terms, máx do payout."""
    explicit = _deep_value(
        detail_or_card, ("cpmMaxRateCents", "cpm_max_rate_cents", "cpmMaxRate")
    )
    value = _int_exact(explicit)
    if value is not None:
        return value
    rate_map = detail_or_card.get("cpmRateCents") if isinstance(detail_or_card, Mapping) else None
    if isinstance(rate_map, Mapping):
        value = _int_exact(rate_map.get("max"))
        if value is not None:
            return value
    rates: list[int] = []
    terms_rows = _deep_value(terms, ("terms",)) if terms else None
    if isinstance(terms_rows, list):
        for row in terms_rows:
            if isinstance(row, Mapping):
                for name in ("rateCents", "rate_cents", "rate"):
                    rate = _int_exact(row.get(name))
                    if rate is not None:
                        rates.append(rate)
                        break
    if rates:
        return max(rates)
    return max(payout_cpm) if payout_cpm else None


def _payload_rule_links(base: Mapping[str, Any]) -> list[str]:
    """Links de ``rules.source.links`` do payload (fix round 1/I3a), em ordem.

    Caminho canônico ``configuration.rules.source.links`` (e ``rules.source``
    no detail/card); equivalente localizado por BFS limitada (mesmo teto de
    ``_deep_value``) procurando um mapeamento ``source`` com ``links``.
    """

    def _links_of(source: Any) -> list[str]:
        if isinstance(source, Mapping):
            links = source.get("links")
            if isinstance(links, list):
                return [str(x) for x in links if isinstance(x, str) and x]
        return []

    for dotted in ("configuration.rules.source", "rules.source"):
        current: Any = base
        for part in dotted.split("."):
            if not isinstance(current, Mapping) or part not in current:
                current = None
                break
            current = current[part]
        found = _links_of(current)
        if found:
            return found

    queue: list[Any] = [base]
    visited = 0
    while queue and visited < 5_000:
        current = queue.pop(0)
        visited += 1
        if isinstance(current, Mapping):
            if "source" in current:
                found = _links_of(current.get("source"))
                if found:
                    return found
            queue.extend(current.values())
        elif isinstance(current, list):
            queue.extend(current)
    return []


def parse_campaign(
    queries: Mapping[str, Sequence[Any]],
    *,
    external_id: str | None = None,
    url: str | None = None,
    captured_at: str,
    raw_ref: str = "",
    inner_text: str = "",
    links: Sequence[Mapping[str, str]] = (),
    locale: str | None = None,
    group_match: bool = False,
    episodes: Sequence[Episode] | None = None,
) -> ParsedCampaign:
    """Queries extraídas (+ texto/links) → ``ParsedCampaign`` com ``campaign/1``.

    ``episodes`` (F4, opcional): referências já extraídas de briefs externos
    (``parse.episodes.extract_episode_refs``/``merge_episode_refs``). Os links
    de ``configuration.rules.source.links`` do payload (fix round 1/I3a) são
    extraídos com ``origin="payload_rules"`` e mesclados depois dos recebidos
    (dedupe kind+id, recebidos primeiro; ``file`` replanejado no merge). Sem
    parâmetro e sem links no payload, ``episodes`` fica vazio.
    """
    warnings: list[str] = []

    def warn(code: str) -> None:
        if code not in warnings:
            warnings.append(code)

    detail = _last_mapping(queries, "campaigns/detail")
    card = _last_mapping(queries, "campaigns/discover-card")
    base: Mapping[str, Any] = detail or card
    if not detail:
        warn("detail_missing")
    terms = _last_mapping(queries, "payout-terms/mine")
    profile = _last_mapping(queries, "organizations/public-profile")
    summary_raw = _last_mapping(queries, "submissions/summary/campaign")

    resolved_id = external_id or _first_str(base.get("id"), card.get("id"))
    if not resolved_id and summary_raw:
        resolved_id = _first_str(summary_raw.get("campaignId"), summary_raw.get("campaign_id"))
    if not resolved_id and url:
        match = _UUID_RE.search(url)
        resolved_id = match.group(0) if match else ""
    if not resolved_id:
        raise ValueError("external_id_ausente: sem id no parâmetro, no payload ou na URL")

    if group_match or _is_group_match(url):
        warn("group_match_divergente")
    canonical_url = _canonical_url(url, resolved_id)

    detected_locale = locale or detect_locale(inner_text or "")
    if detected_locale is None:
        # Fix round 1 (Important 1): neutro não vira pt-BR silencioso — o
        # snapshot pode gravar locale None enquanto o modelo cai no default.
        warn("locale_missing")
    resolved_locale = detected_locale or "pt-BR"
    if detected_locale == "pt-BR" and inner_text:
        warn("locale_ptbr")

    normalized = normalize_queries(queries)
    for code in normalized.warnings:
        warn(code)

    # --- budget: payload exato primeiro; texto da tela só completa ausência.
    budget: Budget
    payload_total = _int_exact(
        _deep_value(base, ("budgetCents", "budget_cents", "budget"))
    )
    payload_spent = normalized.metrics.get("budget_spent_cents")
    if normalized.budget is not None:
        budget = normalized.budget
    else:
        pair = _budget_pair_from_text(inner_text or "", locale=detected_locale)
        if pair is not None and payload_total is None:
            text_spent, text_total = pair
            budget = Budget(
                spent_cents=payload_spent if payload_spent is not None else text_spent,
                total_cents=text_total,
            )
            warn("budget_from_text")
        elif payload_total is not None:
            budget = Budget(spent_cents=payload_spent or 0, total_cents=payload_total)
            warn("budget_spent_missing")
        else:
            budget = Budget(spent_cents=payload_spent or 0, total_cents=0)
            warn("budget_missing")
    if budget.total_cents == 0:
        # Total ausente/zero observado: nomeado, nunca progresso 0 inventado.
        warn("budget_missing")

    payload_bps = normalized.metrics.get("budget_progress_bps")
    if payload_bps is None:
        payload_bps = _int_exact(
            _deep_value(base, ("budgetProgressBps", "budget_progress_bps"))
        )
    if payload_bps is not None:
        progress_bps: int | None = payload_bps
    elif budget.total_cents > 0:
        progress_bps = budget.spent_cents * 10_000 // budget.total_cents
    else:
        progress_bps = None

    # --- identidade/agência/categoria/participantes
    org = base.get("organization") if isinstance(base.get("organization"), Mapping) else {}
    prof = profile.get("profile") if isinstance(profile.get("profile"), Mapping) else {}
    agency_name = _first_str(prof.get("name"), org.get("name"), profile.get("name"))
    agency_slug = _first_str(
        prof.get("handle"), prof.get("profileHandle"), org.get("profileHandle"), org.get("handle")
    )
    campaigns_launched = _int_exact(
        _get_path(profile, "stats.campaignsLaunched")
        or _deep_value(profile, ("campaignsLaunched", "campaigns_launched"))
    )
    if not agency_name:
        warn("agency_missing")
    agency = Agency(name=agency_name, slug=agency_slug, campaigns_launched=campaigns_launched or 0)

    raw_categories = (
        _deep_value(base, ("contentCategories", "categories", "category"))
        if base
        else None
    )
    category = ""
    if isinstance(raw_categories, list):
        for item in raw_categories:
            if isinstance(item, Mapping) and item.get("name"):
                category = str(item["name"])
                break
            if isinstance(item, str) and item:
                category = item
                break
    elif isinstance(raw_categories, str):
        category = raw_categories
    if not category:
        category = _first_str(_get_path(base, "configuration.content.category"))
    if not category:
        warn("category_missing")

    participants = normalized.metrics.get("creator_count")
    if participants is None:
        participants = _int_exact(_deep_value(base, ("creatorCount", "creator_count")))
    if participants is None:
        participants = 0
        warn("participants_missing")

    title = _first_str(base.get("name"), base.get("title"), card.get("name"))
    if not title and inner_text:
        first = next((ln.strip() for ln in inner_text.splitlines() if ln.strip()), "")
        title = first.split(" | Content Rewards")[0].strip()
    if not title:
        warn("title_missing")

    raw_status = base.get("status") if base else None
    if raw_status is None or (isinstance(raw_status, str) and not raw_status.strip()):
        warn("status_missing")
    status = map_status(raw_status)
    if status == "unknown" and raw_status not in (None, ""):
        warn("status_unknown")

    launched_text = ""
    for line in (inner_text or "").splitlines():
        stripped = line.strip()
        if stripped.lower().startswith(("lançada", "lançado", "lancada", "launched")):
            launched_text = stripped
            break

    # --- briefing: hashtags de rules.caption, fallback p/ guidelines.
    hashtags = _normalize_hashtags(
        _get_path(base, "rules.caption.hashtags")
        or _get_path(base, "configuration.rules.caption.hashtags")
        or _deep_value(base, ("hashtags",))
    )
    if not hashtags:
        guidelines = _first_str(
            base.get("guidelines"),
            _get_path(base, "configuration.content.guidelines"),
            _deep_value(base, ("guidelines",)),
        )
        hashtags = _hashtags_from_text(guidelines)
    if not hashtags:
        warn("hashtags_missing")
    description = _first_str(
        base.get("description"), _get_path(base, "configuration.content.description")
    )
    if not description:
        warn("description_missing")

    materials = _materials_from_links(list(links), _materials_from_payload(base))
    if not materials:
        warn("materials_missing")
    cover_url = _cover_url(base, card, list(links))
    if not cover_url:
        warn("cover_missing")

    summary: SubmissionsSummary | None = None
    if summary_raw:
        summary = SubmissionsSummary(
            submission_count=_int_exact(summary_raw.get("submissionCount", summary_raw.get("submission_count"))),
            approved_count=_int_exact(summary_raw.get("approvedCount", summary_raw.get("approved_count"))),
            non_rejected_count=_int_exact(
                summary_raw.get("nonRejectedCount", summary_raw.get("non_rejected_count"))
            ),
        )

    paid_platforms: list[str] = []
    for row in normalized.payout:
        if row.platform not in paid_platforms:
            paid_platforms.append(row.platform)
    if not paid_platforms:
        oauth = _deep_value(base, ("oauthPlatforms", "oauth_platforms"))
        if isinstance(oauth, list):
            paid_platforms = [str(x) for x in oauth if isinstance(x, str) and x]
    if not normalized.payout:
        warn("payout_missing")

    # Fix round 1 (I3a): refs de rules.source.links do payload entram depois
    # dos episodes= recebidos (origin="payload_rules"); merge deduplica por
    # (kind, video_id) com os recebidos primeiro e replaneja o file.
    merged_episodes = merge_episode_refs(
        [
            list(episodes) if episodes else [],
            *(
                extract_episode_refs(link, origin="payload_rules")
                for link in _payload_rule_links(base)
            ),
        ]
    )

    cpm_max = cpm_max_rate_cents(
        base, terms, [row.cpm_cents for row in normalized.payout]
    )
    campaign = Campaign(
        source="contentrewards",
        external_id=resolved_id,
        url=canonical_url,
        title=title,
        captured_at=captured_at,
        agency=agency,
        status=status,
        category=category,
        participants=participants,
        launched_text=launched_text,
        payout=list(normalized.payout),
        budget=budget,
        briefing=Briefing(description=description, caption_hashtags=hashtags),
        materials=materials,
        cover=Cover(url=cover_url, path=""),
        episodes=merged_episodes,
        channels=Channels(paid_platforms=paid_platforms, suggested=[], confirmed=None),
        warnings=warnings,
        raw_ref=raw_ref,
        locale=resolved_locale,
        cpm_max_rate_cents=cpm_max,
        top_clips=list(normalized.top_clips),
        leaderboard=list(normalized.leaderboard),
    )

    return ParsedCampaign(
        campaign=campaign,
        budget_progress_bps=progress_bps,
        cpm_max_rate_cents=cpm_max,
        submissions_summary=summary,
        metrics=dict(normalized.metrics),
        top_clips=list(normalized.top_clips),
        leaderboard=list(normalized.leaderboard),
    )
