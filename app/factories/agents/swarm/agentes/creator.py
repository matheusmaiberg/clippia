"""Agente creator (prompt v2, SEO): PACOTE DE POSTAGEM por candidato da lista de trabalho (saída da fase `fit`: os ids escolhidos da nota).
UMA requisição para todos os candidatos (capacidade `creator`); o CÓDIGO valida e descarta o que reprovar (nada da IA chega ao clip.json sem passar aqui):
  títulos (<= 100, sem marca/IA/japonês, aspas só com fala LITERAL do clipe), descrição, tags (+ `CampaignPolicy.hashtags_base`), cta_question (compliance.cta_errors),
  texto de gancho (<= 2 linhas de 24, A-Z), split_cards/1 (cards.validate_items + resolve + quote_ok, `say` achado nos trechos tocados) e
  interludes/1 (render.interlude_windows = a MESMA validação do render: podcast visível >= 60%, gancho e payoff livres, rótulos A-Z, quote literal).
A IA devolve frases (`say`), nunca segundos. Para os melhores candidatos monta um RASCUNHO clip.json (cortes/C##/<metadados>/clip-ai-draft.json) e roda
`render --preflight-only` (sem renderizar vídeo); só entram os que passam sem ERRO.
SEO (creator_v2; validação em agentes/seo.py): caption_short (<=150), youtube_description (300-2000, só a URL do episodio_url, hashtags no fim), keywords (12-25, evidência no roteiro/ficha/mapa),
hashtags (3-5, as da campanha primeiro). Cada campanha é independente (campanha.json: hashtags_base, seo_foco, episodio_url).
Saída: creator.json (creator/1) + o rascunho. Texto sugerido por LLM e validado por código é permitido; nenhuma mídia é gerada.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from core.atomicio import write_json
from core.contracts import part_indices
from core.paths import PROJECT_ROOT
from core.settings import load as settings
from core import prompt_store
from core.cliplayout import clip_dir, parse_clip_ref

from factories.edit import cards as cards_mod
from core import compliance

from . import episode_map, fit, seo
from .common import Ctx, script_lines, selected

VERSION = "5"
PROMPTS = ["creator"]
RECIPE = "podcasts/interlude"


def _rel(ctx, p) -> str:
    """Grava caminho relativo à campanha (a pasta pode mudar de lugar sem quebrar o run)."""
    try:
        return Path(p).resolve().relative_to(ctx.c.root.resolve()).as_posix()
    except ValueError:
        return str(p)
TITLE_MAX, DESC_MAX, HOOK_LINE_MAX = 100, 200, 24
QUOTE_RX = re.compile(r"[“\"]([^”\"]{2,})[”\"]")
HOOK_OK = re.compile(r"[A-Z0-9 .,'!?&:$%-]+")
LIM = {"title-slam": {"name": 22, "sub": 28, "stamp": 18}, "speech-bubbles": {"tag": 14}, "map-hop": {}}
TYPES = tuple(LIM)


# ---------------------------------------------------------------- ambiente de validação (tempo do clipe final)
class Env:
    """Trechos de origem do clipe (como o `clip` os monta), linha do tempo e palavras tocadas. full=True aplica câmera e snap de emenda (rascunho)."""

    def __init__(self, ctx: Ctx, m: dict, recipe: dict, full: bool = False, episode_map: dict | None = None):
        from factories.edit import camera, render as RD, resolve as RS, scorecard
        from factories.edit.timeline import Timeline
        self.c, self.idx, self.words, self.recipe, self.m = ctx.c, ctx.idx, ctx.words(), recipe, m
        self.episode_map = episode_map  # Para desambiguação de pronomes
        self.consertos: list[dict] = []                 # cada conserto de código (cartão/interlúdio) é registrado aqui
        cr = recipe["cut_rules"]
        if m.get("parts"):
            segs = RS.segments_from_parts(self.idx, self.words, m["parts"], cr)
        else:
            i, j = self.idx.span(m["u_start"], m["u_end"])
            segs = RS.normalize_segments(RS.segments_from_units(self.idx, self.words, i, j, cr))
        self.cams, self.snap, self.warns, self.segs_origem = [], [], [], None
        if full:
            fr = recipe.get("framing", {})
            detect = None
            if fr.get("face_detect") == "mediapipe":
                from factories.vision import face as VF
                detect = VF.detect_center
            self.cams, self.warns, segs = camera.plan(RD.find_source(self.c, {}), segs, self.c.cameras, recipe["framing"]["default_cx"], self.words,
                                                      roi=fr.get("webcam_roi"), source_w=recipe.get("canvas", {}).get("source_w"),
                                                      face_offset_x=fr.get("face_offset_x", 0.0), track_y=bool(fr.get("track_y")),
                                                      source_h=fr.get("src_h"), default_y=recipe.get("layout", {}).get("anchor_y_src"),
                                                      face_offset_y=fr.get("face_offset_y", 0.0), face_detect=detect)
            wav = self.c.transcricao / "audio" / f"{ctx.episode}.wav"
            if wav.exists():
                from factories.edit import seams
                self.segs_origem = [list(s) for s in segs]
                segs, self.snap = seams.snap_segments(seams.Audio(wav), self.words, [tuple(s) for s in segs], units=self.idx.units)
        self.segs = [tuple(s) for s in segs]
        self.tl = Timeline(self.segs, recipe["speed"])
        self.played = " ".join(w["w"] for w in scorecard.played_words(self.words, self.tl))

    def payoff_window(self) -> list[float] | None:
        parts = self.m.get("parts") or []
        if not parts or parts[-1].get("role") != "payoff":
            return None
        ks = part_indices(self.idx, parts[-1])
        t = self.tl.to_final(self.idx.units[ks[0]].start) if ks else None
        return [round(t, 2), round(self.tl.final_dur, 2)] if t is not None else None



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


def _played(env: "Env") -> list[dict]:
    from factories.edit import scorecard
    return [w for w in scorecard.played_words(env.words, env.tl) if re.sub(r"[^\w']", "", w["w"])]


def alt_say(env: "Env", min_t: float, hints: list[str], max_t: float | None = None) -> str | None:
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


def fuzzy_say(env: "Env", say: str) -> str | None:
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


def clean_titles(raw, env: Env) -> tuple[list[str], list[dict]]:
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


def clean_desc(raw) -> tuple[str, list[dict]]:
    d = re.sub(r"\s+", " ", str(raw or "")).strip()
    why = [f"{len(d)} > {DESC_MAX} caracteres"] if len(d) > DESC_MAX else []
    why += _screen_bad(d, "description") + ([] if re.fullmatch(r"[\x20-\x7e’“”…]*", d) else ["não é inglês simples (caracteres fora de ASCII)"])
    d = re.sub(r"#\w+", "", d).strip()
    if why:
        return "", [{"campo": "description", "texto": d, "motivo": "; ".join(why)}]
    return (d + "".join(f" #{t}" for t in _base_tags())).strip(), []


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


def clean_cards(raw, env: Env) -> tuple[list[dict], list[dict]]:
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


def _plan(items: list[dict], env: Env) -> dict:
    lim = {}
    pw = env.payoff_window()
    if pw:
        lim["payoff_window"] = pw
    return {"schema": "interludes/1", "pack": "registry-basico@1", "limits": lim, "items": items}


def clean_interludes(raw, env: Env) -> tuple[list[dict], list[dict]]:
    from factories.edit import render as RD
    items, drop = [], []
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict) or it.get("type") not in TYPES or not isinstance(it.get("params"), dict) or not str(it.get("start_say", "")).strip():
            drop.append({"campo": "interlude", "texto": str(it)[:80], "motivo": "tipo fora do catálogo, sem params ou sem start_say"})
            continue
        t, p = it["type"], {}
        why = []
        for k, v in it["params"].items():
            if isinstance(v, str):
                p[k] = v.strip().upper()
                if len(p[k]) > LIM[t].get(k, 40):
                    why.append(f"{k} {len(p[k])} > {LIM[t].get(k, 40)} caracteres")
            else:
                p[k] = v
        if t == "speech-bubbles":
            p["bubbles"] = [{k: (v.strip().upper() if k == "text" else v) for k, v in b.items()} for b in p.get("bubbles", []) if isinstance(b, dict)]
            for b in p["bubbles"]:                                   # ajuste de código: o balão É a fala literal (`quote_say`) quando ela existe no clipe
                if b.get("quote_say") and cards_mod.quote_ok(b["quote_say"], env.played):
                    b["text"] = str(b["quote_say"]).strip().upper()
        if t == "title-slam" and not all(p.get(k) for k in ("name", "sub", "stamp")):
            why.append("title-slam exige name, sub e stamp")
        end = {"say": str(it["end_say"]).strip(), "lead_s": 0.06} if it.get("end_say") else {"dur_s": float(it.get("dur_s") or 2.0)}
        x = {"id": f"i{len(items) + 1}", "type": f"{t}@1", "start": {"say": str(it["start_say"]).strip(), "lead_s": 0.1}, "end": end, "params": p}
        spec = {"interludes": _plan([x], env)}
        _, fs, _ = RD.interlude_windows(spec, env.recipe, env.words, env.tl)
        errs_i = [f for f in fs if f["nivel"] == "ERRO"]
        hp = float((env.recipe.get("interludes") or {}).get("hook_protect_s", 2.5))
        if errs_i and not why and all(f["codigo"] in ("interludio_cobre_gancho", "interludio_sem_ancora") for f in errs_i):
            hints = [str(v) for k, v in p.items() if isinstance(v, str)]                    # nome/rótulo do interlúdio guia a âncora nova (ex.: title-slam no nome da pessoa)
            old_say = x["start"]["say"]
            alt = (fuzzy_say(env, old_say) if any(f["codigo"] == "interludio_sem_ancora" for f in errs_i) else None) or alt_say(env, hp + 0.1 + 0.05, hints)
            if alt:
                x2 = dict(x, start={"say": alt, "lead_s": 0.1}, end=({"dur_s": 2.0} if "say" in x["end"] else x["end"]))
                _, fs2, _ = RD.interlude_windows({"interludes": _plan([x2], env)}, env.recipe, env.words, env.tl)
                if not [f for f in fs2 if f["nivel"] == "ERRO"]:
                    env.consertos.append({"campo": "interlude", "texto": f"{t} {old_say!r}", "conserto": f"âncora «{old_say}» ({'; '.join(f['codigo'] for f in errs_i)}) -> «{alt}» depois do gancho"})
                    x, fs = x2, fs2
        why += [f"[{f['codigo']}] {f['msg']}" for f in fs if f["nivel"] == "ERRO"]
        if why:
            drop.append({"campo": "interlude", "texto": f"{t} {it.get('start_say')!r}", "motivo": "; ".join(why)})
        else:
            items.append(x)
    while items:                                                  # conjunto: sobreposição, excesso, podcast visível; descarta o último até passar
        _, fs, _ = RD.interlude_windows({"interludes": _plan(items, env)}, env.recipe, env.words, env.tl)
        errs = [f for f in fs if f["nivel"] == "ERRO"]
        if not errs:
            break
        gone = items.pop()
        drop.append({"campo": "interlude", "texto": f"{gone['type']} {gone['start'].get('say')!r}", "motivo": "conjunto: " + "; ".join(f"[{f['codigo']}] {f['msg']}" for f in errs)[:240]})
    for n, it in enumerate(sorted(items, key=lambda i: i["id"]), 1):
        it["id"] = f"i{n}"
    return items, drop


def evidence_for(ctx: Ctx, env: Env, mp: dict | None) -> set[str]:
    """Tokens que sustentam as keywords do clipe: roteiro tocado + ficha(s) da história + entidades do mapa (+ foco SEO da campanha)."""
    from core import campaign_cfg
    t0, t1 = (min(a for a, _ in env.segs), max(b for _, b in env.segs)) if env.segs else (0.0, 0.0)
    return seo.evidence_tokens(env.played, seo.stories_overlapping(env.idx, (mp or {}).get("stories") or [], t0, t1), mp, campaign_cfg.load(env.c), t0, t1, env.idx)


def _disambiguate_pronouns(text: str, env: Env, field_name: str) -> tuple[str, list[dict]]:
    """Substitui pronomes ambíguos (he/him/his) por nomes explícitos baseado no contexto do momento.
    Retorna (texto_corrigido, lista_de_conserto)."""
    import re
    consertos = []
    if not text:
        return text, consertos
    
    # Carrega referentes do episode_map se disponível
    mp = getattr(env, 'episode_map', None)
    referents = {}
    if mp and mp.get("stories"):
        for s in mp["stories"]:
            for r in s.get("referents") or []:
                pid = r.get("refers_to")
                pron = r.get("pronoun")
                if pid and pron:
                    referents[pron.lower()] = pid
    
    # Também usa people do mapa
    people_list = mp.get("people") if mp else []
    for p in people_list:
        name = p.get("name")
        if name:
            # Mapeia pronomes comuns para o nome
            referents.setdefault("he", name)
            referents.setdefault("him", name)
            referents.setdefault("his", name)
            referents.setdefault("she", name)
            referents.setdefault("her", name)
            referents.setdefault("hers", name)
    
    # Se não há referentes, não faz nada
    if not referents:
        return text, consertos
    
    # Pronomes de 3a pessoa que podem ser ambíguos
    pronouns_3rd = {"he", "him", "his", "she", "her", "hers"}
    
    def replace_pronoun(match):
        pron = match.group(0).lower()
        if pron in referents:
            replacement = referents[pron]
            consertos.append({"campo": field_name, "conserto": f"pronome '{pron}' -> '{replacement}'"})
            # Mantém capitalização original
            if match.group(0)[0].isupper():
                return replacement.capitalize()
            return replacement
        return match.group(0)
    
    # Substitui pronomes isolados (com word boundaries)
    pattern = r'\b(' + '|'.join(re.escape(p) for p in pronouns_3rd) + r')\b'
    result = re.sub(pattern, replace_pronoun, text, flags=re.IGNORECASE)
    
    return result, consertos


def clean_package(raw: dict, env: Env, ev: set[str] | None = None) -> dict:
    """`ev` = evidência das keywords (evidence_for); sem ela as keywords não são validadas contra o roteiro e TODAS são descartadas (nunca aceitar sem prova)."""
    global _CAMPAIGN
    _CAMPAIGN = env.c
    env.consertos = []
    drops = []
    titles, d = clean_titles(raw.get("titles"), env); drops += d
    from core import campaign_cfg
    cfg = campaign_cfg.load(env.c)
    sg = seo.clean_seo({**raw, "hashtags": raw.get("hashtags") or raw.get("tags")}, cfg, ev or set(), _base_tags(), set()); drops += sg["descartes"]
    desc, d = clean_desc(raw.get("description") or re.sub(r"[^\x20-\x7e]", "", re.sub(r"#\w+", "", sg["caption_short"])).strip()); drops += d
    tags, d = clean_tags(raw.get("tags") or raw.get("hashtags")); drops += d
    cta, d = clean_cta(raw.get("cta_question")); drops += d
    hook, d = clean_hook(raw.get("hook_text")); drops += d
    
    # Auto-fix pronomes ambíguos no hook_text (texto de tela)
    if hook:
        fixed_hook = []
        for h in hook:
            fixed_h, cons = _disambiguate_pronouns(h, env, "hook_text")
            fixed_hook.append(fixed_h)
            env.consertos.extend(cons)
        hook = fixed_hook
    
    cards, d = clean_cards(raw.get("cards"), env); drops += d
    inter, d = clean_interludes(raw.get("interludes"), env); drops += d
    ok = bool(titles and hook and cta)
    return {"titles": titles, "description": desc, "caption_short": sg["caption_short"], "youtube_description": sg["youtube_description"], "keywords": sg["keywords"],
            "hashtags": sg["hashtags"], "seo_avisos": sg["avisos"], "tags": tags, "cta_question": cta, "hook_text": hook, "cards": cards, "interludes": inter,
            "completo": ok, "descartes": drops, "consertos": list(env.consertos), "note": str(raw.get("note", ""))[:300]}


# ---------------------------------------------------------------- rascunho clip.json + pré-voo

def _moment_hash(m: dict) -> str:
    """REQ-CID-01: Hash SHA1 dos dados do momento (start, end, parts, hook, title, reason, category, dur).
    Usado como parte da chave em creator_ids.json para garantir que o mesmo momento sempre mapeia para o mesmo C##."""
    # Normaliza os campos relevantes do momento
    data = {
        "start": m.get("start"),
        "end": m.get("end"),
        "parts": m.get("parts"),
        "hook": m.get("hook"),
        "title": m.get("title"),
        "reason": m.get("reason"),
        "category": m.get("category"),
        "dur": m.get("dur"),
    }
    # Serializa de forma determinística
    import json
    serialized = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(serialized.encode("utf-8")).hexdigest()[:16]


