"""Dataclasses for campaign tracking (schema tracking/1)."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from pathlib import Path


@dataclass
class GlobalConfig:
    """Front-matter global do tracking.md"""
    campanha: str
    influenciador: str
    criado_em: str  # ISO date
    atualizado_em: str  # ISO datetime
    versao: int = 1
    pasta_base: str = ""
    cortes_pasta: str = "cortes"
    fontes_pasta: str = "documentos/_fontes"
    rpm_defaults: dict[str, float] = field(default_factory=lambda: {
        "tiktok": 2.0, "instagram": 2.0, "youtube": 2.0, "x": 2.0, "facebook": 2.0
    })
    earnings_min: float = 20.0
    earnings_max: float = 500.0
    timezone_default: str = "America/Sao_Paulo"


@dataclass
class PlatformPost:
    """Uma linha da tabela de publicações"""
    plataforma: str  # tiktok, instagram, youtube, x, facebook
    status: str  # posted, scheduled, planned, draft (rascunho no Postiz, ainda não publicado)
    postiz_id: str = ""  # id do post no servidor Postiz (vínculo clip+plataforma -> Postiz; releaseURL vira url_post na publicação)
    url_post: str = ""
    datetime_post: str = ""  # ISO 8601 com offset: "2026-12-03T22:00-03:00"
    views: int = 0
    earnings: float = 0.0
    seq: int = 0  # 1 = primeiro post, 2+ = repost
    cloud_url: str = ""
    obs: str = ""


@dataclass
class ClipEntry:
    """Seção completa de um clipe C##"""
    clip_id: str  # C14
    titulo: str  # "Don't Steal My Egg (split-cards-a)"
    momento: str = ""  # m001 (run 2026-12-01_swarm)
    descricao: str = ""
    arquivos: dict[str, str] = field(default_factory=dict)  # MP4, MD, Fontes, Clip JSON
    publicacoes: list[PlatformPost] = field(default_factory=list)
    metricas_agregadas: dict[str, float] = field(default_factory=dict)  # Total Views, Total Earnings, etc.
    ultima_atualizacao: str = ""  # ISO datetime


@dataclass
class TrackingData:
    """Estrutura completa do tracking.md"""
    global_config: GlobalConfig
    clips: list[ClipEntry] = field(default_factory=list)