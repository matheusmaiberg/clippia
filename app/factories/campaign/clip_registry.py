"""Registry de clipes: varre cortes/ para comando missing."""
from __future__ import annotations
from pathlib import Path
from core.paths import Campaign
from core.cliplayout import scan_clips, parse_clip_ref


def scan_cortes(c: Campaign) -> list[str]:
    """Retorna lista de C## (ex: ['C01', 'C02', 'C14']) ordenada numericamente."""
    return [f"C{cr.number:02d}" for cr in scan_clips(c.root)]


def clip_exists(c: Campaign, clip_id: str) -> bool:
    try:
        cr = parse_clip_ref(c.root, clip_id)
        return cr.folder.is_dir()
    except SystemExit:
        return False