def segment_id(c, m: dict, taken: set[str], reg_path: Path | None = None, key: str = "") -> str:
    """C## do segmento: o do julgamento cego que cobre o momento (mesmo critério da prata); senão o próximo livre (sem colidir com `taken`).
    ESTÁVEL: o id escolhido para o candidato fica em `creator_ids.json` do run e é reutilizado (re-rodar não cria pasta nova em cuts/).
    REQ-CID-01: Chave = `f"{cand_id}:{moment_hash}"`; valida se momento bate; se não, aloca novo C##."""
    from core.atomicio import read_json
    reg = read_json(reg_path) if reg_path and reg_path.exists() else {}
    
    # REQ-CID-01: Usa hash do momento como parte da chave
    moment_h = _moment_hash(m)
    full_key = f"{key}:{moment_h}" if key else moment_h
    
    if full_key in reg and reg[full_key] not in taken:
        cid = reg[full_key]
        # Valida se o momento ainda bate (proteção contra mudança de dados)
        if _moment_matches(c, m, cid):
            return cid
        # Se não bate, invalida a entrada e continua para alocar novo
        del reg[full_key]
    
    cid = _new_segment_id(c, m, taken)
    if reg_path is not None:
        reg[full_key] = cid
        write_json(reg_path, reg, indent=1)
    return cid


