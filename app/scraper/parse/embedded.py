"""Parser puro de payloads React Query embutidos no Content Rewards.

A busca usa apenas âncoras ``queryKey`` e objetos delimitados por brace-balance.
Nenhuma regex percorre o HTML inteiro. Cada candidato fica numa janela limitada;
HTML cru e strings RSC/JS já escapadas são aceitos sem dependência de browser.
"""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from ..models import (
    Budget,
    LeaderboardEntry,
    Payout,
    PayoutCountry,
    TopClip,
    canonical_json,
    loads_json,
)

ALLOWED_QUERY_KEYS = (
    "campaigns/detail",
    "campaign-intake/status",
    "payout-terms/mine",
    "submissions/summary/campaign",
    "campaign-disclaimer",
    "organizations/public-profile",
    "campaigns/discover-card",
    # F9: página /c/submissions (recon 2026-12-14) — contagens + feed paginado.
    "submissions/counts/clip",
    "submissions/feed/pending/newest/clip",
    # Métricas públicas do Flight RSC (topClips/topEarners): NÃO é queryKey
    # dehydrated — vem do objeto metrics rico nas strings __next_f.push
    # (ver extract_public_metrics). Entra na allowlist p/ normalize/parse.
    "campaigns/public-metrics",
)

# Ordem canônica = views desc (mesma do golden); rank do payload é só rótulo.
TOP_CLIPS_AVISO_PARCIAL = "top_clips_payload_so_traz_{n}_itens_top10_ainda_indisponivel"

_RAW_ANCHOR = '"queryKey"'
_ESCAPED_ANCHOR = r'\"queryKey\"'
_PREFIX_CHARS = 4_096
_DEFAULT_WINDOW_CHARS = 262_144
_MAX_CANDIDATES = 12
_MAX_ANCHORS = 1_000


@dataclass
class ParsedPayload:
    """Resultado parcial e explícito; queries cruas continuam disponíveis."""

    queries: dict[str, list[Any]] = field(default_factory=dict)
    budget: Budget | None = None
    payout: list[Payout] = field(default_factory=list)
    metrics: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    # Flight público (campaigns/public-metrics): melhores clipes + ranking.
    top_clips: list[TopClip] = field(default_factory=list)
    leaderboard: list[LeaderboardEntry] = field(default_factory=list)


def _balanced_end(text: str, start: int = 0) -> int | None:
    """Retorna o fim exclusivo de um objeto/array JSON, respeitando strings."""
    if start >= len(text) or text[start] not in "{[":
        return None
    stack: list[str] = []
    in_string = False
    escaped = False
    pairs = {"}": "{", "]": "["}
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "{[":
            stack.append(char)
        elif char in "}]":
            if not stack or stack.pop() != pairs[char]:
                return None
            if not stack:
                return index + 1
    return None


def _unescape_js_window(text: str) -> str:
    """Decodifica uma janela de string JS/RSC, preservando escapes do JSON interno."""
    out: list[str] = []
    index = 0
    simple = {
        '"': '"',
        "\\": "\\",
        "/": "/",
        "b": "\b",
        "f": "\f",
        "n": "\n",
        "r": "\r",
        "t": "\t",
    }
    while index < len(text):
        char = text[index]
        if char != "\\":
            out.append(char)
            index += 1
            continue
        if index + 1 >= len(text):
            out.append("\\")
            break
        code = text[index + 1]
        if code == "u" and index + 6 <= len(text):
            digits = text[index + 2 : index + 6]
            try:
                out.append(chr(int(digits, 16)))
            except ValueError:
                out.append("\\u" + digits)
            index += 6
            continue
        replacement = simple.get(code)
        if replacement is None:
            # Escape desconhecido é mantido: o json.loads decide se é válido.
            out.extend(("\\", code))
        else:
            out.append(replacement)
        index += 2
    return "".join(out)


