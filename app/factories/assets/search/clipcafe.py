"""Adaptador clip.cafe: busca via requisição JSON (`/?phrasefind=...`), sem DOM.

Mesmos endpoints que o frontend do site usa (`js/find.js`): `phrasefind` devolve
hits com `sim` visual, facetas de cena e URLs diretas de mídia; `phraseanchor`
resolve onde uma fala é dita (hit visual/vetor toca do 0:00). 429 com
`{rateLimited, retry_after}` é resposta válida do rate limiter, não erro de rede.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .candidates import Candidate

BASE = "https://clip.cafe"
PAGE_SIZE = 90

SCOPES = {"visual": "onlyCaption=on", "dialog": "onlyTranscript=on", "both": ""}

# filtros do form lateral do site -> nome do param no endpoint (find.js FILTER_NAMES)
FILTER_PARAMS = {
    "title": "title", "actor": "actor", "character": "character", "director": "director",
    "writer": "writer", "genre": "genre", "rated": "rated", "type": "type",
    "audio": "audio", "subs": "subs", "sl": "sl",
    "year_start": "yearStart", "year_end": "yearEnd",
    "duration_start": "durationStart", "duration_end": "durationEnd",
    "emotion": "emotion", "situation": "situation", "shot": "shot",
    "motion": "motion", "light": "light", "theme": "theme", "setting": "setting",
    "sort": "sort",
}


@dataclass
class ClipCafeError:
    code: str                    # rate_limited | non_json | http | network
    message: str
    retry_after: int | None = None

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "retry_after": self.retry_after}


@dataclass
class SearchResult:
    total: int = 0
    candidates: list = field(default_factory=list)
    error: ClipCafeError | None = None
    related: list = field(default_factory=list)
    did_you_mean: list = field(default_factory=list)
    drop_term: dict | None = None


def _default_transport(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {})
    return urllib.request.urlopen(req, timeout=timeout)


def _scene_dict(raw) -> dict:
    out = {}
    for item in raw or []:
        if isinstance(item, dict) and item.get("k"):
            out[str(item["k"])] = str(item.get("v") or "")
    return out


def _to_candidate(hit: dict, query: str, scope: str) -> Candidate:
    slug = str(hit.get("slug") or "")
    movie_slug = str(hit.get("movie_slug") or "")
    page = f"{BASE}/{movie_slug}/{slug}" if movie_slug else f"{BASE}/{slug}"
    def _num(v):
        try:
            return float(v) if v is not None else None
        except Exception:
            return None

    return Candidate(
        provider="clipcafe",
        id=str(hit.get("clipID") or ""),
        slug=slug,
        title=str(hit.get("title") or ""),
        line_text=str(hit.get("lineText") or ""),
        page_url=page,
        media_url=str(hit.get("mp4Url") or ""),
        hls_url=str(hit.get("hlsUrl") or ""),
        poster_url=f"{BASE}/img800/{slug}.jpg" if slug else "",
        duration_s=_num(hit.get("duration")),
        resolution=str(hit.get("resolution") or ""),
        quality=str(hit.get("quality") or ""),
        source_title=str(hit.get("movie_title") or ""),
        source_year=hit.get("movie_year"),
        source_slug=movie_slug,
        imdb=str(hit.get("imdb") or ""),
        season=hit.get("season"),
        episode=hit.get("episode"),
        scene=_scene_dict(hit.get("scene")),
        score=_num(hit.get("sim")),
        match_in=str(hit.get("matchIn") or ""),
        audio_langs=list(hit.get("audioLangs") or []),
        sub_langs=list(hit.get("subLangs") or []),
        query=query,
        scope=scope,
    )


class ClipCafeClient:
    def __init__(self, transport=None):
        # transport(url, headers=None, timeout=30) -> resposta com .read()/.status (testavel)
        self._transport = transport or _default_transport

    def _get_json(self, url: str):
        try:
            with self._transport(url, headers={"X-Requested-With": "XMLHttpRequest",
                                                "User-Agent": "Mozilla/5.0 (Clippia asset search)"},
                                  timeout=30) as r:
                body = r.read()
                status = getattr(r, "status", 200)
                ctype = getattr(r, "headers", {}).get("content-type", "") if hasattr(r, "headers") else ""
        except Exception as e:                     # HTTPError carrega o corpo do 429
            body = e.read() if hasattr(e, "read") else b""
            status = getattr(e, "code", 0)
            ctype = ""
            if not body:
                return None, ClipCafeError("network", f"clip.cafe inacessivel: {e}")
        try:
            data = json.loads(body.decode("utf-8"))
        except Exception:
            return None, ClipCafeError("non_json",
                                         f"clip.cafe devolveu nao-JSON (status {status}, content-type {ctype or '?'})")
        if isinstance(data, dict) and data.get("rateLimited"):
            return None, ClipCafeError("rate_limited",
                                        f"clip.cafe em rate limit; tente de novo em {data.get('retry_after')}s",
                                        retry_after=data.get("retry_after"))
        if status and status >= 400:
            return None, ClipCafeError("http", f"clip.cafe respondeu HTTP {status}")
        return data, None

    def search(self, query: str, scope: str = "visual", filtros: dict | None = None,
               limit: int = PAGE_SIZE) -> SearchResult:
        """Pagina 0 do `phrasefind`. scope: visual|dialog|both. Erros voltam em `error`, nao levantam."""
        if scope not in SCOPES:
            raise ValueError(f"scope invalido: {scope!r} (use visual|dialog|both)")
        params = {"phrasefind": query, "sublang": "en", "from": 0, "size": PAGE_SIZE}
        if SCOPES[scope]:
            k, v = SCOPES[scope].split("=")
            params[k] = v
        for key, val in (filtros or {}).items():
            param = FILTER_PARAMS.get(key, key)
            if val not in (None, ""):
                params[param] = val
        url = f"{BASE}/?" + urllib.parse.urlencode(params)
        data, err = self._get_json(url)
        if err:
            return SearchResult(error=err)
        if not isinstance(data, dict):
            return SearchResult(error=ClipCafeError("non_json", "clip.cafe devolveu JSON nao-objeto"))
        cands = []
        for h in (data.get("results") or []):
            if not isinstance(h, dict) or not str(h.get("clipID") or "").strip():
                continue   # hit sem id nao tem ref estavel: fora (nunca candidato `clipcafe:`)
            cands.append(_to_candidate(h, query, scope))
        return SearchResult(
            total=int(data.get("total") or 0), candidates=cands,
            related=list(data.get("related") or []), did_you_mean=list(data.get("didYouMean") or []),
            drop_term=data.get("dropTerm") if isinstance(data.get("dropTerm"), dict) else None,
        )

    def anchor(self, clip_id: str, query: str, sublang: str = "en") -> dict | None:
        """`phraseanchor`: onde a fala e dita -> {startSec, endSec, exact, lang} ou None.

        Nao exige campo `ok` (a resposta do site nao o traz de forma confiavel):
        valido pelo par startSec/endSec numerico. None p/ hit visual (site toca do 0:00)."""
        params = {"phraseanchor": str(clip_id), "q": query, "sublang": sublang}
        data, err = self._get_json(f"{BASE}/?" + urllib.parse.urlencode(params))
        if err or not isinstance(data, dict):
            return None
        try:
            s = float(data["startSec"]); e = float(data["endSec"])
        except Exception:
            return None
        if e <= s:
            return None
        return {"startSec": s, "endSec": e, "exact": bool(data.get("exact")), "lang": str(data.get("lang") or "")}