def _moment_matches(c, m: dict, cid: str) -> bool:
    """Verifica se o momento `m` corresponde ao clipe `cid` existente (mesmo critério da prata)."""
    from core.atomicio import read_json
    from factories.eval import metrics
    from factories.edit import render as RD
    from core.cliplayout import clip_dir, parse_clip_ref
    
    # Tenta ler o clip.json existente para comparar
    try:
        cr = parse_clip_ref(c.root, cid)
    except SystemExit:
        return False
    clip_folder = clip_dir(c, cr.folder.name)
    for meta_name in (RD.next_clip_id.__self__.naming.clipes["metadados"] if hasattr(RD.next_clip_id, '__self__') else "_fontes",
                      settings().naming.clipes["metadados"]):
        spec_path = clip_folder / meta_name / "clip.json"
        if spec_path.exists():
            try:
                spec = read_json(spec_path)
                segs = spec.get("segments", [])
                if segs:
                    start = segs[0][0]
                    end = segs[-1][1]
                    return metrics.matches((start, end), (m["start"], m["end"]))
            except Exception:
                pass
    
    # Fallback: compara com julgamento cego
    for k in sorted(c.runs.glob("blind_*/chave.json")):
        for iid, it in read_json(k)["itens"].items():
            if iid == cid and metrics.matches((it["start"], it["end"]), (m["start"], m["end"])):
                return True
    return False


