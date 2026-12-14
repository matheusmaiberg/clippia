"""Writers de projeção do scraper: mesclas cirúrgicas + markdown derivado (F3)."""

from .campanha_json import HashtagMergeResult, merge_hashtags
from .fontes import FontesMergeResult, merge_fontes
from .regras_md import (
    ProjectionsResult,
    render_campanha_md,
    render_regras_md,
    write_projections,
)

__all__ = [
    "FontesMergeResult",
    "HashtagMergeResult",
    "ProjectionsResult",
    "merge_fontes",
    "merge_hashtags",
    "render_campanha_md",
    "render_regras_md",
    "write_projections",
]
