"""Política determinística da campanha — o único port novo do caminho manual.

Hoje a política de uma campanha está espalhada em quatro leitores (`campaign_cfg`,
`compliance`, `evidence`, `post`), e três deles só são chamados pelo swarm — proibido
nesta campanha. Aqui ela vira UM objeto, lido de `campanha.json`, `REGRAS.md` e
`exclusoes.json`, com precedência explícita e sem LLM.

Este módulo é `core`: NÃO importa `factories` nem `cli` (guarda em test_arquitetura).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from core.atomicio import read_json
from core.hashing import sha1_file


@dataclass(frozen=True)
class CampaignPolicy:
    """Dados da campanha. Defaults preservam o comportamento legado das campanhas antigas."""

    name: str = ""
    t_min: float = 0.0
    hashtags_base: tuple[str, ...] = ()
    marcas_bloqueadas: tuple[str, ...] = ()
    regras_text: str = ""
    exclusoes: tuple[tuple[float, float], ...] = ()
    marca_dagua: str = "arquivo"          # "arquivo" (legado) | "nenhuma" (campanha sem logo)
    checklist: tuple[str, ...] = ()        # vazio = checklist legado do post.py
    falantes: tuple[str, ...] = ()         # rótulos na ordem das câmeras; vazio = legado/cameras.json
    fontes: tuple[tuple[str, str], ...] = ()   # (episódio, caminho relativo ao root da campanha)
    fontes_sha1: tuple[str, ...] = field(default_factory=tuple)

    def fonte(self, episode: str) -> str:
        for ep, path in self.fontes:
            if ep == episode:
                return path
        return ""

    def bloqueia(self, start: float, end: float) -> bool:
        return any(start < b and end > a for a, b in self.exclusoes)


class PolicyProvider(Protocol):
    def load(self, c) -> CampaignPolicy: ...


class FilePolicy:
    """Adapter filesystem: lê os três arquivos da campanha, se existirem."""

    def load(self, c) -> CampaignPolicy:
        cfg_p = c.root / "campanha.json"
        regras_p = c.root / "REGRAS.md"
        exc_p = c.root / "exclusoes.json"
        cfg = read_json(cfg_p) if cfg_p.exists() else {}
        regras = regras_p.read_text(encoding="utf-8-sig") if regras_p.exists() else ""
        exc = read_json(exc_p) if exc_p.exists() else {}
        ranges = tuple((float(r["start"]), float(r["end"])) for r in exc.get("ranges", []))
        fontes = tuple((str(k), str(v)) for k, v in (cfg.get("fontes") or {}).items())
        hashes = tuple(sha1_file(p) for p in (cfg_p, regras_p, exc_p) if p.exists())
        return CampaignPolicy(
            name=c.name,
            t_min=float(cfg.get("t_min", 0.0) or 0.0),
            hashtags_base=tuple(t.strip().lstrip("#") for t in (cfg.get("hashtags_base") or []) if str(t).strip()),
            marcas_bloqueadas=tuple(str(b) for b in (cfg.get("marcas_bloqueadas") or [])),
            regras_text=regras,
            exclusoes=ranges,
            marca_dagua=str(cfg.get("marca_dagua") or "arquivo"),
            checklist=tuple(str(x) for x in (cfg.get("checklist") or [])),
            falantes=tuple(str(x).upper() for x in (cfg.get("falantes") or [])),
            fontes=fontes,
            fontes_sha1=hashes,
        )