def _new_segment_id(c, m: dict, taken: set[str]) -> str:
    from core.atomicio import read_json
    from factories.eval import metrics
    from factories.edit import render as RD
    best = None
    for k in sorted(c.runs.glob("blind_*/chave.json")):
        for iid, it in read_json(k)["itens"].items():
            if metrics.matches((it["start"], it["end"]), (m["start"], m["end"])) and iid not in taken:
                best = iid
                break
        if best:
            return best
    nxt = int(RD.next_clip_id(c)[1:])
    while f"C{nxt:02d}" in taken:
        nxt += 1
    return f"C{nxt:02d}"


def draft_spec(ctx: Ctx, cand: dict, pkg: dict, env: Env, cid: str) -> dict:
    spec = {"schema": "clip/1", "recipe": RECIPE, "campaign": ctx.c.name, "episode": ctx.episode, "segments": [list(s) for s in env.segs], "cameras": env.cams,
            "hook": pkg["hook_text"], "title": pkg["titles"][0], "tags": pkg["tags"], "triggers": []}
    for k_clip, k_pkg in (("description_yt", "youtube_description"), ("caption_short", "caption_short"), ("keywords", "keywords"), ("hashtags", "hashtags")):
        if pkg.get(k_pkg):                                                   # SEO (creator v2); clipes/rascunhos antigos seguem sem esses campos
            spec[k_clip] = pkg[k_pkg]
    if env.m.get("parts"):
        from factories.edit import resolve as RS
        spec["phases"] = RS.phases_for_parts(env.idx, env.words, env.m["parts"], env.recipe["cut_rules"], env.tl.final_dur)
    if pkg["cards"]:
        spec["split_cards"] = {"schema": "split_cards/1", "items": pkg["cards"]}
    spec["cta_question"] = pkg["cta_question"]
    if pkg["interludes"]:
        spec["interludes"] = _plan(pkg["interludes"], env)
    slug = re.sub(r"[^a-z0-9]+", "-", pkg["titles"][0].lower()).strip("-")[:40]
    spec["id"], spec["nome"] = cid, slug or cand["id"]
    if env.segs_origem:
        spec["segments_origem"], spec["snap_report"] = env.segs_origem, env.snap
    spec["ai_draft"] = {"run": ctx.c.name, "candidate": cand["id"], "titles": pkg["titles"], "description": pkg["description"], "generated": datetime.now().isoformat(timespec="seconds"),
                        "aviso": "RASCUNHO da IA: texto validado pelo código, mas ninguém assistiu ao clipe; rode /clip-preflight e leia o roteiro antes de renderizar."}
    return spec