def _query_name(query_key: Any, allowlist: Sequence[str]) -> str | None:
    """Aceita tanto ``['campaigns/detail', id]`` quanto ``['campaigns','detail',id]``."""
    parts = query_key if isinstance(query_key, list) else [query_key]
    strings: list[str] = []
    for part in parts:
        if not isinstance(part, str):
            break
        strings.append(part)
    for name in allowlist:
        if strings and strings[0] == name:
            return name
        segments = name.split("/")
        if strings[: len(segments)] == segments:
            return name
    return None


def _candidate_starts(document: str, anchor: int) -> Iterable[int]:
    lower = max(0, anchor - _PREFIX_CHARS)
    cursor = anchor
    for _ in range(_MAX_CANDIDATES):
        start = document.rfind("{", lower, cursor)
        if start < 0:
            break
        yield start
        cursor = start


def _query_data(query: Mapping[str, Any]) -> Any:
    state = query.get("state")
    if isinstance(state, Mapping) and "data" in state:
        return state["data"]
    return query.get("data")


def _parse_at(
    document: str,
    anchor: int,
    *,
    escaped: bool,
    allowlist: Sequence[str],
    max_window_chars: int,
) -> tuple[str, Any, str] | None:
    """Tenta os ``{`` próximos da âncora; devolve nome, data e código de erro."""
    failure = "query_objeto_ausente"
    for start in _candidate_starts(document, anchor):
        window = document[start : start + max_window_chars]
        if escaped:
            window = _unescape_js_window(window)
        end = _balanced_end(window)
        if end is None:
            failure = "query_janela_ou_balanceamento_incompleto"
            continue
        try:
            query = loads_json(window[:end])
        except (ValueError, TypeError):
            failure = "query_json_invalido"
            continue
        if not isinstance(query, Mapping) or "queryKey" not in query:
            continue
        name = _query_name(query["queryKey"], allowlist)
        if name is None:
            return None
        if not (isinstance(query.get("state"), Mapping) and "data" in query["state"]) and "data" not in query:
            return name, None, "query_sem_data"
        return name, _query_data(query), ""
    return None if failure == "query_objeto_ausente" else (ALLOWED_QUERY_KEYS[0], None, failure)


def _extract(
    document: str,
    allowlist: Sequence[str],
    max_window_chars: int,
) -> tuple[dict[str, list[Any]], list[str]]:
    if not isinstance(document, str):
        raise TypeError("documento deve ser texto HTML ou payload desescapado")
    if max_window_chars < 32:
        raise ValueError("max_window_chars deve ser >= 32")

    allowed = tuple(dict.fromkeys(allowlist))
    unknown = set(allowed) - set(ALLOWED_QUERY_KEYS)
    if unknown:
        raise ValueError(f"queryKeys fora da allowlist global: {sorted(unknown)}")

    queries: dict[str, list[Any]] = {name: [] for name in allowed}
    warnings: list[str] = []
    seen: set[str] = set()
    cursor = 0
    anchors = 0
    while cursor < len(document) and anchors < _MAX_ANCHORS:
        raw = document.find(_RAW_ANCHOR, cursor)
        escaped = document.find(_ESCAPED_ANCHOR, cursor)
        positions = [(pos, False) for pos in [raw] if pos >= 0]
        positions += [(pos, True) for pos in [escaped] if pos >= 0]
        if not positions:
            break
        anchor, is_escaped = min(positions, key=lambda item: item[0])
        cursor = anchor + (_ESCAPED_ANCHOR.__len__() if is_escaped else _RAW_ANCHOR.__len__())
        anchors += 1
        parsed = _parse_at(
            document,
            anchor,
            escaped=is_escaped,
            allowlist=allowed,
            max_window_chars=max_window_chars,
        )
        if parsed is None:
            continue
        name, data, warning = parsed
        if warning:
            warnings.append(warning)
            continue
        # RSC pode repetir o mesmo estado em mais de um script; replay não duplica.
        fingerprint = canonical_json({"data": data, "queryKey": name})
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        queries[name].append(data)
    if anchors >= _MAX_ANCHORS:
        warnings.append("query_limite_ancoras")
    return queries, warnings


