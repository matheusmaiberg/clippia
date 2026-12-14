"""Parser puro de texto monetário pt-BR/en; devolve centavos inteiros.

Regras (determinísticas, sem float):
- ``$1,25`` e ``$1.25`` são US$ 1,25 (125 centavos): separador único com
  1–2 dígitos depois é decimal.
- Separador único com exatamente 3 dígitos depois é milhar: ponto em pt-BR
  (``$3.352`` → 335200) e vírgula em en (``$5,000`` → 500000). O parâmetro
  ``locale`` explícito inverte isso (``$1.250`` en = 125; ``$10,100`` pt-BR
  = 1010, decimal exato com zero à direita).
- Com os dois separadores, o último é o decimal e o outro é milhar.
- Sufixo ``K``/``M`` multiplica o valor em dólares (``$10,1K`` = US$ 10.100
  = 1010000 centavos — ver Ruling no relatório da F2).
- Fração que não fecha em centavo exato após o escalonamento é erro, nunca
  arredondamento silencioso.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_TOKEN_RE = re.compile(r"(?:US\$|R\$|\$)\s*\d[\d.,]*[KMkm]?")
_PREFIX_RE = re.compile(r"(?:US\$|R\$|\$)\s*")
_AT_PREFIXES = ("até", "ate", "up to", "≤", "<=")
_SUFFIX_MULT = {"k": 1_000, "m": 1_000_000}


class MoneyParseError(ValueError):
    """Erro nomeado do parser monetário; ``code`` é estável para testes/log."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class MoneyValue:
    cents: int
    raw: str
    locale: str | None
    mode: str = "exact"  # exact | ate


@dataclass(frozen=True)
class MoneyRange:
    min_cents: int | None
    max_cents: int
    mode: str  # exact | ate | range
    raw: str


def _fail(code: str, message: str) -> MoneyParseError:
    return MoneyParseError(code, message)


def _split_core(core: str, locale: str | None) -> tuple[str, str, str | None]:
    """Devolve (parte inteira sem milhar, fração, locale inferido)."""
    if not re.fullmatch(r"\d[\d.,]*\d|\d", core):
        raise _fail("money_invalid", f"valor monetário inválido: {core!r}")
    has_dot = "." in core
    has_comma = "," in core
    if has_dot and has_comma:
        decimal = "." if core.rfind(".") > core.rfind(",") else ","
        thousands = "," if decimal == "." else "."
        whole, _, fraction = core.rpartition(decimal)
        parts = whole.split(thousands)
        if not parts[0].isdigit() or not (1 <= len(parts[0]) <= 3) or any(
            len(p) != 3 or not p.isdigit() for p in parts[1:]
        ):
            raise _fail("money_invalid", f"milhar inválido: {core!r}")
        return "".join(parts), fraction, "en" if decimal == "." else "pt-BR"
    if not has_dot and not has_comma:
        return core, "", None
    sep = "." if has_dot else ","
    if core.count(sep) > 1:
        parts = core.split(sep)
        if not parts[0].isdigit() or not (1 <= len(parts[0]) <= 3) or any(
            len(p) != 3 or not p.isdigit() for p in parts[1:]
        ):
            raise _fail("money_invalid", f"milhar inválido: {core!r}")
        inferred = "pt-BR" if sep == "." else "en"
        return "".join(parts), "", inferred
    whole, _, fraction = core.partition(sep)
    if not whole.isdigit():
        raise _fail("money_invalid", f"valor monetário inválido: {core!r}")
    if len(fraction) == 3:
        # Ambíguo: milhar (pt-BR ponto / en vírgula) ou decimal com zero final.
        if sep == "." and locale == "en":
            return whole, fraction, "en"
        if sep == "," and locale == "pt-BR":
            return whole, fraction, "pt-BR"
        if sep == ".":
            return whole + fraction, "", "pt-BR"
        return whole + fraction, "", "en"
    inferred = "pt-BR" if sep == "," else "en"
    return whole, fraction, inferred