def preflight_cli(c, spec_path: Path) -> dict:
    """`clippia render --spec ... --recipe podcasts/standard-interludes --preflight-only` (nada é renderizado). -> {rc, erros[], avisos[]}."""
    cmd = ["clippia", "render", "--campaign", c.name, "--spec", str(spec_path), "--recipe", RECIPE,
           "--preflight-only"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=600, cwd=str(PROJECT_ROOT))
    lines = [x.strip() for x in (p.stdout or "").splitlines() if "pré-voo" in x]
    errs = [x for x in lines if "pré-voo ERRO" in x]
    return {"rc": p.returncode, "erros": errs, "avisos": [x for x in lines if "pré-voo AVISO" in x],
            "falha": (p.stderr or "")[-400:] if p.returncode not in (0,) else "", "preflight_md": str(spec_path.parent / "preflight.md")}


# ---------------------------------------------------------------- agente
def campaign_brief(c) -> str:
    """Bloco CAMPANHA da mensagem do usuário: perfil, hashtags fixas, foco de busca e URL do episódio (campanha.json) — cada campanha é independente."""
    from core import campaign_cfg
    cfg = campaign_cfg.load(c)
    return "\n".join(["# CAMPANHA (manda sobre qualquer exemplo do prompt; use SÓ o que está aqui)", f"campanha: {c.name}", f"perfil: {cfg['perfil'] or '(não informado)'}",
                      f"hashtags fixas da campanha (o código as põe na frente): {', '.join(cfg['hashtags_base']) or 'nenhuma'}",
                      f"foco de busca (seo_foco): {', '.join(cfg.get('seo_foco') or []) or '(não informado)'}",
                      f"episodio_url: {cfg.get('episodio_url') or '(sem URL: não escreva nenhuma URL)'}"]) + "\n"


