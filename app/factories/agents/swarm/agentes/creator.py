"""Validadores do pacote de postagem (reaproveitados por `postpack.py`/`swarm post` e por `interlude_designer.py`; a fase `creator` do grafo saiu na F8).
O CÓDIGO valida e descarta o que reprovar (nada da IA chega a um clip.json sem passar aqui): títulos (<= 100, sem marca/IA/japonês, aspas só com fala LITERAL do clipe),
descrição, tags (+ `CampaignPolicy.hashtags_base`), cta_question (compliance.cta_errors), texto de gancho (<= 2 linhas de 24, A-Z) e split_cards/1
(cards.validate_items + resolve + quote_ok, `say` achado nos trechos tocados). A IA devolve frases (`say`), nunca segundos. SEO: validação em agentes/seo.py.
"""
from __future__ import annotations

import re

from core import compliance
from factories.edit import cards as cards_mod


VERSION = "5"
PROMPTS = ["creator"]


TITLE_MAX, HOOK_LINE_MAX = 100, 24
QUOTE_RX = re.compile(r"[“\"]([^”\"]{2,})[”\"]")
HOOK_OK = re.compile(r"[A-Z0-9 .,'!?&:$%-]+")
LIM = {"title-slam": {"name": 22, "sub": 28, "stamp": 18}, "speech-bubbles": {"tag": 14}, "map-hop": {}}


# ---------------------------------------------------------------- ambiente de validação (tempo do clipe final)



# ---------------------------------------------------------------- consertos de código (em vez de descartar): texto, âncora (`say`) e tempo
def _cut_words(txt: str, limit: int) -> str:
    """Corta em fronteira de palavra até `limit` caracteres; tira pontuação/conectivo solto no fim."""
    if len(txt) <= limit:
        return txt
    out = txt[:limit + 1].rsplit(" ", 1)[0] if " " in txt[:limit + 1] else txt[:limit]
    out = re.sub(r"[\s,;:.\-]+$", "", out)
    out = re.sub(r"\s+(?:and|or|but|the|a|an|of|to|in|on|with|for|that|so|i|he|she|it|you|we|they)$", "", out, flags=re.I)
    return out.strip()


def _best_window(txt: str, limit: int) -> str:
    """Citação literal acima do limite: o maior trecho CONSECUTIVO de palavras com <= `limit` caracteres (empate: o mais perto do fim, onde costuma estar a frase forte)."""
    w = txt.split()
    best = ""
    for i in range(len(w)):
        for j in range(len(w), i, -1):
            c = " ".join(w[i:j])
            if len(c) <= limit:
                if len(c) >= len(best):
                    best = c
                break
    return re.sub(r"^[\s,;:.\-]+|[\s,;:.\-]+$", "", best)


def _toks(s: str) -> list[str]:
    return [re.sub(r"[^\w']", "", x.lower()) for x in str(s).split()]


def _played(env) -> list[dict]:
    from factories.edit import scorecard
    return [w for w in scorecard.played_words(env.words, env.tl) if re.sub(r"[^\w']", "", w["w"])]


def alt_say(env, min_t: float, hints: list[str], max_t: float | None = None) -> str | None:
    """Âncora ALTERNATIVA na fala tocada: 3-5 palavras consecutivas literais que começam em >= `min_t` s do clipe final (preferindo janela com palavra de `hints`;
    senão a primeira). Confere que a PRIMEIRA ocorrência da frase no clipe cai depois de `min_t` (o motor acha a 1ª ocorrência)."""
    from factories.edit import resolve as RS
    pw = _played(env)
    tk = [re.sub(r"[^\w']", "", w["w"].lower()) for w in pw]
    hs = {h for h in (re.sub(r"[^\w']", "", x.lower()) for x in hints) if len(h) >= 4}
    first = None
    for n in (4, 3, 5):
        for k in range(len(pw) - n + 1):
            if pw[k]["s"] < min_t or (max_t is not None and pw[k]["s"] > max_t):
                continue
            say = " ".join(re.sub(r"[^\w']", "", w["w"]) for w in pw[k:k + n])
            src = RS.find_phrase_played(env.words, say, env.tl.segments, 1)
            fin = None if src is None else env.tl.to_final(src)
            if fin is None or fin < min_t - 0.05:
                continue
            if hs & set(tk[k:k + n]):
                return say
            first = first or say
        if first:
            return first
    return None


def fuzzy_say(env, say: str) -> str | None:
    """`say` que não casa palavra por palavra: a janela de palavras tocadas, do mesmo tamanho, com mais palavras em comum (>= 70%)."""
    tg = [t for t in _toks(say) if t]
    if len(tg) < 2:
        return None
    pw = _played(env)
    tk = [re.sub(r"[^\w']", "", w["w"].lower()) for w in pw]
    best, bs = None, 0.0
    for k in range(len(pw) - len(tg) + 1):
        sc = sum(a == b for a, b in zip(tg, tk[k:k + len(tg)])) / len(tg)
        if sc > bs:
            best, bs = " ".join(re.sub(r"[^\w']", "", w["w"]) for w in pw[k:k + len(tg)]), sc
    return best if bs >= 0.7 else None


