"""Guardas de regra da campanha para TEXTO e compliance geral.

Módulo `core`: NÃO importa `factories` nem `cli`.
"""
from __future__ import annotations

import re
from pathlib import Path

from core.atomicio import read_json
from core.paths import PROJECT_ROOT

AI_TERMS = re.compile(r"\b(?:AI|A\.I\.|IA)\b|\b(?:generated|artificial|chatgpt|claude|gpt)\b", re.I)
AI_UPPER = re.compile(r"\b(?:AI|A\.I\.|IA)\b")
JAPANESE = re.compile(r"[぀-ヿ一-鿿]")
EMOJI = "\U0001F300-\U0001FAFF☀-➿️‍"
CAPTION_OK = re.compile(rf"[\x20-\x7e{EMOJI}]*")
BRANDS_FILE = PROJECT_ROOT / "docs" / "planejamento" / "03_estilo" / "marcas_bloqueadas.json"


def load_brands(path: Path = BRANDS_FILE, campaign=None) -> list[str]:
    """Marcas proibidas na tela: lista global do projeto + `marcas_bloqueadas` da campanha (`CampaignPolicy`)."""
    out = list(read_json(path)["marcas"]) if path.exists() else []
    if campaign is not None:
        from core.policy import FilePolicy
        out += [b for b in FilePolicy().load(campaign).marcas_bloqueadas if b not in out]
    return out


def has_ai_term(txt: str) -> bool:
    """'AI'/'IA' só em maiúsculas (evita falso positivo com 'ai' de outras palavras); demais termos sem distinguir caixa."""
    return bool(AI_UPPER.search(txt) or re.search(r"\b(?:generated|artificial|chatgpt|claude|gpt)\b", txt, re.I))


def text_findings(fields: dict[str, str], screen: set[str], brands: list[str] | None = None) -> list[dict]:
    """fields = {nome_do_campo: texto}; screen = nomes dos campos que aparecem NA TELA (valem para marca)."""
    brands = load_brands() if brands is None else brands
    rx = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in brands) + r")\b", re.I) if brands else None
    out = []
    for name, txt in fields.items():
        if not txt:
            continue
        if has_ai_term(txt):
            out.append({"nivel": "ERRO", "codigo": "menciona_ia", "t": 0.0, "msg": f"{name}: «{txt[:60]}» cita IA/'generated' (regra 11)"})
        if JAPANESE.search(txt):
            out.append({"nivel": "ERRO", "codigo": "japones", "t": 0.0, "msg": f"{name}: «{txt[:60]}» tem japonês (tudo em inglês)"})
        if name in screen and rx and rx.search(txt):
            out.append({"nivel": "ERRO", "codigo": "marca_no_texto", "t": 0.0, "msg": f"{name}: marca «{rx.search(txt).group(0)}» escrita na tela (regra 12); pode ser falada, não escrita"})
    return out


CTA_BAD = re.compile(r"\b(?:comment|send you|dm me|follow|like and|giveaway|subscribe|link in)\b", re.I)


def cta_errors(q: str) -> list[str]:
    """Pergunta de comentário do post (cta_question): inglês, termina em '?', <= 90 caracteres, sem pedido de ação (comment X, follow, like...)."""
    errs = []
    if not q.strip().endswith("?"):
        errs.append("cta_question não termina com '?'")
    if len(q) > 90:
        errs.append(f"cta_question com {len(q)} > 90 caracteres")
    if CTA_BAD.search(q):
        errs.append("cta_question pede ação (comment/follow/like...): use pergunta de opinião")
    if not re.fullmatch(r"[\x20-\x7e’“”]+", q.strip() or " "):
        errs.append("cta_question precisa ser ASCII (inglês)")
    return errs


def english_findings(name: str, txt: str) -> list[dict]:
    """Texto de post em inglês simples: CJK = ERRO `japones`; letra não ASCII fora de emoji = AVISO `nao_ingles`.
    Formato do achado: {"nivel", "codigo", "caminho", "msg"} (`caminho` = `name`)."""
    out = []
    if JAPANESE.search(txt):
        out.append({"nivel": "ERRO", "codigo": "japones", "caminho": name, "msg": f"{name}: «{txt[:60]}» tem japonês (tudo em inglês)"})
    fora = [ch for ch in txt if ord(ch) > 127 and ch.isalpha() and not JAPANESE.match(ch) and not re.fullmatch(f"[{EMOJI}]", ch)]
    if fora:
        out.append({"nivel": "AVISO", "codigo": "nao_ingles", "caminho": name,
                    "msg": f"{name}: letra fora de ASCII ({''.join(dict.fromkeys(fora))[:10]!r}); o post sai em inglês"})
    return out