def dossier(ctx: Ctx, cand: dict, stories: list[dict], compliance: dict | None = None) -> str:
    m, idx = cand["moment"], ctx.idx
    ks = [k for p in m["parts"] for k in part_indices(idx, p)] if m.get("parts") else list(range(*[idx.pos[m["u_start"]], idx.pos[m["u_end"]] + 1]))
    lo, hi = min(ks), max(ks)
    fichas = [episode_map._story_line(s) for s in stories if idx.pos[s["u_start"]] <= hi and idx.pos[s["u_end"]] >= lo]
    L = [f"## {cand['id']} | nota do espectador frio: {cand.get('nota')} | duração {m.get('dur', m['end'] - m['start']):.0f}s | categoria {m.get('category', '')}",
         f"hook falado: «{m['hook']}» | título de trabalho do finder: {m.get('title', '-')} | motivo: {m.get('reason', '')}",
         "ficha(s) da história:"] + [f"  {f}" for f in fichas or ["  (sem ficha)"]]
    L += [f"riscos já apontados (código e espectador frio): {[(r['code'], r['detail'][:90]) for r in cand.get('risks', [])] or 'nenhum'}",
          f"motivo da nota: {cand.get('motivo') or '-'}"]
    if compliance:
        erros = compliance.get("erros", [])
        avisos = compliance.get("avisos", [])
        if erros:
            L.append(f"compliance_check ERROS (não renderizar sem resolver): {[(e['code'], e['msg'][:90]) for e in erros]}")
        if avisos:
            L.append(f"compliance_check AVISOS: {[(a['code'], a['msg'][:90]) for a in avisos]}")
    L += ["ROTEIRO (ordem de reprodução):"] + [f"  {s}" for s in script_lines(idx, m)]
    return "\n".join(L)


