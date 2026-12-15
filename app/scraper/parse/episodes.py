"""Extração pura de referências de episódio de textos de brief (RF5, F4).

Só URLs explícitas no texto viram episódio — nenhum id solto, nenhum
metadado externo: YouTube (``watch?v=``, ``youtu.be/``, ``shorts/``; id de
exatamente 11 caracteres, sem truncar segmento maior), arquivo Drive
(``/file/d/<id>/``; pasta ``/drive/folders/`` nunca é episódio) e Dropbox
``/scl/fi/<id>/<arquivo>`` (``kind="dropbox"``, título limpo do nome do
arquivo quando óbvio). Dedupe por ``(kind, video_id)`` na ordem do texto;
``file`` planejado globalmente: primeiro ``raw.mp4``, demais
``<video_id>.mp4`` (consistente com ``writers/fontes`` da F3).

Sanitização (regra registrada, fix round 1/I2): além da lista fechada
(``rlkey``, ``st``, ``si``, ``ouid``), qualquer parâmetro cujo nome casa
``token|auth|sig|key|secret|session|credential`` (case-insensitive) é
removido; fragmento e userinfo são descartados na reconstrução da URL.
O restante da query é preservado byte a byte. ``Episode.url`` (F5) guarda a
URL SANITIZADA de origem — nunca token: o download precisa do path completo
no Dropbox (YouTube/Drive reconstruiriam do id, Dropbox não). O texto de
brief gravado no snapshot passa por ``sanitize_urls_in_text`` pelo mesmo
motivo.
"""
from __future__ import annotations

import re
from typing import Iterable, Sequence
from urllib.parse import unquote, unquote_plus, urlparse, urlunparse

from ..models import Episode

TOKEN_PARAMS = {"rlkey", "st", "si", "ouid"}
_TOKENISH_RE = re.compile(r"token|auth|sig|key|secret|session|credential")

_URL_RE = re.compile(r"https?://[^\s<>\"']+")
_YOUTUBE_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")
_DRIVE_FILE_RE = re.compile(r"/file/d/([A-Za-z0-9_-]{8,})(?:/|$)")
_DROPBOX_RE = re.compile(r"^/scl/fi/([A-Za-z0-9_-]+)(?:/(.*))?$")
_MEDIA_EXT_RE = re.compile(
    r"\.(mp4|mov|mkv|webm|m4v|avi|wmv|mp3|m4a|wav|ogg)$", re.IGNORECASE
)
_TRAILING_PUNCT = ".,;:!?"


def sanitize_url(url: str) -> str:
    """Remove parâmetros token-like, fragmento e userinfo, preservando o resto.

    Reconstrói a URL só com scheme/host/porta/path/query filtrada: userinfo
    (``user:pass@``) e fragmento (``#access_token=…``) nunca sobrevivem,
    mesmo sem query. Parâmetro sai se o nome (minúsculo) está na lista
    fechada ou casa ``token|auth|sig|key|secret|session|credential``.
    """
    parsed = urlparse(url)
    kept: list[str] = []
    for pair in parsed.query.split("&"):
        if not pair:
            continue
        key = unquote_plus(pair.split("=", 1)[0]).lower()
        if key in TOKEN_PARAMS or _TOKENISH_RE.search(key):
            continue
        kept.append(pair)
    if not parsed.netloc:
        netloc = ""
    else:
        host = parsed.hostname or ""
        netloc = f"[{host}]" if ":" in host and not host.startswith("[") else host
        try:
            port = parsed.port
        except ValueError:
            port = None
        if port:
            netloc = f"{netloc}:{port}"
    return urlunparse(parsed._replace(netloc=netloc, query="&".join(kept), fragment=""))


def _split_trailing(token: str) -> tuple[str, str]:
    """Separa pontuação de fim de frase e fechamentos desbalanceados da URL."""
    suffix = ""
    changed = True
    while changed and token:
        changed = False
        while token and token[-1] in _TRAILING_PUNCT:
            suffix = token[-1] + suffix
            token = token[:-1]
            changed = True
        for close, open_ in ((")", "("), ("]", "["), ("}", "{")):
            while token.endswith(close) and token.count(close) > token.count(open_):
                suffix = close + suffix
                token = token[:-1]
                changed = True
    return token, suffix


