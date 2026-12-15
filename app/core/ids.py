"""Identificadores mecânicos: UUID de campanha e run_id do scraper (fonte única)."""
from __future__ import annotations

import re
import uuid
from datetime import datetime
from urllib.parse import urlparse

UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def extract_uuid(text, *, full: bool = False) -> str | None:
    """UUID dentro de ``text`` (``full=True``: o texto inteiro é o UUID)."""
    if not isinstance(text, str) or not text:
        return None
    match = UUID_RE.fullmatch(text) if full else UUID_RE.search(text)
    return match.group(0) if match else None


def external_id_from_url(url: str) -> str | None:
    """UUID do caminho da URL (identidade de campanha no Content Rewards)."""
    if not isinstance(url, str):
        return None
    match = UUID_RE.search(urlparse(url).path)
    return match.group(0) if match else None


def new_run_id(now: datetime | None = None) -> str:
    """Run id do scraper: ``YYYYMMDDTHHMMSS-<uuid8>`` (formato histórico dos 5 pontos)."""
    momento = now if now is not None else datetime.now().astimezone()
    return f"{momento:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
