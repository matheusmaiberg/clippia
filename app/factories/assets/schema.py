"""Alias de `core.asset_schema` (o schema mora no core para o core poder normalizar sem importar factories).

Ver `core/asset_schema.py` para o schema v2 em inglês e os aliases v1 (português).
"""
from core.asset_schema import *  # noqa: F401,F403
from core.asset_schema import (  # noqa: F401
    ASSETS, COLOR, DOMAINS, ENERGY, EPISODE_ASSETS, FRAMING, IMAGE_META, LICENSE, SCENE, SCHEMA_ASSET,
    SCHEMA_CATALOG_INDEX, TYPE, VIDEO_META,
    normalize_asset, normalize_catalog_index, normalize_episode_manifest, normalize_image_meta, normalize_item,
    normalize_video_meta, normalize_visual, read_by_valido, type_of,
)