# ---------------------------------------------------------------- validação por campo (cada função devolve (limpo, descartes))
_CAMPAIGN = None          # campanha em validação (definida em clean_package): marcas e hashtags são POR campanha


def _base_tags() -> list[str]:
    """Hashtags fixas da `CampaignPolicy` da campanha; sem `DoubleCoverage` global."""
    from core import campaign_cfg
    return list(campaign_cfg.load(_CAMPAIGN)["hashtags_base"]) if _CAMPAIGN is not None else []


def _screen_bad(txt: str, name: str = "campo") -> list[str]:
    return [f["msg"] for f in compliance.text_findings({name: txt}, {name}, compliance.load_brands(campaign=_CAMPAIGN))]


def clean_titles(raw, env) -> tuple[list[str], list[dict]]:
    out, drop = [], []
    for t in raw if isinstance(raw, list) else []:
        t = re.sub(r"\s+", " ", str(t)).strip()
        why = []
        if not t:
            continue
        if len(t) > TITLE_MAX:
            why.append(f"{len(t)} > {TITLE_MAX} caracteres")
        why += _screen_bad(t, "title")
        for q in QUOTE_RX.findall(t):
            if not cards_mod.quote_ok(q, env.played):
                why.append(f"citação «{q}» não é fala literal do clipe")
        if t.lower() in [x.lower() for x in out]:
            why.append("repetido")
        (drop.append({"campo": "title", "texto": t, "motivo": "; ".join(why)}) if why else out.append(t))
    return out[:3], drop




def _compact_brand(txt: str) -> str | None:
    """Marca escrita sem separador (K1, BadBoys2...) que o regex por palavra não vê: compara `txt` e a marca só com [a-z0-9]."""
    t = re.sub(r"[^a-z0-9]", "", txt.lower())
    for b in compliance.load_brands(campaign=_CAMPAIGN):
        n = re.sub(r"[^a-z0-9]", "", b.lower())
        if n and (t == n or (len(n) >= 4 and n in t)):
            return b
    return None


def clean_tags(raw) -> tuple[list[str], list[dict]]:
    out, drop = [], []
    for t in raw if isinstance(raw, list) else []:
        t = re.sub(r"^#", "", str(t)).strip()
        why = [] if re.fullmatch(r"[A-Za-z0-9]{2,30}", t) else ["fora de [A-Za-z0-9]{2,30}"]
        why += _screen_bad(t, "tag")
        if (b := _compact_brand(t)):
            why.append(f"marca «{b}» (grafia colada) escrita (regra 12)")
        if t.lower() in [x.lower() for x in out]:
            continue
        (drop.append({"campo": "tag", "texto": t, "motivo": "; ".join(why)}) if why else out.append(t))
    base = _base_tags()                                              # hashtags fixas SÓ da `CampaignPolicy`; hashtag de outra campanha é descartada
    out = [t for t in out if t.lower() != "doublecoverage" or any(b.lower() == "doublecoverage" for b in base)]
    for b in reversed(base):
        if b.lower() not in [x.lower() for x in out]:
            out.insert(0, b)
    return out[:8], drop


def clean_cta(raw) -> tuple[str, list[dict]]:
    q = re.sub(r"\s+", " ", str(raw or "")).strip()
    errs = compliance.cta_errors(q) + _screen_bad(q, "cta")
    return ("", [{"campo": "cta_question", "texto": q, "motivo": "; ".join(errs)}]) if errs else (q, [])


def clean_hook(raw) -> tuple[list[str], list[dict]]:
    lines = [re.sub(r"\s+", " ", str(x)).strip().upper() for x in raw if str(x).strip()][:2] if isinstance(raw, list) else []
    why = []
    if not lines:
        why.append("vazio")
    for x in lines:
        if len(x) > HOOK_LINE_MAX or not HOOK_OK.fullmatch(x):
            why.append(f"«{x}»: > {HOOK_LINE_MAX} caracteres ou fora de A-Z/0-9/pontuação")
        why += _screen_bad(x, "overlay")
    return ([], [{"campo": "hook_text", "texto": " / ".join(lines), "motivo": "; ".join(why)}]) if why else (lines, [])


