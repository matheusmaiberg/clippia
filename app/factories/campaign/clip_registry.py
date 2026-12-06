"""Registry de clipes: varre cortes/C##/ para comando missing."""
from __future__ import annotations
from pathlib import Path
from core.paths import Campaign


def scan_cortes(c: Campaign) -> list[str]:
    """Retorna lista de C## (ex: ['C01', 'C02', 'C14']) ordenada numericamente."""
    if not c.cortes.exists():
        return []
    clips = []
    for d in c.cortes.iterdir():
        if d.is_dir() and d.name.startswith('C') and d.name[1:].isdigit():
            clips.append(d.name)
    clips.sort(key=lambda x: int(x[1:]))
    return clips


def clip_exists(c: Campaign, clip_id: str) -> bool:
    return (c.cortes / clip_id).is_dir()