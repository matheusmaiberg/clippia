"""Schema comum de candidato externo (todos os provedores).

Campo sem equivalente no provedor vem `None`/vazio — nunca inventado.
Serializa direto no JSON do comando (`asset search`) e é o que preview e
download consomem.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Candidate:
    provider: str = ""
    id: str = ""
    slug: str = ""
    title: str = ""
    line_text: str = ""
    page_url: str = ""
    media_url: str = ""          # mp4 direto (quando o provedor expõe)
    hls_url: str = ""
    poster_url: str = ""
    duration_s: float | None = None
    resolution: str = ""
    quality: str = ""
    source_title: str = ""       # filme/série do clipe
    source_year: int | None = None
    source_slug: str = ""
    imdb: str = ""
    season: int | None = None
    episode: int | None = None
    scene: dict = field(default_factory=dict)   # facetas {chave: valor} do AI scene tagger
    score: float | None = None   # relevância do provedor (ex.: `sim` visual do clip.cafe)
    match_in: str = ""
    audio_langs: list = field(default_factory=list)
    sub_langs: list = field(default_factory=list)
    # proveniência da busca
    query: str = ""
    scope: str = ""

    @property
    def ref(self) -> str:
        """Referência estavel p/ --from / denylist: `<provider>:<id>`."""
        return f"{self.provider}:{self.id}"

    def to_dict(self) -> dict:
        return {
            "provider": self.provider, "id": self.id, "ref": self.ref, "slug": self.slug,
            "title": self.title, "line_text": self.line_text, "page_url": self.page_url,
            "media_url": self.media_url, "hls_url": self.hls_url, "poster_url": self.poster_url,
            "duration_s": self.duration_s, "resolution": self.resolution, "quality": self.quality,
            "source_title": self.source_title, "source_year": self.source_year,
            "source_slug": self.source_slug, "imdb": self.imdb,
            "season": self.season, "episode": self.episode, "scene": self.scene,
            "score": self.score, "match_in": self.match_in,
            "audio_langs": list(self.audio_langs), "sub_langs": list(self.sub_langs),
            "query": self.query, "scope": self.scope,
        }
