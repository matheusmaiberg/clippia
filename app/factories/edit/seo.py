"""Pacote SEO determinístico por clipe (R12): título, descrição, tags, miniatura e comentário fixado.

Lê o `clip.json` (trechos) + a transcrição e escreve `cortes/C##/seo.md`. Nada de modelo, rede ou
fato inventado: título/descrição/tags saem da fala do próprio trecho (mais `title`/`hook` do spec).
Limites validados: título <= 100, 5–8 tags, marcas bloqueadas fora, sem IA e sem japonês.
"""
from __future__ import annotations

import re
from collections import Counter

from . import compliance

_AI = re.compile(r"\b(?:AI|A\.I\.|IA|generated|artificial|chatgpt|claude|gpt)\b", re.I)
_JP = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")
_TOKEN = re.compile(r"[A-Za-z][A-Za-z'’-]{2,}")
_STOP = frozenset("""
the and you that this with have your from what just like were they will when them then than there here about
into over out some very more most much really gonna wanna know mean think look going gets got can could would
should was wasn't isn't don't doesn't didn't i'm you're it's that's for are but not all one two has had
does did doing been being am is isn't aren't weren't won't wouldn't couldn't shouldn't can't cannot may might
must shall also anyway any every each other another such only own same so too very
""".split())
_TAGS_PAD = ("shorts", "clips", "highlights", "podcast", "interview")     # neutras: nada de gaming/stream em clipe de boxe


def source_text(spec: dict, words: list[dict]) -> str:
    segs = spec.get("segments") or []
    ws = [w for w in words if any(a - 0.05 <= w["s"] and w["e"] <= b + 0.2 for a, b in segs)]
    return " ".join(w["w"].strip() for w in ws).strip()


def _sentences(text: str) -> list[str]:
    return [" ".join(s.split()) for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _clean(txt: str, brands: list[str]) -> str:
    txt = re.sub(r"\s+", " ", txt or "").strip()
    for b in brands:
        txt = re.sub(r"\b" + re.escape(b) + r"\b", "", txt, flags=re.I)
    txt = _AI.sub("", txt)
    txt = _JP.sub("", txt)
    return " ".join(txt.split())


def _keywords(text: str, limit: int = 8) -> list[str]:
    counts = Counter(t.lower() for t in _TOKEN.findall(text) if t.lower() not in _STOP)
    keep = [w for w, _ in counts.most_common(limit)]
    return keep


def _title(spec: dict, sent: list[str], brands: list[str]) -> str:
    cand = _clean(spec.get("title") or "", brands)
    if not cand and spec.get("hook"):
        cand = _clean(" ".join(spec["hook"]), brands)
    if not cand and sent:
        cand = _clean(sent[0], brands)
    cand = cand.strip(" -–—:;,")
    if not cand:
        cand = f"{spec.get('id', 'clip')} highlight"
    if len(cand) > 100:
        cand = cand[:99].rsplit(" ", 1)[0]
    return cand[:1].upper() + cand[1:] if cand else cand


def _desc(spec: dict, sent: list[str], question: str, brands: list[str], title: str = "") -> str:
    vistas = {title.lower().strip(" .!?")}
    uteis = []
    for x in sent:                                    # sem frase repetida e sem repetir o título na descrição
        k = x.lower().strip(" .!?")
        if k and k not in vistas:
            vistas.add(k)
            uteis.append(x)
    body = " ".join(uteis[:3])
    body = _clean(body, brands)
    if len(body) > 420:
        body = body[:417].rsplit(" ", 1)[0] + "..."
    return f"{body}\n\n{question}" if body else question


def _tags(spec: dict, text: str, policy, brands: list[str]) -> list[str]:
    base = list(getattr(policy, "hashtags_base", ()) or []) + [t for t in (spec.get("tags") or []) if t]      # campanha primeiro, depois o assunto do clipe
    out: list[str] = []
    for t in base:
        t = _clean(str(t).lstrip("#"), brands).replace(" ", "")
        if t and t.lower() not in {x.lower() for x in out}:
            out.append(t)
    for t in _keywords(text, 10) + list(_TAGS_PAD):
        if len(out) >= 5:
            break
        t = t.replace(" ", "")
        if t and t.lower() not in {x.lower() for x in out} and not any(b.lower() == t.lower() for b in brands):
            out.append(t)
    return out[:8]


def _question(spec: dict, text: str) -> str:
    q = _clean(spec.get("cta_question") or "", [])
    if q.endswith("?") and len(q) <= 90 and not compliance.cta_errors(q):
        return q
    opts = ["Would you do this?", "Is this worth it?", "Would you try this?", "Did you see that coming?"]
    return opts[sum(map(ord, spec.get("id", ""))) % len(opts)]


def _thumb(spec: dict, text: str, brands: list[str]) -> str:
    kw = [w for w in _keywords(text, 4) if w]
    what = " + ".join(kw[:2]) if kw else "the moment"
    return _clean(f"Close-up of the speaker reacting to {what}", brands)


def compose(spec: dict, words: list[dict], *, policy=None, brands: list[str] | None = None) -> dict:
    """Devolve {title, description, tags, hashtags, thumbnail, pinned_comment, findings}."""
    brands = compliance.load_brands() if brands is None else brands
    text = source_text(spec, words)
    sent = _sentences(text)
    question = _question(spec, text)
    title = _title(spec, sent, brands)
    desc = _desc(spec, sent, question, brands, title)
    tags = _tags(spec, text, policy, brands)
    hashtags = [t.lstrip("#") for t in (list(getattr(policy, "hashtags_base", ()) or []) or tags)][:8]
    thumb = _thumb(spec, text, brands)
    fields = {"titulo": title, "descricao": desc, "miniatura": thumb, "comentario": question}
    findings = compliance.text_findings(fields, {"titulo", "miniatura"}, brands)
    findings += [{"nivel": "ERRO", "codigo": "cta", "t": 0.0, "msg": e} for e in compliance.cta_errors(question)]
    if len(title) > 100:
        findings.append({"nivel": "ERRO", "codigo": "titulo_longo", "t": 0.0, "msg": f"título com {len(title)} > 100"})
    if not (5 <= len(tags) <= 8):
        findings.append({"nivel": "ERRO", "codigo": "tags", "t": 0.0, "msg": f"{len(tags)} tags (esperado 5–8)"})
    return {"title": title, "description": desc, "tags": tags, "hashtags": hashtags,
            "thumbnail": thumb, "pinned_comment": question, "findings": findings, "source_text": text}


def render_md(spec: dict, seo: dict) -> str:
    tags = ", ".join(seo["tags"])
    hashtags = " ".join("#" + t for t in seo["hashtags"])
    return (
        f"# {spec.get('id', '')} – SEO YouTube\n\n"
        f"## Título\n```\n{seo['title']}\n```\n\n"
        f"## Descrição\n```\n{seo['description']}\n```\n\n"
        f"## Hashtags (colar no fim da descrição)\n```\n{hashtags}\n```\n\n"
        f"## Tags (campo de tags do YouTube, separadas por vírgula)\n```\n{tags}\n```\n\n"
        f"## Miniatura\n{seo['thumbnail']}\n\n"
        f"## Comentário fixado\n{seo['pinned_comment']}\n"
    )