def _validate(ids):
    def v(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("packages"), list):
            return "campo 'packages' ausente"
        got = {x.get("id") for x in d["packages"] if isinstance(x, dict)}
        miss = [i for i in ids if i not in got]
        return f"faltam pacotes para {miss}" if miss else None
    return v


def rank_key(c: dict, pk: dict) -> tuple:
    return (c.get("nota") is None, -(c.get("nota") or 0.0), -(c.get("retention") or {}).get("score", 0), len(c.get("code_risks", [])))


def run(ctx: Ctx) -> dict:
    import time
    from core import log as clog
    clog.step("iniciando creator")
    t0 = time.perf_counter()
    from factories.edit import recipe as R
    fitd = ctx.inputs["fit"]
    cands = fitd["candidates"]
    mp = ctx.inputs["episode_map"]
    recipe = R.load(RECIPE)
    
    # Carregar resultados do compliance_check
    compliance_data = ctx.inputs.get("compliance_check", {})
    compliance_by_id = {c["id"]: c for c in compliance_data.get("candidates", [])}
    
    if not cands:
        return {"schema": "creator/1", "provisional": fitd["provisional"], "packages": [], "drafts": [], "n_requisicao_ia": 0}
    ids = [c["id"] for c in cands]
    head = campaign_brief(ctx.c) + "\n" + episode_map.brief(mp) + "\n"
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def criar_um(cand: dict) -> tuple[str, dict | None]:
        """Uma requisição de creator para UM candidato (saída <= 3000 tokens via routing)."""
        u = head + "\n# Candidato\n\n" + dossier(ctx, cand, mp.get("stories") or [], compliance_by_id.get(cand["id"])) + "\n"
        try:
            p = prompt_store.load("creator")
            res = ctx.client.complete(model=ctx.ranked("creator")[0], prompt_id="creator", prompt_sha1=p.sha1,
                                      system=u, user="",
                                      params={"temperature": 0.6, "max_tokens": 3000, "reasoning": "off"},
                                      expect_json=True, validate=None, use_cache=True)
            return cand["id"], {"packages": [{"id": cand["id"], **res.data}]}
        except Exception as e:
            clog.warn(f"creator: falha no candidato {cand['id']}: {str(e)[:200]}")
            return cand["id"], None

    raw_by_id: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(criar_um, ctx, cand) for cand in cands]
        for fut in as_completed(futs):
            cid, pacote = fut.result()
            if pacote:
                for p in pacote["packages"]:
                    raw_by_id[p["id"]] = p
    n_req = len(raw_by_id)
    out, envs = [], {}
    for c in cands:
        env = Env(ctx, c["moment"], recipe, episode_map=mp)
        pk = clean_package(raw_by_id.get(c["id"], {}), env, evidence_for(ctx, env, mp))
        # Adicionar achados de compliance do momento
        comp = compliance_by_id.get(c["id"], {})
        pk["compliance_moment"] = {
            "erros": comp.get("erros", []),
            "avisos": comp.get("avisos", []),
            "tem_erro": comp.get("tem_erro", False),
        }
        out.append({"id": c["id"], "nota": c.get("nota"), "dur": c["moment"].get("dur"), **pk, "draft": None})
        envs[c["id"]] = env
    # rascunhos: os melhores com pacote completo e pré-voo SEM ERRO (tenta o próximo da fila quando um reprova)
    want, taken, drafts = int(ctx.params.get("drafts", 3)), set(), []
    byid = {c["id"]: c for c in cands}
    queue = sorted([p for p in out if p["completo"]], key=lambda p: rank_key(byid[p["id"]], p))
    for p in queue:
        if len(drafts) >= want:
            break
        cand = byid[p["id"]]
        env = Env(ctx, cand["moment"], recipe, full=True, episode_map=mp)
        pk = clean_package({"titles": p["titles"], "description": p["description"], "tags": p["tags"], "cta_question": p["cta_question"], "hook_text": p["hook_text"],
                            "caption_short": p.get("caption_short"), "youtube_description": p.get("youtube_description"), "keywords": p.get("keywords"), "hashtags": p.get("hashtags"),
                            "cards": p["cards"], "interludes": [{"type": i["type"].split("@")[0], "start_say": i["start"]["say"], "end_say": i["end"].get("say"), "dur_s": i["end"].get("dur_s"),
                                                                 "params": i["params"]} for i in p["interludes"]]}, env, evidence_for(ctx, env, mp))
        pk["titles"] = p["titles"] or pk["titles"]
        if not pk["completo"]:
            p["draft"] = {"estado": "reprovado_na_revalidacao", "descartes": pk["descartes"]}
            continue
        cid = segment_id(ctx.c, cand["moment"], taken, ctx.run_dir / "creator_ids.json", cand["id"])
        taken.add(cid)
        spec = draft_spec(ctx, cand, pk, env, cid)
        try:
            cr = parse_clip_ref(ctx.c.root, cid)
        except SystemExit as e:
            raise SystemExit(f"{cid}: {e}")
        clip_folder = clip_dir(ctx.c, cr.folder.name)
        from core.cliplayout import artifact
        spec_path = artifact(clip_folder, cid, "", "clip-ai-draft.json")
        write_json(spec_path, spec, indent=1)
        pf = preflight_cli(ctx.c, spec_path)
        pf["preflight_md"] = _rel(ctx, pf["preflight_md"])
        spec_rel = _rel(ctx, spec_path)
        ok = pf["rc"] == 0 and not pf["erros"]
        p["draft"] = {"estado": "passou_preflight" if ok else "reprovado_no_preflight", "segment_id": cid, "spec": spec_rel, "preflight": pf,
                      "revalidacao_descartes": pk["descartes"]}
        p["cards_final"], p["interludes_final"] = pk["cards"], pk["interludes"]
        if ok:
            drafts.append({"id": p["id"], "segment_id": cid, "spec": spec_rel, "preflight_md": pf["preflight_md"], "avisos": pf["avisos"]})
    dt = time.perf_counter() - t0
    clog.step(f"creator concluído: {len(cands)} candidatos, {len(queue)} pacotes completos, {len(drafts)} rascunhos OK")
    clog.metric("phase_duration_s", round(dt, 3), phase="creator", candidatos=len(cands), pacotes=len(queue), rascunhos=len(drafts))
    return {"schema": "creator/1", "provisional": fitd["provisional"], "model": "creator_paralelo_4w", "n_candidatos": len(cands), "n_pacotes_completos": len(queue),
            "n_rascunhos_ok": len(drafts), "n_requisicao_ia": n_req, "packages": out, "drafts": drafts}