def sanitize_urls_in_text(text: str) -> str:
    """Aplica ``sanitize_url`` a cada URL do texto, preservando a pontuação."""
    if not text:
        return text or ""

    def _repl(match: re.Match[str]) -> str:
        core, suffix = _split_trailing(match.group(0))
        return sanitize_url(core) + suffix

    return _URL_RE.sub(_repl, text)


def _clean_title(filename: str) -> str:
    """Nome de arquivo óbvio vira título: sem extensão, ``-``/``_`` viram espaço."""
    name = _MEDIA_EXT_RE.sub("", unquote(filename)).strip()
    name = re.sub(r"[-_]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name if any(ch.isalpha() for ch in name) else ""


def _classify(url: str) -> tuple[str, str, str, str] | None:
    """(kind, video_id, title, url) de uma URL sanitizada, ou None se não é episódio.

    ``url`` é a própria URL sanitizada que entrou — o F5 a grava em
    ``Episode.url`` para o download (Dropbox exige o path completo).
    """
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path

    if host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com"):
        if host == "youtu.be":
            segment = path.strip("/").split("/", 1)[0] if path.strip("/") else ""
            if _YOUTUBE_ID_RE.fullmatch(segment):
                return "youtube", segment, "", url
            return None
        if path == "/watch":
            for pair in parsed.query.split("&"):
                key, _, value = pair.partition("=")
                if unquote_plus(key) == "v" and _YOUTUBE_ID_RE.fullmatch(unquote_plus(value)):
                    return "youtube", unquote_plus(value), "", url
            return None
        if path.startswith("/shorts/"):
            segment = path.split("/", 2)[2].split("/", 1)[0]
            if _YOUTUBE_ID_RE.fullmatch(segment):
                return "youtube", segment, "", url
        return None

    if host == "drive.google.com" or host.endswith(".drive.google.com"):
        # Pasta (/drive/folders/<id>) não casa /file/d/ e fica fora por desenho.
        match = _DRIVE_FILE_RE.search(path)
        if match:
            return "drive", match.group(1), "", url
        return None

    if host == "dropbox.com" or host.endswith(".dropbox.com"):
        match = _DROPBOX_RE.match(path)
        if match:
            filename = (match.group(2) or "").split("/", 1)[0]
            return "dropbox", match.group(1), _clean_title(filename), url
        return None

    return None


def _plan_files(refs: list[tuple[str, str, str, str, str]]) -> list[Episode]:
    """refs = (kind, video_id, title, origin, url) já deduplicados, na ordem.

    ``url`` já chega sanitizada (``extract_episode_refs``) ou vem de um
    ``Episode`` recebido (``merge_episode_refs``); aqui ela é preservada
    como veio — quem monta Episode à mão decide a URL que declara.
    """
    return [
        Episode(
            kind=kind,
            video_id=video_id,
            title=title,
            duration_text="",
            file="raw.mp4" if index == 0 else f"{video_id}.mp4",
            origin=origin,
            url=url,
        )
        for index, (kind, video_id, title, origin, url) in enumerate(refs)
    ]


def extract_episode_refs(text: str, *, origin: str) -> list[Episode]:
    """Refs de episódio das URLs do texto; sem URL válida, lista vazia."""
    if not text:
        return []
    refs: list[tuple[str, str, str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for match in _URL_RE.finditer(text):
        core, _suffix = _split_trailing(match.group(0))
        classified = _classify(sanitize_url(core))
        if classified is None:
            continue
        kind, video_id, title, url = classified
        if (kind, video_id) in seen:
            continue
        seen.add((kind, video_id))
        refs.append((kind, video_id, title, origin, url))
    return _plan_files(refs)


def merge_episode_refs(groups: Iterable[Sequence[Episode]]) -> list[Episode]:
    """Mescla grupos (um por brief): dedupe global e ``file`` replanejado."""
    refs: list[tuple[str, str, str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for group in groups:
        for episode in group:
            if not episode.kind or not episode.video_id:
                continue
            if (episode.kind, episode.video_id) in seen:
                continue
            seen.add((episode.kind, episode.video_id))
            refs.append((episode.kind, episode.video_id, episode.title,
                         episode.origin, episode.url))
    return _plan_files(refs)