def clean_cards(raw, env) -> tuple[list[dict], list[dict]]:
    """Cartões: CONSERTA em código antes de descartar (texto acima do limite cortado em palavra; citação -> maior trecho literal que cabe; `say` aproximado/ausente -> âncora
    achada na fala tocada; cartão antes de 3 s -> empurrado para uma âncora depois do gancho; marca bloqueada da campanha no eyebrow -> campo limpo). Só descarta o que não tem conserto."""
    from factories.edit import resolve as RS
    ly = env.recipe["overlay_cards"]
    out, drop, starts = [], [], []
    brands = compliance.load_brands(campaign=env.c)
    brx = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in brands) + r")\b", re.I) if brands else None
    min_t = 3.0 + ly["lead_s"] + 0.05

    def fixed(x, how):
        env.consertos.append({"campo": "card", "texto": f"{x.get('eyebrow', '')} | {x.get('title', x.get('from'))}", "conserto": how})

    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict):
            continue
        x = {"kind": it.get("kind"), "say": str(it.get("say", "")).strip(), "eyebrow": cards_mod.tidy(str(it.get("eyebrow", ""))).upper(),
             "title": cards_mod.tidy(str(it.get("title", ""))).upper()}
        if x["kind"] == "counter":
            x.update({k: it.get(k) for k in ("from", "to")})
            x.pop("title", None)
        if x["kind"] not in cards_mod.KINDS or not x["say"]:
            drop.append({"campo": "card", "texto": f"{x['eyebrow']} | {x.get('title', x.get('from'))}", "motivo": "tipo inválido ou sem say"})
            continue
        if brx and brx.search(x["eyebrow"]):                              # marca bloqueada: só o campo sai
            x["eyebrow"] = ""
            fixed(x, "eyebrow tinha marca bloqueada da campanha: campo limpo")
        if len(x["eyebrow"]) > cards_mod.EYEBROW_MAX:
            old = x["eyebrow"]
            x["eyebrow"] = _cut_words(old, cards_mod.EYEBROW_MAX)
            fixed(x, f"eyebrow «{old}» ({len(old)}) cortado em palavra")
        if x["kind"] != "counter":
            lim = cards_mod.QUOTE_MAX if x["kind"] == "quote" else cards_mod.TITLE_MAX
            if len(x["title"]) > lim:
                old = x["title"]
                x["title"] = _best_window(old, lim) if x["kind"] == "quote" else _cut_words(old, lim)
                fixed(x, f"title «{old}» ({len(old)}) -> «{x['title']}» (limite {lim})")
        errs = cards_mod.validate_items([x], brands)
        if not errs:
            errs += [f["msg"] for f in compliance.text_findings({"eyebrow": x["eyebrow"], "title": x.get("title", "")}, {"eyebrow", "title"})]
        t = None
        if not errs:
            hints = (x["eyebrow"] + " " + str(x.get("title", ""))).split()
            src = RS.find_phrase_played(env.words, x["say"], env.tl.segments, 1)
            if src is None:                                               # say não achado: aproximado, senão âncora por assunto
                alt = fuzzy_say(env, x["say"]) or alt_say(env, min_t, hints)
                if alt:
                    fixed(x, f"say «{x['say']}» não achado -> «{alt}»")
                    x["say"] = alt
                    src = RS.find_phrase_played(env.words, alt, env.tl.segments, 1)
            t = None if src is None else env.tl.to_final(src)
            if t is None:
                errs.append(f"say '{x['say']}' não achado nos trechos tocados (sem âncora alternativa)")
            else:
                if t - ly["lead_s"] < 3.0:                               # cartão dentro do gancho: empurra para depois dos 3 s
                    alt = alt_say(env, min_t, hints)
                    t2 = None
                    if alt:
                        s2 = RS.find_phrase_played(env.words, alt, env.tl.segments, 1)
                        t2 = None if s2 is None else env.tl.to_final(s2)
                    if t2 is not None and t2 - ly["lead_s"] >= 3.0:
                        fixed(x, f"entrava em {t:.1f}s (gancho): âncora «{x['say']}» -> «{alt}» ({t2:.1f}s)")
                        x["say"], t = alt, t2
                    else:
                        errs.append(f"entra em {t:.1f}s, antes dos 3 s do gancho (sem âncora alternativa)")
                if not errs and x["kind"] == "quote" and not cards_mod.quote_ok(x["title"], env.played):
                    errs.append(f"citação «{x['title']}» não é fala literal do clipe")
        if errs:
            drop.append({"campo": "card", "texto": f"{x['eyebrow']} | {x.get('title', x.get('from'))}", "motivo": "; ".join(errs)})
            continue
        starts.append((t, x))
    last = -99.0
    for t, x in sorted(starts, key=lambda s: s[0]):
        if t - last < ly["min_card_s"]:
            drop.append({"campo": "card", "texto": f"{x['eyebrow']} | {x.get('title', '')}", "motivo": f"a {t - last:.1f}s do cartão anterior (< {ly['min_card_s']}s)"})
            continue
        out.append(x)
        last = t
    return out[:4], drop












# ---------------------------------------------------------------- rascunho clip.json + pré-voo













# ---------------------------------------------------------------- agente
def campaign_brief(c) -> str:
    """Bloco CAMPANHA da mensagem do usuário: perfil, hashtags fixas, foco de busca e URL do episódio (campanha.json) — cada campanha é independente."""
    from core import campaign_cfg
    cfg = campaign_cfg.load(c)
    return "\n".join(["# CAMPANHA (manda sobre qualquer exemplo do prompt; use SÓ o que está aqui)", f"campanha: {c.name}", f"perfil: {cfg['perfil'] or '(não informado)'}",
                      f"hashtags fixas da campanha (o código as põe na frente): {', '.join(cfg['hashtags_base']) or 'nenhuma'}",
                      f"foco de busca (seo_foco): {', '.join(cfg.get('seo_foco') or []) or '(não informado)'}",
                      f"episodio_url: {cfg.get('episodio_url') or '(sem URL: não escreva nenhuma URL)'}"]) + "\n"