def _parse_core_cents(core: str, locale: str | None) -> tuple[int, str | None]:
    multiplier = 1
    if core and core[-1].lower() in _SUFFIX_MULT and core[-1].lower() != core[-1].isdigit():
        multiplier = _SUFFIX_MULT[core[-1].lower()]
        core = core[:-1]
    whole, fraction, inferred = _split_core(core, locale)
    numerator = int(whole) * (10 ** len(fraction)) + (int(fraction) if fraction else 0)
    scaled = numerator * multiplier * 100
    divisor = 10 ** len(fraction)
    if scaled % divisor:
        raise _fail(
            "money_cent_exato",
            f"valor não é centavo exato: {core!r}",
        )
    return scaled // divisor, inferred


def _strip_prefix(text: str) -> tuple[str, str]:
    """Remove marcador 'até/up to' e prefixo da moeda; devolve (resto, modo)."""
    stripped = text.strip()
    mode = "exact"
    lowered = stripped.lower()
    for prefix in _AT_PREFIXES:
        if lowered.startswith(prefix):
            mode = "ate"
            stripped = stripped[len(prefix):].strip()
            break
    match = _PREFIX_RE.match(stripped)
    if not match:
        raise _fail("money_invalid", f"prefixo monetário ausente: {text!r}")
    return stripped[match.end():], mode


def parse_money_detailed(text: str, *, locale: str | None = None) -> MoneyValue:
    """Parseia um valor (aceita marcador 'Até'); inválido levanta MoneyParseError."""
    if not isinstance(text, str) or not text.strip():
        raise _fail("money_invalid", f"valor monetário inválido: {text!r}")
    core, mode = _strip_prefix(text)
    if not re.fullmatch(r"\d[\d.,]*[KMkm]?", core):
        raise _fail("money_invalid", f"valor monetário inválido: {text!r}")
    cents, inferred = _parse_core_cents(core, locale)
    return MoneyValue(cents=cents, raw=text.strip(), locale=locale or inferred, mode=mode)


def parse_money(text: str, *, locale: str | None = None) -> int:
    """Centavos inteiros de ``text``; marcador 'Até' é ignorado (use detailed p/ o modo)."""
    return parse_money_detailed(text, locale=locale).cents


def parse_money_range(text: str, *, locale: str | None = None) -> MoneyRange:
    """Faixa (``$0,75–$2``), teto (``Até $1,25``) ou valor exato, com modo nomeado."""
    if not isinstance(text, str) or not text.strip():
        raise _fail("money_invalid", f"faixa monetária inválida: {text!r}")
    stripped = text.strip()
    lowered = stripped.lower()
    if any(lowered.startswith(p) for p in _AT_PREFIXES):
        value = parse_money_detailed(stripped, locale=locale)
        return MoneyRange(min_cents=None, max_cents=value.cents, mode="ate", raw=stripped)
    parts = re.split(
        r"(?<=\d)\s*-\s*(?=(?:US\$|R\$|\$))|\s*[–—]\s*|\s+-\s+|\s+a\s+|\s+to\s+",
        stripped,
        maxsplit=1,
    )
    if len(parts) == 2 and all(p.strip() for p in parts):
        low = parse_money_detailed(parts[0].strip(), locale=locale)
        high = parse_money_detailed(parts[1].strip(), locale=locale)
        if low.cents > high.cents:
            raise _fail("money_range_invertido", f"faixa invertida: {text!r}")
        return MoneyRange(min_cents=low.cents, max_cents=high.cents, mode="range", raw=stripped)
    value = parse_money_detailed(stripped, locale=locale)
    return MoneyRange(min_cents=value.cents, max_cents=value.cents, mode="exact", raw=stripped)


def find_money_values(text: str, *, locale: str | None = None) -> list[MoneyValue]:
    """Todos os valores monetários do texto, em ordem; token inválido é ignorado aqui.

    O chamador decide o que fazer com ausências; texto sem valor devolve ``[]``.
    """
    if not isinstance(text, str):
        raise TypeError("texto deve ser str")
    out: list[MoneyValue] = []
    for match in _TOKEN_RE.finditer(text):
        token = match.group(0).strip()
        window = text[max(0, match.start() - 12):match.start()]
        has_ate = re.search(r"(?<![A-Za-zÀ-ÿ])(?:até|ate|up to)\s*$", window, re.IGNORECASE)
        candidate = f"Até {token}" if has_ate else token
        try:
            out.append(parse_money_detailed(candidate, locale=locale))
        except MoneyParseError:
            continue
    return out
