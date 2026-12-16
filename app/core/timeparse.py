"""Parsing/formatação de datas ISO e janelas de frescor (fonte única).

Semântica (fiel aos usos que consolida):
- ``parse_iso`` devolve ``datetime`` ciente ou ``None`` (vazio/inválido/não-texto).
  Entrada ciente PRESERVA o offset; a política ``naive`` só se aplica a naive:
  ``"utc"`` -> tz UTC, ``"local"`` -> ``astimezone()`` do processo (interpreta
  como hora local, como faziam ``scraper/tick._momento`` e ``writers/index._momento``),
  ``"reject"`` -> ``None``, ou um ``tzinfo`` -> ``replace(tzinfo=...)`` (só naive).
- ``fmt_z``: UTC com sufixo ``Z`` (naive tratado como UTC).
- ``is_stale``: espelho de ``writers/index.entrada_indice`` (None = stale;
  comparação estrita ``>``; ``now`` naive = hora local).
- ``lock_fresh``: espelho de ``scraper/tick.lock_fresco`` (janela simétrica;
  ``criado`` None/ilegível = fresco, conservador — quem chama decide a
  ausência do cadeado antes, como ``ler_lock``).
"""
from __future__ import annotations

from datetime import datetime, timezone, tzinfo
from typing import Any


def _aplicar_naive(d: datetime, naive: Any) -> datetime | None:
    if d.tzinfo is not None and d.utcoffset() is not None:
        return d
    if isinstance(naive, tzinfo):
        return d.replace(tzinfo=naive)
    if naive == "utc":
        return d.replace(tzinfo=timezone.utc)
    if naive == "local":
        return d.astimezone()
    if naive == "reject":
        return None
    raise ValueError(f"política naive inválida: {naive!r} (use 'utc', 'local', 'reject' ou um tzinfo)")


def parse_iso(raw: Any, naive: Any = "utc") -> datetime | None:
    """ISO -> datetime ciente (None se vazio/inválido). Ver docstring do módulo."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return _aplicar_naive(raw, naive)
    if not isinstance(raw, str):
        return None
    texto = raw.strip()
    if not texto:
        return None
    if texto.endswith("Z"):
        texto = texto[:-1] + "+00:00"
    try:
        d = datetime.fromisoformat(texto)
    except ValueError:
        return None
    return _aplicar_naive(d, naive)


def fmt_z(dt: datetime) -> str:
    """Datetime -> ``YYYY-MM-DDTHH:MM:SSZ`` em UTC (naive = UTC)."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _como_ciente_local(dt: datetime) -> datetime:
    return dt if (dt.tzinfo is not None and dt.utcoffset() is not None) else dt.astimezone()


def _coerce_momento(valor: Any) -> datetime | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor
    return parse_iso(valor, naive="local")


def is_stale(momento: Any, now: datetime | None = None, stale_after_hours: float = 3.0) -> bool:
    """True se ``momento`` é None/ilegível ou mais velho que ``stale_after_hours``."""
    ultimo = _coerce_momento(momento)
    if ultimo is None:
        return True
    referencia = _como_ciente_local(now) if now is not None else datetime.now().astimezone()
    return (_como_ciente_local(referencia) - _como_ciente_local(ultimo)).total_seconds() > float(stale_after_hours) * 3600


def lock_fresh(criado: Any, now: datetime | None = None, max_age_hours: float = 2.0) -> bool:
    """True = cadeado dentro da janela simétrica (ou ilegível: conservador)."""
    instante = _coerce_momento(criado)
    if instante is None:
        return True
    referencia = _como_ciente_local(now) if now is not None else datetime.now().astimezone()
    idade_h = (_como_ciente_local(referencia) - _como_ciente_local(instante)).total_seconds() / 3600
    return -float(max_age_hours) <= idade_h <= float(max_age_hours)
