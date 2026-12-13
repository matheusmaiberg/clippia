"""Política determinística da campanha — o único port novo do caminho manual.

Hoje a política de uma campanha está espalhada em quatro leitores (`campaign_cfg`,
`compliance`, `evidence`, `post`), e três deles só são chamados pelo swarm — proibido
nesta campanha. Aqui ela vira UM objeto, lido de `campanha.json`, `REGRAS.md` e
`exclusoes.json`, com precedência explícita e sem LLM.

Este módulo é `core`: NÃO importa `factories` nem `cli` (guarda em test_arquitetura).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Protocol

from core import sources
from core.atomicio import read_json
from core.hashing import sha1_file
from core.settings import load as _settings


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
    checklist: tuple[str, ...] = ()        # vazio = nenhum item; sem checklist legado global
    falantes: tuple[str, ...] = ()         # rótulos na ordem das câmeras; vazio = legado/cameras.json
    fontes: tuple[tuple[str, str], ...] = ()   # (episódio, caminho relativo ao root da campanha)
    fontes_offset_s: tuple[tuple[str, float], ...] = ()
    fontes_sha1: tuple[str, ...] = field(default_factory=tuple)
    preroll_tts_max_s: float = 0.0       # 0 = proibido; exceção explícita no REGRAS.md, com teto absoluto de 5 s

    def fonte(self, episode: str) -> str:
        for ep, path in self.fontes:
            if ep == episode:
                return path
        return ""

    def offset(self, episode: str) -> float:
        for ep, valor in self.fontes_offset_s:
            if ep == episode:
                return valor
        return 0.0

    def bloqueia(self, start: float, end: float) -> bool:
        return any(start < b and end > a for a, b in self.exclusoes)


def resolve_t_min(explicit: float | None, policy) -> float:
    """`--t-min` explícito é soberano; sem ele vale `CampaignPolicy.t_min`; nunca legado 434."""
    if explicit is not None:
        return float(explicit)
    return float(getattr(policy, "t_min", 0.0) or 0.0)


class PolicyProvider(Protocol):
    def load(self, c) -> CampaignPolicy: ...


def preroll_tts_limit(regras_text: str) -> float:
    """Lê só a exceção explícita ``TTS de pré-roll permitido`` + duração máxima.

    Sem as duas declarações na mesma regra, TTS continua proibido. O teto de 5 s
    vale mesmo se um texto de campanha declarar uma exceção mais permissiva.
    """
    for line in (regras_text or "").splitlines():
        low = line.lower()
        if "tts de pré-roll permitido" not in low:
            continue
        m = re.search(r"duração máxima de\s*(\d+(?:[.,]\d+)?)\s*s\b", low)
        if m:
            return min(float(m.group(1).replace(",", ".")), 5.0)
    return 0.0


class FilePolicy:
    """Adapter filesystem: lê os três arquivos da campanha, se existirem."""

    def load(self, c) -> CampaignPolicy:
        nomes = _settings().naming.documentos
        cfg_p = c.config("campanha.json")
        regras_p = c.documento(nomes["regras"])
        exc_p = c.config("exclusoes.json")
        fontes_p = c.documento(nomes["fontes"])
        cfg = read_json(cfg_p) if cfg_p.exists() else {}
        regras = regras_p.read_text(encoding="utf-8-sig") if regras_p.exists() else ""
        exc = read_json(exc_p) if exc_p.exists() else {}
        ranges = tuple((float(r["start"]), float(r["end"])) for r in exc.get("ranges", []))
        mapa_fontes, mapa_offsets = sources.policy_fontes(c)
        fontes = tuple((k, v) for k, v in mapa_fontes.items())
        offsets = tuple((k, v) for k, v in mapa_offsets.items())
        hashes = tuple(sha1_file(p) for p in (cfg_p, regras_p, exc_p, fontes_p) if p.exists())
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
            fontes_offset_s=offsets,
            fontes_sha1=hashes,
            preroll_tts_max_s=preroll_tts_limit(regras),
        )
