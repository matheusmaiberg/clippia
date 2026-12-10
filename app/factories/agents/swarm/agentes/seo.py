"""Validação POR CÓDIGO do pacote SEO do creator v2 (legenda curta, descrição do YouTube, keywords, hashtags). Sem LLM, sem I/O.
Cada função devolve (limpo, descartes) com o mesmo formato do creator ({campo, texto, motivo}); nada do que a IA escreve entra no clip.json sem passar aqui.
Cada campanha é independente: hashtags_base, seo_foco e episodio_url vêm do campanha.json da campanha em foco (core/campaign_cfg).
Honestidade: keyword só passa se descreve o que o clipe mostra/diz (metade dos tokens no roteiro tocado, na ficha da história ou nas entidades do mapa).
"""
from __future__ import annotations

import re

from core import compliance

CAPTION_MAX, DESC_YT_MIN, DESC_YT_MAX, DESC_YT_ALVO = 150, 300, 2000, 800
KW_MIN, KW_MAX, KW_CSV_MAX, KW_TERM_MAX, KW_WORDS_MAX = 12, 25, 500, 45, 6
HASH_MIN, HASH_MAX = 3, 5
FIX = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "...", " ": " "})
EMOJI = compliance.EMOJI                       # a regra de 'inglês simples' mora em core.compliance (usada também pelo post.json)
ASCII_OK = re.compile(r"[\x20-\x7e\n]*")
CAPTION_OK = compliance.CAPTION_OK
KW_OK = re.compile(r"[A-Za-z0-9][A-Za-z0-9 '&.\-]*")
URL_RX = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.I)
STOP = {"a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or", "vs", "with", "by", "from", "is", "his", "her", "he", "she", "it", "its", "as", "about"}
# termos de FORMATO/intenção de busca que não precisam constar no roteiro (descrevem o tipo de vídeo, não o conteúdo)
GENERIC = {"clip", "clips", "podcast", "podcasts", "interview", "interviews", "episode", "full", "video", "shorts", "short", "show", "highlights", "highlight",
           "moment", "moments", "talk", "conversation", "story"}


def toks(s: str) -> list[str]:
    """Tokens de comparação: minúsculas, sem stopwords, plural simples ('s' final) normalizado."""
    out = []
    for t in re.findall(r"[a-z0-9]+", s.lower()):
        if t in STOP:
            continue
        out.append(t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t)
    return out


