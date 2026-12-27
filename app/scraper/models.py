"""Modelo ``clippia/scraper/campaign/1``; dinheiro sempre em centavos inteiros."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, is_dataclass
from typing import Any, ClassVar, Mapping

CAMPAIGN_SCHEMA = "clippia/scraper/campaign/1"
PARSER_VERSION = 1


class _NumeroJson(str):
    """Número JSON preservado como texto decimal exato (nunca ``float``)."""


def _integer_cents(value: Any) -> int:
    """Aceita centavos inteiros (int ou texto inteiro); recusa float/bool."""
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError("centavos devem ser inteiros, nunca float")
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
                    return int(whole or "0")
            raise ValueError(f"centavos inválidos: {value!r}") from None
    raise TypeError("centavos devem ser inteiros")


def _dollars_to_cents(value: Any) -> int:
    """Converte dólares decimais exatos (ex.: ``1.25``) para centavos inteiros.

    Aceito apenas para ler o exemplo `*_usd` do §7.3; a escrita usa `*_cents`.
    """
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError("valor em dólares não pode ser float; veio centavos ou texto decimal")
    if isinstance(value, int):
        return value * 100
    text = str(value).strip()
    sign = -1 if text.startswith("-") else 1
    if text[:1] in "+-":
        text = text[1:]
    if "e" in text or "E" in text or not text:
        raise ValueError(f"valor em dólares inválido: {value!r}")
    whole, dot, fraction = text.partition(".")
    if not whole.isdigit() or (dot and not fraction.isdigit()):
        raise ValueError(f"valor em dólares inválido: {value!r}")
    if len(fraction) > 2:
        raise ValueError("valor em dólares com mais de 2 casas não é centavo exato")
    cents = int(whole or "0") * 100 + int((fraction + "00")[:2] or "0")
    return sign * cents


def _get_cents(raw: Mapping[str, Any], cents_name: str, usd_name: str) -> int:
    if cents_name in raw:
        return _integer_cents(raw[cents_name])
    if usd_name in raw:
        return _dollars_to_cents(raw[usd_name])
    return 0


def canonical_json(value: Any) -> str:
    """Serializa dataclasses/mappings de forma estável e sem espaços extras.

    Chaves são ordenadas (equivalente a ``sort_keys=True``), arrays mantêm a
    ordem e inteiros permanecem inteiros. ``float`` é recusado.
    """
    if is_dataclass(value) and not isinstance(value, type):
        value = asdict(value)
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, _NumeroJson):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        raise TypeError("float não pertence ao contrato; use centavos inteiros")
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, Mapping):
        items = []
        for key in sorted(value):
            if not isinstance(key, str):
                raise TypeError("chaves JSON devem ser strings")
            items.append(f"{json.dumps(key, ensure_ascii=False)}:{canonical_json(value[key])}")
        return "{" + ",".join(items) + "}"
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(canonical_json(item) for item in value) + "]"
    raise TypeError(f"tipo não serializável no contrato: {type(value).__name__}")


def loads_json(text: str | bytes) -> Any:
    """Lê decimais como texto exato, sem converter para float."""
    def invalid_constant(value: str) -> None:
        raise ValueError(f"constante JSON inválida: {value}")

    return json.loads(text, parse_float=_NumeroJson, parse_constant=invalid_constant)


@dataclass
class JsonModel:
    """Conversão pública comum; a validação de entrada fica em ``Campaign``."""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return canonical_json(self)


@dataclass
class Agency(JsonModel):
    name: str = ""
    slug: str = ""
    campaigns_launched: int = 0


@dataclass
class PayoutCountry(JsonModel):
    tier: str = ""
    countries: list[str] = field(default_factory=list)
    cpm_cents: int = 0

    def __post_init__(self) -> None:
        self.cpm_cents = _integer_cents(self.cpm_cents)


@dataclass
class Payout(JsonModel):
    platform: str = ""
    cpm_cents: int = 0
    cpm_mode: str = "ate"
    min_clip_cents: int = 0
    max_clip_cents: int = 0
    by_country: list[PayoutCountry] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.cpm_cents = _integer_cents(self.cpm_cents)
        self.min_clip_cents = _integer_cents(self.min_clip_cents)
        self.max_clip_cents = _integer_cents(self.max_clip_cents)


@dataclass
class Budget(JsonModel):
    spent_cents: int = 0
    total_cents: int = 0
    remaining_cents: int | None = None

    def __post_init__(self) -> None:
        self.spent_cents = _integer_cents(self.spent_cents)
        self.total_cents = _integer_cents(self.total_cents)
        if self.remaining_cents is None:
            self.remaining_cents = self.total_cents - self.spent_cents
        else:
            self.remaining_cents = _integer_cents(self.remaining_cents)


@dataclass
class Briefing(JsonModel):
    description: str = ""
    caption_hashtags: list[str] = field(default_factory=list)


@dataclass
class Material(JsonModel):
    type: str = ""
    title: str = ""
    url: str = ""


@dataclass
class Cover(JsonModel):
    url: str = ""
    path: str = ""


@dataclass
class Episode(JsonModel):
    kind: str = ""
    video_id: str = ""
    title: str = ""
    duration_text: str = ""
    file: str = ""
    origin: str = ""
    # F5: URL de origem SANITIZADA (parse.episodes.sanitize_url) quando o
    # extractor a viu; "" em snapshots antigos — o download reconstrói a
    # canônica p/ YouTube/Drive e falha nomeado no Dropbox (sem path não há
    # como reconstruir). Default "" mantém JSON antigo carregável.
    url: str = ""


@dataclass
class ChannelSuggestion(JsonModel):
    platform: str = ""
    integration_id: str = ""
    origin: str = "postiz:groups"


@dataclass
class Channels(JsonModel):
    paid_platforms: list[str] = field(default_factory=list)
    suggested: list[ChannelSuggestion] = field(default_factory=list)
    confirmed: dict[str, Any] | None = None


@dataclass
class Locked(JsonModel):
    materials: int = 0
    rules: int = 0


@dataclass
class TopClip(JsonModel):
    """Melhor clipe público (``metrics.topClips`` do Flight público da campanha).

    ``user``/``views``/``post``/``video_cdn`` espelham os nomes do golden
    ``campanha.yaml`` (``top_clips``). ``views`` sem totalViews no payload = 0
    (nunca chute); ``video_cdn`` pode ser ``None`` (payload null).
    """

    rank: int = 0
    platform: str = ""
    user: str = ""
    views: int = 0
    submission_id: str = ""
    post: str = ""
    video_cdn: str | None = None
    title: str = ""

    def __post_init__(self) -> None:
        self.rank = _integer_cents(self.rank) if not isinstance(self.rank, bool) else 0
        self.views = _integer_cents(self.views) if not isinstance(self.views, bool) else 0


@dataclass
class LeaderboardEntry(JsonModel):
    """Linha de ``topEarners``: ``earned_cents`` (ou ``total_views``) por usuário."""

    rank: int = 0
    user: str = ""
    earned_cents: int | None = None
    total_views: int | None = None

    def __post_init__(self) -> None:
        self.rank = _integer_cents(self.rank) if not isinstance(self.rank, bool) else 0
        if self.earned_cents is not None and not isinstance(self.earned_cents, bool):
            self.earned_cents = _integer_cents(self.earned_cents)
        if self.total_views is not None and not isinstance(self.total_views, bool):
            self.total_views = _integer_cents(self.total_views)


def _payout_country_from_dict(raw: Mapping[str, Any]) -> PayoutCountry:
    return PayoutCountry(
        tier=raw.get("tier", ""),
        countries=list(raw.get("countries", [])),
        cpm_cents=_get_cents(raw, "cpm_cents", "cpm_usd"),
    )


def _top_clip_from_dict(raw: Mapping[str, Any]) -> TopClip:
    """Lê ``top_clips`` canônico (e o alias cru ``topClips``) sem migration."""
    video = raw.get("video_cdn", raw.get("videoUrl"))
    return TopClip(
        rank=raw.get("rank", 0),
        platform=str(raw.get("platform", "") or ""),
        user=str(raw.get("user", raw.get("username", "")) or ""),
        views=raw.get("views", raw.get("totalViews", 0)),
        submission_id=str(raw.get("submission_id", raw.get("submissionId", "")) or ""),
        post=str(raw.get("post", raw.get("postUrl", "")) or ""),
        video_cdn=str(video) if isinstance(video, str) and video else None,
        title=str(raw.get("title", "") or ""),
    )


def _leaderboard_from_dict(raw: Mapping[str, Any]) -> LeaderboardEntry:
    """Lê ``leaderboard`` canônico (centavos) e ``earned_usd`` do golden antigo."""
    earned_cents: int | None = None
    if raw.get("earned_cents") is not None:
        earned_cents = _integer_cents(raw["earned_cents"])
    elif raw.get("earnedCents") is not None:
        earned_cents = _integer_cents(raw["earnedCents"])
    elif raw.get("earned_usd") is not None:
        earned_cents = _dollars_to_cents(raw["earned_usd"])
    total_views: int | None = None
    if raw.get("total_views") is not None:
        total_views = _integer_cents(raw["total_views"])
    elif raw.get("totalViews") is not None:
        total_views = _integer_cents(raw["totalViews"])
    return LeaderboardEntry(
        rank=raw.get("rank", 0),
        user=str(raw.get("user", raw.get("username", "")) or ""),
        earned_cents=earned_cents,
        total_views=total_views,
    )


def _payout_from_dict(raw: Mapping[str, Any]) -> Payout:
    # `cpm_usd_max` aparece no YAML normalizado; o contrato §7.3 usa `cpm_usd`.
    cpm_raw = dict(raw)
    if "cpm_cents" not in cpm_raw and "cpm_usd" not in cpm_raw and "cpm_usd_max" in cpm_raw:
        cpm_raw["cpm_usd"] = cpm_raw["cpm_usd_max"]
    return Payout(
        platform=raw.get("platform", ""),
        cpm_cents=_get_cents(cpm_raw, "cpm_cents", "cpm_usd"),
        cpm_mode=raw.get("cpm_mode", "ate"),
        min_clip_cents=_get_cents(raw, "min_clip_cents", "min_clip_usd"),
        max_clip_cents=_get_cents(raw, "max_clip_cents", "max_clip_usd"),
        by_country=[_payout_country_from_dict(x) for x in raw.get("by_country", [])],
    )


def _budget_from_dict(raw: Mapping[str, Any]) -> Budget:
    remaining: int | None = None
    if "remaining_cents" in raw or "remaining_usd" in raw:
        remaining = _get_cents(raw, "remaining_cents", "remaining_usd")
    return Budget(
        spent_cents=_get_cents(raw, "spent_cents", "spent_usd"),
        total_cents=_get_cents(raw, "total_cents", "total_usd"),
        remaining_cents=remaining,
    )


def _cpm_max_de_dict(value: Any) -> int | None:
    """CPM explícito do atual.json: inteiro exato ou None (JSON antigo/sem campo)."""
    if isinstance(value, bool) or value is None or isinstance(value, float):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return _integer_cents(value)
        except (TypeError, ValueError):
            return None
    return None


@dataclass
class Campaign(JsonModel):
    SCHEMA: ClassVar[str] = CAMPAIGN_SCHEMA

    source: str
    external_id: str
    url: str
    title: str
    captured_at: str
    agency: Agency = field(default_factory=Agency)
    status: str = ""
    category: str = ""
    participants: int = 0
    launched_text: str = ""
    payout: list[Payout] = field(default_factory=list)
    budget: Budget = field(default_factory=Budget)
    briefing: Briefing = field(default_factory=Briefing)
    materials: list[Material] = field(default_factory=list)
    cover: Cover = field(default_factory=Cover)
    episodes: list[Episode] = field(default_factory=list)
    channels: Channels = field(default_factory=Channels)
    locked: Locked = field(default_factory=Locked)
    warnings: list[str] = field(default_factory=list)
    raw_ref: str = ""
    locale: str = "pt-BR"
    parser_version: int = PARSER_VERSION
    # CPM máximo explícito do payload (ex.: cpmMaxRateCents do card/detalhe):
    # campo único e aditivo do atual.json — sem ele o índice relê só o payout
    # e perde o valor quando o payout vem vazio (fallback discover-card).
    # Ausente em JSON antigo = None (mesma derivação de antes, sem migration).
    cpm_max_rate_cents: int | None = None
    # Melhores clipes públicos + ranking de ganhos (Flight público
    # ``metrics.topClips``/``topEarners``; query campaigns/public-metrics).
    # Aditivo: ausente em JSON antigo = listas vazias, mesma projeção de antes.
    top_clips: list[TopClip] = field(default_factory=list)
    leaderboard: list[LeaderboardEntry] = field(default_factory=list)
    schema: str = field(default=CAMPAIGN_SCHEMA, init=False)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> Campaign:
        """Reconstrói o contrato; dinheiro entra/sai em centavos inteiros."""
        if raw.get("schema", CAMPAIGN_SCHEMA) != CAMPAIGN_SCHEMA:
            raise ValueError(f"schema inesperado: {raw.get('schema')!r}")

        channels_raw = dict(raw.get("channels", {}))
        channels_raw["suggested"] = [
            ChannelSuggestion(**dict(x)) for x in channels_raw.get("suggested", [])
        ]
        confirmed = channels_raw.get("confirmed")
        if confirmed is not None:
            channels_raw["confirmed"] = dict(confirmed)

        return cls(
            source=raw["source"],
            external_id=raw["external_id"],
            url=raw["url"],
            title=raw["title"],
            captured_at=raw["captured_at"],
            agency=Agency(**dict(raw.get("agency", {}))),
            status=raw.get("status", ""),
            category=raw.get("category", ""),
            participants=raw.get("participants", 0),
            launched_text=raw.get("launched_text", ""),
            payout=[_payout_from_dict(x) for x in raw.get("payout", [])],
            budget=_budget_from_dict(raw.get("budget", {})),
            briefing=Briefing(**dict(raw.get("briefing", {}))),
            materials=[Material(**dict(x)) for x in raw.get("materials", [])],
            cover=Cover(**dict(raw.get("cover", {}))),
            episodes=[Episode(**dict(x)) for x in raw.get("episodes", [])],
            channels=Channels(**channels_raw),
            locked=Locked(**dict(raw.get("locked", {}))),
            warnings=list(raw.get("warnings", [])),
            raw_ref=raw.get("raw_ref", ""),
            locale=raw.get("locale", "pt-BR"),
            parser_version=raw.get("parser_version", PARSER_VERSION),
            cpm_max_rate_cents=_cpm_max_de_dict(raw.get("cpm_max_rate_cents")),
            top_clips=[_top_clip_from_dict(x) for x in raw.get("top_clips", [])],
            leaderboard=[_leaderboard_from_dict(x) for x in raw.get("leaderboard", [])],
        )

    @classmethod
    def from_json(cls, text: str | bytes) -> Campaign:
        raw = loads_json(text)
        if not isinstance(raw, Mapping):
            raise ValueError("campaign/1 deve ser um objeto JSON")
        return cls.from_dict(raw)
