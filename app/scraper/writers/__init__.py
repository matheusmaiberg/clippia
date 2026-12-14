"""Writers de projeção do scraper: mesclas cirúrgicas + markdown derivado (F3)."""

from .campanha_json import HashtagMergeResult, merge_hashtags
from .fontes import FontesMergeResult, merge_fontes
from .regras_md import (
    ProjectionsResult,
    render_campanha_md,
    render_regras_md,
    write_projections,
)
from .windows_folder import (
    CoverValidation,
    WindowsFolderError,
    WindowsFolderResult,
    validate_cover,
    write_windows_folder,
)

__all__ = [
    "CoverValidation",
    "FontesMergeResult",
    "HashtagMergeResult",
    "ProjectionsResult",
    "WindowsFolderError",
    "WindowsFolderResult",
    "merge_fontes",
    "merge_hashtags",
    "render_campanha_md",
    "render_regras_md",
    "validate_cover",
    "write_projections",
    "write_windows_folder",
]