def _flat(x) -> str:
    if isinstance(x, str):
        return x
    if isinstance(x, dict):
        return " ".join(_flat(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        return " ".join(_flat(v) for v in x)
    return ""


def stories_overlapping(idx, stories: list[dict], t0: float, t1: float) -> list[dict]:
    out = []
    for s in stories or []:
        try:
            a, b = idx.units[idx.pos[s["u_start"]]].start, idx.units[idx.pos[s["u_end"]]].end
        except (KeyError, IndexError):
            continue
        if a <= t1 and b >= t0:
            out.append(s)
    return out


def evidence_tokens(played: str, stories: list[dict], mp: dict | None, cfg: dict, t0: float = 0.0, t1: float = 0.0, idx=None) -> set[str]:
    """Tokens que podem sustentar uma keyword: roteiro tocado + ficha(s) da história + entidades do mapa (pessoas citadas no trecho, capítulos que o cobrem)
    + termos de formato (GENERIC) + seo_foco e perfil da campanha (a campanha declara o tema do canal)."""
    base = played + " " + " ".join(_flat(s) for s in stories)
    ev = set(toks(base))
    mp = mp or {}
    for p in mp.get("people") or []:
        last = toks(str(p.get("name", "")))
        if last and last[-1] in ev:                              # só a pessoa que aparece no trecho empresta papel/notas ("former heavyweight champion")
            ev |= set(toks(_flat(p)))
    if idx is not None:
        for ch in mp.get("chapters") or []:
            try:
                a, b = idx.units[idx.pos[ch["u_start"]]].start, idx.units[idx.pos[ch["u_end"]]].end
            except (KeyError, IndexError):
                continue
            if a <= t1 and b >= t0:
                ev |= set(toks(f"{ch.get('title', '')} {ch.get('summary', '')}"))
    ev |= set(toks(_flat(cfg.get("seo_foco") or [])))
    ev |= set(toks(cfg.get("perfil") or ""))
    return ev | set(toks(" ".join(GENERIC)))


def ascii_fix(s: str) -> str:
    return str(s or "").translate(FIX)


def _lang_bad(txt: str, name: str) -> list[str]:
    """IA e japonês (marca NÃO: o texto de postagem pode citar nomes reais do conteúdo; marca só vale em texto de TELA)."""
    return [f["msg"] for f in compliance.text_findings({name: txt}, set(), [])]


# ---------------------------------------------------------------- hashtags
def clean_hashtags(raw, base: list[str], other_campaign_tags: set[str] = frozenset()) -> tuple[list[str], list[dict]]:
    """3-5 hashtags: as da campanha primeiro, depois as da IA ([A-Za-z0-9]{2,30}, sem IA/japonês); hashtag de OUTRA campanha é descartada."""
    out, drop = [], []
    for t in raw if isinstance(raw, list) else []:
        t = re.sub(r"^#", "", str(t)).strip()
        why = [] if re.fullmatch(r"[A-Za-z0-9]{2,30}", t) else ["fora de [A-Za-z0-9]{2,30}"]
        why += _lang_bad(t, "hashtag")
        if t.lower() in {x.lower() for x in other_campaign_tags} - {b.lower() for b in base}:
            why.append("hashtag de OUTRA campanha")
        if t.lower() in [x.lower() for x in out + list(base)]:
            continue
        (drop.append({"campo": "hashtag", "texto": t, "motivo": "; ".join(why)}) if why else out.append(t))
    return (list(base) + out)[:HASH_MAX], drop


# ---------------------------------------------------------------- legenda curta
def clean_caption(raw, hashtags: list[str]) -> tuple[str, list[dict]]:
    c = re.sub(r"\s+", " ", re.sub(r"#\w+", "", ascii_fix(raw))).strip()
    if not c:
        return "", []
    why = [f"{len(c)} > {CAPTION_MAX} caracteres"] if len(c) > CAPTION_MAX else []
    if not CAPTION_OK.fullmatch(c):
        why.append("fora de inglês simples (só ASCII e emoji)")
    why += _lang_bad(c, "caption")
    if why:
        return "", [{"campo": "caption_short", "texto": c, "motivo": "; ".join(why)}]
    return (c + "".join(f" #{t}" for t in hashtags)).strip(), []


# ---------------------------------------------------------------- keywords
def clean_keywords(raw, ev: set[str]) -> tuple[list[str], list[dict]]:
    out, drop, seen = [], [], set()
    for k in raw if isinstance(raw, list) else []:
        t = re.sub(r"\s+", " ", ascii_fix(str(k))).strip().strip(",;")
        if not t:
            continue
        why = []
        tk = toks(t)
        if len(t) > KW_TERM_MAX or len(t.split()) > KW_WORDS_MAX:
            why.append(f"longa demais (> {KW_TERM_MAX} caracteres ou {KW_WORDS_MAX} palavras)")
        if not KW_OK.fullmatch(t):
            why.append("caracteres fora de [A-Za-z0-9 '&.-] (sem # nem não-ASCII)")
        why += _lang_bad(t, "keyword")
        hit = [x for x in tk if x in ev]
        if not tk:
            why.append("sem palavra de conteúdo")
        elif len(hit) * 2 < len(tk):
            why.append(f"sem evidência: só {len(hit)}/{len(tk)} palavras no roteiro/ficha/entidades ({[x for x in tk if x not in ev][:4]} ausentes)")
        key = " ".join(sorted(set(tk)))
        if not why and key in seen:
            why.append("repetida")
        if why:
            drop.append({"campo": "keyword", "texto": t, "motivo": "; ".join(why)})
            continue
        seen.add(key)
        out.append(t)
    keep, n = [], 0
    for t in out:                                               # <= 25 termos e <= 500 caracteres no campo de tags do YouTube
        n += len(t) + (2 if keep else 0)
        if len(keep) >= KW_MAX or n > KW_CSV_MAX:
            drop.append({"campo": "keyword", "texto": t, "motivo": f"além do limite ({KW_MAX} termos / {KW_CSV_MAX} caracteres no campo de tags)"})
            continue
        keep.append(t)
    return keep, drop


def keywords_csv(kws: list[str]) -> str:
    return ", ".join(kws)


# ---------------------------------------------------------------- descrição do YouTube
def clean_ytdesc(raw, cfg: dict, hashtags: list[str], keywords: list[str]) -> tuple[str, list[dict], list[str]]:
    """-> (descrição final, descartes, avisos). A URL do episódio é a ÚNICA permitida; o código garante a linha de crédito e as hashtags no fim."""
    d = ascii_fix(raw)
    d = "\n".join(l.rstrip() for l in d.replace("\r", "").split("\n"))
    d = re.sub(r"\n{3,}", "\n\n", d).strip()
    if not d:
        return "", [], []
    url = (cfg.get("episodio_url") or "").strip()
    why, avisos = [], []
    d = re.sub(r"(?m)^[ \t]*(?:#\w+[ \t]*)+$", "", d)           # linha só de hashtags (a IA pode ter escrito): o código refaz no fim
    d = re.sub(r"(?<!\w)#\w+", "", d)
    d = re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", d)).strip()
    for u in URL_RX.findall(d):
        if not url or u.rstrip(".,;:!?") != url:
            why.append(f"URL «{u[:50]}» que não é o episodio_url da campanha")
    if url and url not in d:
        d += f"\n\nFull episode: {url}"
    if hashtags:
        d += "\n\n" + " ".join(f"#{t}" for t in hashtags)
    if not ASCII_OK.fullmatch(d):
        why.append("não é inglês simples (caracteres fora de ASCII)")
    why += _lang_bad(d, "youtube_description")
    if len(d) > DESC_YT_MAX:
        why.append(f"{len(d)} > {DESC_YT_MAX} caracteres")
    if len(d) < DESC_YT_MIN:
        why.append(f"{len(d)} < {DESC_YT_MIN} caracteres (curta demais para busca)")
    low = d.lower()
    for k in keywords:
        if len(k.split()) >= 2 and low.count(k.lower()) > 3:
            why.append(f"keyword stuffing: «{k}» aparece {low.count(k.lower())}x (máximo 3 no código; o prompt pede 2)")
    if why:
        return "", [{"campo": "youtube_description", "texto": d[:300], "motivo": "; ".join(why)}], []
    if len(d) < DESC_YT_ALVO:
        avisos.append(f"descrição com {len(d)} caracteres (alvo {DESC_YT_ALVO}-1800)")
    if keywords and not any(k.lower() in low[:150] for k in keywords) and not any(t in low[:150] for k in keywords for t in k.lower().split() if len(t) > 4):
        avisos.append("os primeiros 150 caracteres não trazem nenhuma keyword aceita")
    if "topics:" not in low:
        avisos.append("sem linha «Topics:»")
    return d, [], avisos


def clean_seo(raw: dict, cfg: dict, ev: set[str], base_tags: list[str], other_tags: set[str] = frozenset()) -> dict:
    """Pacote SEO completo a partir da resposta crua da IA. -> {caption_short, youtube_description, keywords, hashtags, descartes, avisos}."""
    drops, avisos = [], []
    hashtags, d = clean_hashtags(raw.get("hashtags") or raw.get("tags"), base_tags, other_tags); drops += d
    if len(hashtags) < HASH_MIN:
        avisos.append(f"{len(hashtags)} hashtags (< {HASH_MIN})")
    kws, d = clean_keywords(raw.get("keywords"), ev); drops += d
    if len(kws) < KW_MIN:
        avisos.append(f"{len(kws)} keywords aceitas (< {KW_MIN})")
    cap, d = clean_caption(raw.get("caption_short"), hashtags); drops += d
    desc, d, av = clean_ytdesc(raw.get("youtube_description"), cfg, hashtags, kws); drops += d; avisos += av
    return {"caption_short": cap, "youtube_description": desc, "keywords": kws, "hashtags": hashtags, "descartes": drops, "avisos": avisos}
