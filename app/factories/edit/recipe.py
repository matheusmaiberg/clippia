"""Carrega receitas, aplica overrides do clip e resolve placeholders de caminho."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from core.atomicio import read_json
from core.paths import ASSETS_ROOT, Campaign

RECIPES_ROOT = Path(__file__).parent / "recipes"
PRESETS_ROOT = Path(__file__).parent / "presets"
PRESET_KINDS = ("captions", "tracking")          # blocos da receita que aceitam `"preset": "<nome>"` (dados em presets/<bloco>.json)


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def apply_presets(recipe: dict) -> dict:
    """Expande `captions.preset` / `tracking.preset`: o preset é a base e o que a receita (ou os overrides do clipe) escreve por cima vence.
    Preset desconhecido é erro com a lista dos que existem."""
    for kind in PRESET_KINDS:
        blk = recipe.get(kind)
        name = blk.get("preset") if isinstance(blk, dict) else None
        if not name:
            continue
        f = PRESETS_ROOT / f"{kind}.json"
        presets = read_json(f) if f.exists() else {}
        if name not in presets:
            raise SystemExit(f"preset de {kind} '{name}' não existe; disponíveis: {', '.join(sorted(presets)) or 'nenhum'}")
        base = {k: v for k, v in presets[name].items() if k != "descricao"}
        recipe[kind] = deep_merge(base, {k: v for k, v in blk.items() if k != "preset"})
        recipe[kind]["preset"] = name
    return recipe


def _read(name: str) -> dict:
    path = RECIPES_ROOT / name / "recipe.json"
    if not path.exists():
        raise SystemExit(f"receita '{name}' não encontrada em {RECIPES_ROOT}")
    return read_json(path)


def _drop(d: dict, dotted: str) -> None:
    node = d
    *head, last = dotted.split(".")
    for k in head:
        node = node.get(k)
        if not isinstance(node, dict):
            return
    node.pop(last, None)


def load(name: str, overrides: dict[str, Any] | None = None) -> dict:
    """Receita resolvida. Regra de herança (uma só): variante = mãe + o que a variante declara (dicionário mescla, lista substitui);
    `remove` lista chaves (com ponto) que a variante tira da mãe. Só 1 nível: `podcasts/<raiz>/<variante>` estende `podcasts/<raiz>`.
    Aceita o nome antigo (`naming.canonical`). `name` é sempre o caminho da pasta."""
    from core.naming import canonical
    name = canonical(name)
    r = _read(name)
    parent, remove = r.pop("extends", None), r.pop("remove", [])
    if parent:
        parent = canonical(parent)
        if name.count("/") != 2 or parent != name.rsplit("/", 1)[0]:
            raise SystemExit(f"receita '{name}': `extends` só vale numa variante (podcasts/<raiz>/<variante>) e aponta para a raiz dela, não '{parent}'")
        base = _read(parent)
        if "extends" in base:
            raise SystemExit(f"receita '{parent}' é raiz e não pode ter `extends`")
        for k in remove:
            _drop(base, k)
        r = deep_merge(base, r)
    r["name"] = name
    r = apply_presets(deep_merge(r, overrides or {}))

    # --- D14: overlay duplo = ERRO imediato no recipe.load (sem junção) ---
    overlay = r.get("overlay") or {}
    engine = overlay.get("engine") if isinstance(overlay, dict) else None
    interludes = r.get("interludes")
    if engine and interludes:
        raise SystemExit(
            "fx_overlay_duplo: a receita declara overlay.engine e interludes juntos. "
            "Escolha apenas uma fonte de overlay por clipe (D14)."
        )
    return r


def identity_dir(c: Campaign) -> Path:
    """Logo e marca d'água da marca. Ordem: <campanha>/identidade, <marca>/identidade (pasta da marca, acima de campanhas/), <campanha>/Images (legado)."""
    for d in (c.root / "identidade", c.root.parents[1] / "identidade"):
        if d.is_dir():
            return d
    return c.root / "Images"


def resolve_path(p: str, c: Campaign) -> Path:
    return Path(p.replace("{assets}", str(ASSETS_ROOT)).replace("{identity}", str(identity_dir(c))))