def extract_queries(
    document: str,
    *,
    allowlist: Sequence[str] = ALLOWED_QUERY_KEYS,
    max_window_chars: int = _DEFAULT_WINDOW_CHARS,
) -> dict[str, list[Any]]:
    """Extrai somente os objetos ``state.data`` das queryKeys permitidas."""
    queries, _ = _extract(document, allowlist, max_window_chars)
    return queries


def extract_queries_with_warnings(
    document: str,
    *,
    allowlist: Sequence[str] = ALLOWED_QUERY_KEYS,
    max_window_chars: int = _DEFAULT_WINDOW_CHARS,
) -> tuple[dict[str, list[Any]], list[str]]:
    """Como ``extract_queries``, mas preserva os warnings do extrator.

    Quem descarta o segundo elemento (``extract_queries``) perde a razão
    nomeada de cada âncora rejeitada (``query_sem_data``, JSON inválido,
    janela incompleta) — o diagnóstico do ``payload_ausente`` precisa deles.
    """
    return _extract(document, allowlist, max_window_chars)


_NEXT_F_PUSH_RE = re.compile(r'self\.__next_f\.push\(\[1,"(?:\\.|[^"\\])*"\]\)')
_NEXT_F_PAYLOAD_RE = re.compile(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)')
_PUBLIC_METRICS_ANCHORS = ('"metricsUpdatedAt"', r'\"metricsUpdatedAt\"')
_PUBLIC_METRICS_BACKTRACK_CHARS = 20_000


def _joined_next_f(document: str) -> str:
    """Concatena os payloads ``self.__next_f.push([1,"…"])`` (RSC) já desescapados.

    Reusa o mesmo par do ``_extract`` (``loads_json`` p/ a string + janela de
    desescape); push quebrado é ignorado (o resto do documento segue).
    """
    partes: list[str] = []
    for match in _NEXT_F_PAYLOAD_RE.finditer(document):
        try:
            valor = loads_json(f'"{match.group(1)}"')
        except (ValueError, TypeError):
            continue
        if isinstance(valor, str):
            partes.append(valor)
    return "".join(partes)


def extract_public_metrics(document: str) -> dict[str, Any]:
    """Objeto ``metrics`` rico do Flight público (topClips/topEarners/exampleClips).

    O detalhe via API e o dehydrated público trazem só os 6 escalares; o
    objeto rico (`metricsUpdatedAt` + arrays) vive nas strings RSC
    ``self.__next_f.push``. Estratégia sem regex no HTML inteiro: ancora em
    ``metricsUpdatedAt`` (cru ou escapado), volta no máximo
    ``_PUBLIC_METRICS_BACKTRACK_CHARS`` chars até o ``{`` balanceado que
    parseia como objeto com ``metricsUpdatedAt`` — o mesmo brace-balance de
    ``_balanced_end``/``_candidate_starts``. Sem âncora = ``{}`` (sem payload).
    """
    return _public_metrics_de_texto(_joined_next_f(document)) or _public_metrics_de_texto(
        _unescape_js_window(document))


def _public_metrics_de_texto(texto: str) -> dict[str, Any]:
    if not texto:
        return {}
    for anchor_text in _PUBLIC_METRICS_ANCHORS:
        pos = texto.find(anchor_text)
        while pos >= 0:
            base = max(0, pos - _PUBLIC_METRICS_BACKTRACK_CHARS)
            for start in _candidate_starts(texto, pos):
                if start < base:
                    break
                end = _balanced_end(texto, start)
                if end is None:
                    continue
                try:
                    obj = loads_json(texto[start:end])
                except (ValueError, TypeError):
                    continue
                if isinstance(obj, Mapping) and "metricsUpdatedAt" in obj:
                    return dict(obj)
            pos = texto.find(anchor_text, pos + 1)
    return {}


