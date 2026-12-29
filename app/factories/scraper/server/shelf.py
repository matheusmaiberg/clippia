"""Leitor read-only da prateleira para o bot Discord (PRD bot-discord, RF9).

Aceita os dois layouts sem escrever nada:
- local (dev): ``<root>/<slug>/.clippia/scraper/atual.json``
- publicado (servidor): ``<root>/<slug>/atual.json`` (copia do sync.py)

Leitura tolerante de proposito: o payload do CR e imperfeito e pode mudar;
JSON invalido ou campo ausente vira erro nomeado em ``ShelfIndex.errors`` e a
campanha fica fora do indice (o bot nunca derruba por um snapshot ruim).
Nao confundir com ``app/scraper/shelf.py`` (dono da escrita/layout local).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_ID_SEGURO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")


def _str(valor: Any) -> str:
    return valor.strip() if isinstance(valor, str) else ""


@dataclass(frozen=True)
class Clip:
    rank: str
    platform: str
    post: str
    user: str
    title: str
    views: str

    @classmethod
    def from_dict(cls, data: Any) -> "Clip":
        d = data if isinstance(data, dict) else {}
        return cls(
            rank=_str(d.get("rank")),
            platform=_str(d.get("platform")).lower(),
            post=_str(d.get("post")),
            user=_str(d.get("user")),
            title=_str(d.get("title")),
            views=_str(d.get("views")),
        )


@dataclass(frozen=True)
class CampaignEntry:
    slug: str
    title: str
    url: str
    captured_at: str
    warnings: tuple[str, ...]
    clips: tuple[Clip, ...]

    @property
    def clips_count(self) -> int:
        return len(self.clips)

    def clips_by_platform(self, platform: str) -> tuple[Clip, ...]:
        alvo = (platform or "all").strip().lower()
        if alvo in ("", "all"):
            return self.clips
        return tuple(c for c in self.clips if c.platform == alvo)


@dataclass(frozen=True)
class ShelfIndex:
    entries: dict[str, CampaignEntry]
    errors: tuple[str, ...] = ()

    def __len__(self) -> int:
        return len(self.entries)

    def get(self, slug: str) -> CampaignEntry | None:
        return self.entries.get(slug)

    def available(self) -> list[CampaignEntry]:
        """Campanhas serviveis hoje: clips >= 1, ordem estavel por titulo/slug."""
        return sorted(
            (e for e in self.entries.values() if e.clips_count >= 1),
            key=lambda e: (e.title.lower(), e.slug),
        )


def _slug_de(data: dict[str, Any], path: Path) -> str:
    externo = _str(data.get("external_id"))
    if externo and _ID_SEGURO.fullmatch(externo):
        return externo
    if path.parent.name == "scraper":  # <slug>/.clippia/scraper/atual.json
        return path.parent.parent.parent.name
    return path.parent.name  # publicado: <slug>/atual.json


def _parse_entry(path: Path, data: Any) -> CampaignEntry:
    d = data if isinstance(data, dict) else {}
    raw_clips = d.get("top_clips")
    clips = tuple(Clip.from_dict(c) for c in raw_clips) if isinstance(raw_clips, list) else ()
    raw_warnings = d.get("warnings")
    warnings = tuple(_str(w) for w in raw_warnings if _str(w)) if isinstance(raw_warnings, list) else ()
    return CampaignEntry(
        slug=_slug_de(d, path),
        title=_str(d.get("title")),
        url=_str(d.get("url")),
        captured_at=_str(d.get("captured_at")),
        warnings=warnings,
        clips=clips,
    )


def load_shelf(root: Path | str) -> ShelfIndex:
    """Carrega todos os ``atual.json`` sob ``root``; nunca levanta por snapshot ruim."""
    base = Path(root)
    entries: dict[str, CampaignEntry] = {}
    errors: list[str] = []
    if not base.is_dir():
        return ShelfIndex(entries={}, errors=(f"prateleira_ausente:{base}",))
    for path in sorted(base.rglob("atual.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # JSON invalido/ilegivel: fora do indice
            errors.append(f"atual_invalido:{path.name}:{exc.__class__.__name__}")
            continue
        entry = _parse_entry(path, data)
        if _ID_SEGURO.fullmatch(entry.slug):
            entries[entry.slug] = entry
        else:
            errors.append(f"slug_invalido:{path}")
    return ShelfIndex(entries=entries, errors=tuple(errors))
