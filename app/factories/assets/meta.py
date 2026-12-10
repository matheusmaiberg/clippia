"""Manifesto visual de cada imagem: `<arquivo>.meta.json` ao lado do arquivo (fica junto dele no futuro S3).

Bloco `visual` (preenchido DEPOIS de ler a imagem; uma vez por imagem, então a seleção futura não precisa olhar o arquivo):
  acao        o que está acontecendo, em pt-BR (1 frase)
  tags        palavras-chave em inglês (a transcrição é em inglês): knockout, victory, portrait, training, belts, celebration...
  cena        ringue | estudio | retrato | bastidor | treino | social
  enquadramento  rosto | meio-corpo | corpo-inteiro | grupo
  pessoas     LISTA de nomes de quem aparece e é identificável (a busca usa o nome; quantidade = len); [] se ninguém identificável
  foco        {x, y} (0..1) centro do assunto principal: usado no recorte 'cover' das telas divididas
  logos       marcas/logos visíveis (lista vazia = nenhum). Alimenta `contem_logo` do manifesto geral
  textos      texto legível na imagem
  energia     alta | media | baixa
  tom         lista livre: triunfo, intenso, descontraido, sério...
  cor         colorida | p&b
  sensivel    nota de risco para a campanha (imagem negativa, relação pessoal...) ou ""
  lido_por    quem/quando descreveu
`find` ranqueia por palavras-chave de forma determinística (sem LLM) e só devolve imagens liberadas pelo manifesto geral.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core.atomicio import read_json, write_json

REQUIRED = ("acao", "tags", "cena", "enquadramento", "pessoas", "foco", "logos", "textos", "energia", "tom", "cor", "sensivel", "lido_por")
CENAS = ("ringue", "estudio", "retrato", "bastidor", "treino", "social")


def sidecar(img: Path) -> Path:
    return Path(str(img) + ".meta.json")


def load(img: Path) -> dict | None:
    s = sidecar(img)
    return read_json(s) if s.exists() else None


def save(img: Path, meta: dict) -> None:
    write_json(sidecar(img), meta, indent=1)


def validate_visual(v: dict[str, Any]) -> list[str]:
    errs = [f"campo ausente: {k}" for k in REQUIRED if k not in v]
    if errs:
        return errs
    if v["cena"] not in CENAS:
        errs.append(f"cena inválida: {v['cena']}")
    if not isinstance(v["logos"], list) or not isinstance(v["tags"], list) or not v["tags"]:
        errs.append("logos/tags devem ser listas (tags não vazia)")
    if not (0 <= v["foco"].get("x", -1) <= 1 and 0 <= v["foco"].get("y", -1) <= 1):
        errs.append("foco x,y fora de 0..1")
    return errs


def terms(q: str) -> list[str]:
    return [t for t in re.split(r"[\s,]+", q.lower()) if t]


def score(meta: dict, query: list[str]) -> float:
    v = meta.get("visual") or {}
    tags = {t.lower() for t in v.get("tags", [])}
    text = " ".join([v.get("acao", ""), v.get("cena", ""), v.get("enquadramento", ""), v.get("cor", ""), " ".join(v.get("tom", []))]).lower()
    s = 0.0
    for t in query:
        s += 2.0 if t in tags else 0.0
        s += 1.0 if t in text else 0.0
    return s


def find(root: Path, itens: dict[str, dict], query: list[str], folder: str = "", exclude: set[str] | None = None,
         allow_blocked: bool = False, allow_sensitive: bool = False, limit: int = 10) -> list[tuple[float, str, dict]]:
    """-> [(score, caminho_relativo, meta)] das imagens com visual preenchido e liberadas, melhores primeiro."""
    from .manifest import usable
    out = []
    for it in itens.values():
        rel = it["path"]
        if it["tipo"] != "imagens" or (folder and not rel.startswith(folder.rstrip("/") + "/")) or rel in (exclude or set()):
            continue
        if "/recortes/" in rel:
            continue
        if not allow_blocked and usable(it):
            continue
        meta = load(root / rel)
        if not meta or not meta.get("visual"):
            continue
        if meta["visual"].get("sensivel") and not allow_sensitive:
            continue                                   # risco de imagem negativa/relação pessoal: só com pedido explícito
        out.append((score(meta, query), rel, meta))
    out.sort(key=lambda x: (-x[0], x[1]))
    return out[:limit]


def pending(root: Path, itens: dict[str, dict]) -> list[str]:
    """Imagens sem manifesto visual (ou com ele inválido)."""
    out = []
    for it in itens.values():
        if it["tipo"] != "imagens" or it.get("ausente") or "/recortes/" in it["path"]:
            continue
        m = load(root / it["path"])
        if not m or not m.get("visual") or validate_visual(m["visual"]):
            out.append(it["path"])
    return sorted(out)