def diagnostico_extracao(
    document: str,
    queries: Mapping[str, list[Any]],
    warnings: Sequence[str],
) -> str:
    """Resumo só-nomes/contagens p/ diagnóstico — nunca HTML cru nem URL.

    Conta as âncoras ``"queryKey"`` (a forma escapada ``\\"queryKey\\"``
    contém a crua como substring, então uma contagem cobre as duas sem
    dobrar), lista as chaves da allowlist presentes no documento (forma
    cheia ``"campaigns/detail"`` ou segmentada ``"campaigns","detail"``,
    crua ou escapada), as contagens de payload de detalhe/discover-card e
    os códigos de warning únicos do extrator.
    """
    presentes: list[str] = []
    for name in ALLOWED_QUERY_KEYS:
        segmentada = '","'.join(name.split("/"))
        formas = (
            f'"{name}"',
            f'\\"{name}\\"',
            f'"{segmentada}"',
            f'\\"{segmentada}\\"',
        )
        if any(forma in document for forma in formas):
            presentes.append(name)
    unicos = list(dict.fromkeys(warnings))
    return (
        f"anchors_queryKey={document.count(_RAW_ANCHOR)};"
        f"allowlist_present={','.join(presentes) or '-'};"
        f"payloads=campaigns/detail:{len(queries.get('campaigns/detail', []))},"
        f"campaigns/discover-card:{len(queries.get('campaigns/discover-card', []))};"
        f"warnings={','.join(unicos) or '-'}"
    )


def _first_mapping(queries: Mapping[str, list[Any]], name: str) -> Mapping[str, Any]:
    for value in reversed(queries.get(name, [])):
        if isinstance(value, Mapping):
            return value
    return {}


def _deep_value(document: Any, names: Sequence[str], *, max_nodes: int = 5_000) -> Any:
    """Busca pequena e limitada dentro de UM data já extraído, nunca no HTML."""
    wanted = set(names)
    queue = deque([document])
    visited = 0
    while queue and visited < max_nodes:
        current = queue.popleft()
        visited += 1
        if isinstance(current, Mapping):
            for key, value in current.items():
                if key in wanted:
                    return value
            queue.extend(current.values())
        elif isinstance(current, list):
            queue.extend(current)
    return None


def _deep_mapping(document: Any, names: Sequence[str]) -> Mapping[str, Any]:
    value = _deep_value(document, names)
    return value if isinstance(value, Mapping) else {}


def _integer(value: Any) -> int | None:
    """Inteiro exato do payload; ``float`` nunca vira centavo."""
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
                whole, fraction = text.split(".", 1)
                if fraction and set(fraction) == {"0"}:
                    try:
                        return int(whole or "0")
                    except ValueError:
                        return None
            return None
    return None


def _cents_value(value: Any) -> int | None:
    """Centavos inteiros como já vêm no payload (``*Cents``/``rate``)."""
    return _integer(value)


def _budget(detail: Mapping[str, Any], warnings: list[str]) -> Budget | None:
    metrics = _deep_mapping(detail, ("metrics",))
    # Formatos reais: detail.budgetCents ou detail.configuration.budget.
    total = _cents_value(
        _deep_value(detail, ("budgetCents", "budget_cents", "budget"))
    )
    spent_raw = _deep_value(metrics, ("budgetSpentCents", "budget_spent_cents"))
    if spent_raw is None:
        spent_raw = _deep_value(detail, ("budgetSpentCents", "budget_spent_cents"))
    spent = _cents_value(spent_raw)
    if total is None or spent is None:
        if detail:
            warnings.append("budget_incompleto")
        return None
    return Budget(spent_cents=spent, total_cents=total)


def _metric_values(detail: Mapping[str, Any]) -> dict[str, int]:
    metrics = _deep_mapping(detail, ("metrics",))
    fields = {
        "approved_submission_count": ("approvedSubmissionCount", "approved_submission_count"),
        "budget_progress_bps": ("budgetProgressBps", "budget_progress_bps"),
        "budget_spent_cents": ("budgetSpentCents", "budget_spent_cents"),
        "creator_count": ("creatorCount", "creator_count"),
        "paid_out_cents": ("paidOutCents", "paid_out_cents"),
        "total_views": ("totalViews", "total_views"),
    }
    out: dict[str, int] = {}
    for target, names in fields.items():
        value = _integer(_deep_value(metrics, names))
        if value is not None:
            out[target] = value
    return out


