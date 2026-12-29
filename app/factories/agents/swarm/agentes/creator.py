"""Validadores do pacote de postagem (reaproveitados por `postpack.py`/`swarm post`; a fase `creator` do grafo saiu na F8).
O CÓDIGO valida e descarta o que reprovar (nada da IA chega a um clip.json sem passar aqui): títulos (<= 100, sem marca/IA/japonês, aspas só com fala LITERAL do clipe),
descrição, tags (+ `CampaignPolicy.hashtags_base`), cta_question (compliance.cta_errors), texto de gancho (<= 2 linhas de 24, A-Z).
A IA devolve frases, nunca segundos. SEO: validação em agentes/seo.py.
"""
from __future__ import annotations

import re

from core import compliance


VERSION = "5"
PROMPTS = ["creator"]


TITLE_MAX, HOOK_LINE_MAX = 100, 24
QUOTE_RX = re.compile(r"[“\"]([^”\"]{2,})[”\"]")
HOOK_OK = re.compile(r"[A-Z0-9 .,'!?&:$%-]+")


# ---------------------------------------------------------------- ambiente de validação (tempo do clipe final)



_CAMPAIGN = None          # campanha em validação (definida em clean_package): marcas e hashtags são POR campanha


def _base_tags() -> list[str]:
    """Hashtags fixas da `CampaignPolicy` da campanha; sem `DoubleCoverage` global."""
    from core import campaign_cfg
    return list(campaign_cfg.load(_CAMPAIGN)["hashtags_base"]) if _CAMPAIGN is not None else []


def _screen_bad(txt: str, name: str = "campo") -> list[str]:
    return [f["msg"] for f in compliance.text_findings({name: txt}, {name}, compliance.load_brands(campaign=_CAMPAIGN))]


def clean_titles(raw, env) -> tuple[list[str], list[dict]]:
    from factories.edit.api import cards as cards_mod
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