def _field_cents(row: Mapping[str, Any], names: Sequence[str]) -> int | None:
    for name in names:
        if name in row:
            return _cents_value(row.get(name))
    return None


def _country_codes(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for code in raw:
        if isinstance(code, str) and code:
            normalized = "UK" if code == "GB" else code
            if normalized not in out:
                out.append(normalized)
    return out


def _base_rows(
    rows: list[Any],
    rate_names: Sequence[str],
    min_names: Sequence[str],
    max_names: Sequence[str],
    warnings: list[str],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        platform = row.get("platform")
        if not isinstance(platform, str) or not platform:
            warnings.append("payout_plataforma_ausente")
            continue

        def _get(names: Sequence[str]) -> int | None:
            for name in names:
                if name in row:
                    value = _cents_value(row.get(name))
                    if value is None:
                        warnings.append(f"payout_valor_invalido:{platform}")
                    return value
            return 0

        rate = _get(rate_names)
        minimum = _get(min_names)
        maximum = _get(max_names)
        if rate is None or minimum is None or maximum is None:
            continue
        out.append(
            {
                "platform": platform,
                "base_cents": rate,
                "min_cents": minimum,
                "max_cents": maximum,
                "rates": [rate],
                "by_country": [],
            }
        )
    return out


def _payout(
    detail: Mapping[str, Any], terms: Mapping[str, Any], warnings: list[str]
) -> list[Payout]:
    model = _deep_mapping(terms, ("payoutModel", "payout_model", "payout"))
    if not model and any(key in terms for key in ("base", "rates")):
        model = terms
    if not model:
        model = _deep_mapping(detail, ("payoutModel", "payout_model", "payout"))
    if not model and any(key in detail for key in ("base", "rates")):
        model = detail

    rows: list[dict[str, Any]] | None = None
    tiers_model: list[Any] = []
    mode = "ate"

    # Formato real de payout-terms/mine: {"terms": [{platform, rateCents, ...}]}.
    terms_rows = _deep_value(terms, ("terms",))
    if isinstance(terms_rows, list) and terms_rows:
        rows = _base_rows(
            terms_rows,
            ("rateCents", "rate_cents", "rate"),
            ("minPayoutCents", "min_payout_cents", "minPayout", "min_payout"),
            ("maxPayoutCents", "max_payout_cents", "maxPayout", "max_payout"),
            warnings,
        )

    # Formato do YAML/modelo: {"base": [...], "tiers": [{overrides}]}.
    if rows is None and model:
        base = model.get("base", model.get("rates", []))
        if isinstance(base, list):
            rows = _base_rows(
                base,
                ("rateCents", "rate_cents", "rate"),
                ("minPayoutCents", "min_payout_cents", "minPayout", "min_payout"),
                ("maxPayoutCents", "max_payout_cents", "maxPayout", "max_payout"),
                warnings,
            )
            tiers_raw = model.get("tiers", [])
            tiers_model = tiers_raw if isinstance(tiers_raw, list) else []
            mode = str(model.get("cpmMode", model.get("cpm_mode", "ate")))

    # Formato real do detalhe: configuration.payoutModel e uma lista.
    if rows is None:
        model_list = _deep_value(detail, ("payoutModel", "payout_model"))
        if not isinstance(model_list, list):
            model_list = _deep_value(terms, ("payoutModel", "payout_model"))
        if isinstance(model_list, list):
            rows = _base_rows(
                model_list,
                ("rateCents", "rate_cents", "rate"),
                ("minPayoutCents", "min_payout_cents", "minPayout", "min_payout"),
                ("maxPayoutCents", "max_payout_cents", "maxPayout", "max_payout"),
                warnings,
            )

    if rows is None:
        if detail or terms:
            warnings.append("payout_ausente")
        return []

    # Formato real de geoRates: tiers por plataforma + restOfWorld.
    geo = _deep_mapping(detail, ("geoRates", "geo_rates"))
    geo_tiers = geo.get("tiers") if isinstance(geo, Mapping) else None
    if isinstance(geo_tiers, list) and geo_tiers:
        groups: dict[str, dict[str, Any]] = {}
        order: list[str] = []
        for tier in geo_tiers:
            if not isinstance(tier, Mapping):
                continue
            label = str(tier.get("label", ""))
            if label not in groups:
                groups[label] = {"countries": [], "rates": {}}
                order.append(label)
            for code in _country_codes(tier.get("countries")):
                if code not in groups[label]["countries"]:
                    groups[label]["countries"].append(code)
            platform = tier.get("platform")
            rate = _field_cents(tier, ("rateCents", "rate_cents", "rate"))
            if isinstance(platform, str) and rate is not None:
                groups[label]["rates"][platform] = rate
        for label in order:
            data = groups[label]
            for row in rows:
                rate = data["rates"].get(row["platform"], row["base_cents"])
                row["rates"].append(rate)
                row["by_country"].append(
                    PayoutCountry(
                        tier=label,
                        countries=list(data["countries"]),
                        cpm_cents=rate,
                    )
                )
        rest_raw = geo.get("restOfWorld", geo.get("rest_of_world", []))
        rest_rates: dict[str, int] = {}
        if isinstance(rest_raw, list):
            for item in rest_raw:
                if isinstance(item, Mapping):
                    platform = item.get("platform")
                    rate = _field_cents(item, ("rateCents", "rate_cents", "rate"))
                    if isinstance(platform, str) and rate is not None:
                        rest_rates[platform] = rate
        for row in rows:
            if row["platform"] in rest_rates:
                rate = rest_rates[row["platform"]]
                row["rates"].append(rate)
                row["by_country"].append(
                    PayoutCountry(tier="outros", countries=[], cpm_cents=rate)
                )
    elif tiers_model:
        for row in rows:
            platform = row["platform"]
            for tier in tiers_model:
                if not isinstance(tier, Mapping):
                    continue
                rate = row["base_cents"]
                overrides = tier.get("overrides", [])
                if isinstance(overrides, list):
                    for override in overrides:
                        if isinstance(override, Mapping) and override.get("platform") == platform:
                            rate = _field_cents(
                                override, ("rateCents", "rate_cents", "rate")
                            )
                            break
                if rate is None:
                    warnings.append(f"payout_tier_invalido:{platform}")
                    continue
                row["rates"].append(rate)
                row["by_country"].append(
                    PayoutCountry(
                        tier=str(tier.get("label", "")),
                        countries=_country_codes(tier.get("countries")),
                        cpm_cents=rate,
                    )
                )

    return [
        Payout(
            platform=row["platform"],
            cpm_cents=max(row["rates"]),
            cpm_mode=mode,
            min_clip_cents=row["min_cents"],
            max_clip_cents=row["max_cents"],
            by_country=row["by_country"],
        )
        for row in rows
    ]


def _top_clips_de(metrics_publico: Mapping[str, Any], warnings: list[str]) -> list[TopClip]:
    """``topClips`` do metrics público → ``TopClip`` ordenado por views desc.

    Ordem do golden: views desc, desempate rank asc. Item sem
    ``username``/``totalViews`` é normalizado com campo vazio/0 (nunca
    chute); <10 itens = warning nomeado (formato do golden Sean).
    """
    bruto = metrics_publico.get("topClips") if metrics_publico else None
    if not isinstance(bruto, list) or not bruto:
        return []
    clips: list[TopClip] = []
    for item in bruto:
        if not isinstance(item, Mapping):
            warnings.append("top_clip_sem_objeto")
            continue
        video = item.get("videoUrl")
        clips.append(TopClip(
            rank=_integer(item.get("rank")) or 0,
            platform=str(item.get("platform") or "").strip().lower(),
            user=str(item.get("username") or "").strip(),
            views=_integer(item.get("totalViews")) or 0,
            submission_id=str(item.get("submissionId") or "").strip(),
            post=str(item.get("postUrl") or "").strip(),
            video_cdn=str(video).strip() if isinstance(video, str) and video.strip() else None,
            title=str(item.get("title") or "").strip(),
        ))
    clips.sort(key=lambda c: (-c.views, c.rank))
    if 0 < len(clips) < 10:
        warnings.append(TOP_CLIPS_AVISO_PARCIAL.format(n=len(clips)))
    return clips


def _leaderboard_de(metrics_publico: Mapping[str, Any]) -> list[LeaderboardEntry]:
    """``topEarners`` do metrics público, só com usuário resolvido.

    Payload pode vir redigido (``username=None``/centavos null); linha sem
    usuário não projeta (não inventa nome) — o ranking fica vazio nesse caso.
    """
    bruto = metrics_publico.get("topEarners") if metrics_publico else None
    if not isinstance(bruto, list):
        return []
    entries: list[LeaderboardEntry] = []
    for item in bruto:
        if not isinstance(item, Mapping):
            continue
        user = str(item.get("username") or "").strip()
        if not user:
            continue
        entries.append(LeaderboardEntry(
            rank=_integer(item.get("rank")) or 0,
            user=user,
            earned_cents=_integer(item.get("earnedCents")),
            total_views=_integer(item.get("totalViews")),
        ))
    entries.sort(key=lambda e: e.rank)
    return entries


def normalize_queries(
    queries: Mapping[str, list[Any]],
    *,
    warnings: list[str] | None = None,
) -> ParsedPayload:
    """Normaliza queries já extraídas (mesma semântica de ``parse_payload``).

    Permite ao parser de campanha reutilizar budget/payout/métricas sem
    duplicar as regras nem re-serializar os payloads em HTML sintético.
    """
    warnings = list(warnings) if warnings is not None else []
    detail = _first_mapping(queries, "campaigns/detail")
    if not detail:
        detail = _first_mapping(queries, "campaigns/discover-card")
        if detail:
            warnings.append("campaign_detail_ausente_usando_discover_card")
    terms = _first_mapping(queries, "payout-terms/mine")
    publico = _first_mapping(queries, "campaigns/public-metrics")
    avisos_topclips: list[str] = []
    # O detail público dehydrated pode trazer o metrics rico embutido
    # (documento antigo): sem query dedicada, vale o metrics do detalhe.
    if not publico:
        metrics_detalhe = detail.get("metrics") if isinstance(detail, Mapping) else None
        if isinstance(metrics_detalhe, Mapping) and (
            "topClips" in metrics_detalhe or "topEarners" in metrics_detalhe
        ):
            publico = metrics_detalhe
    top_clips = _top_clips_de(publico, avisos_topclips)
    for code in avisos_topclips:
        if code not in warnings:
            warnings.append(code)
    return ParsedPayload(
        queries=dict(queries),
        budget=_budget(detail, warnings),
        payout=_payout(detail, terms, warnings),
        metrics=_metric_values(detail),
        warnings=warnings,
        top_clips=top_clips,
        leaderboard=_leaderboard_de(publico),
    )


def parse_payload(
    document: str,
    *,
    max_window_chars: int = _DEFAULT_WINDOW_CHARS,
) -> ParsedPayload:
    """Extrai as queries do documento e normaliza budget/payout/métricas.

    O detalhe tem precedência sobre o discover-card. Os valores monetários são
    derivados diretamente dos centavos inteiros; nunca passam por float.
    """
    queries, warnings = _extract(document, ALLOWED_QUERY_KEYS, max_window_chars)
    publico = extract_public_metrics(document)
    if publico and not queries.get("campaigns/public-metrics"):
        queries["campaigns/public-metrics"] = [publico]
    return normalize_queries(queries, warnings=warnings)
