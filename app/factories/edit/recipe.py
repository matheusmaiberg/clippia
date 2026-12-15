"""Carrega receitas, aplica overrides do clip e resolve placeholders de caminho."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from core import yamlstrict as YS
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


# Chaves de overrides que são do SPEC, não da receita (não entram na receita resolvida).
SPEC_ONLY_OVERRIDES = {"tracking_sem_rosto_ok"}


def _strict_validate(data: dict, path: Path, partial: bool) -> None:
    from factories.edit import validar as V
    erros = [f for f in V.validate_recipe_strict(data, partial=partial) if f["nivel"] == "ERRO"]
    if erros:
        raise SystemExit(f"{path}: " + "; ".join(f["msg"] for f in erros))


def recipe_file(name: str) -> Path:
    """`recipe.yaml` (preferencial) ou `recipe.json` legado da receita `name`."""
    for fname in ("recipe.yaml", "recipe.json"):
        p = RECIPES_ROOT / name / fname
        if p.exists():
            return p
    raise SystemExit(f"receita '{name}' não encontrada em {RECIPES_ROOT}")


def _read(name: str) -> dict:
    path = recipe_file(name)
    try:
        data = YS.load_file(path)
    except YS.StrictYamlError as e:
        raise SystemExit(str(e)) from e
    if not isinstance(data, dict):
        raise SystemExit(f"{path}: $: receita precisa ser um objeto, veio {type(data).__name__}")
    _strict_validate(data, path, partial="extends" in data)
    return data


def recipe_names() -> list[str]:
    """Nomes de todas as receitas do repo (pasta com `recipe.yaml` ou `recipe.json` legado)."""
    names = set()
    for fname in ("recipe.yaml", "recipe.json"):
        for p in RECIPES_ROOT.rglob(fname):
            names.add(p.parent.relative_to(RECIPES_ROOT).as_posix())
    return sorted(names)


# Pilha visual declarada (PRD §7.1): ordem fixa de baixo para cima; `audio`/`encode` são
# cadeias separadas declaradas por último (não entram na pilha visual nem reordenam o áudio).
LAYER_ORDER = ["layout", "broll", "grade", "overlays", "texto", "marca", "audio", "encode"]


def derive_layers(r: dict) -> list[dict]:
    """Pilha declarada derivada dos blocos atuais da receita resolvida (pré-overrides do spec).

    Presença = bloco correspondente existe na receita; `params` espelha o bloco (enabled/tipo).
    É a única fonte da pilha: `layers` escrita à mão divergente disto é erro de validação.
    """
    out: list[dict] = [{"id": "layout", "params": {"type": (r.get("layout") or {}).get("type")}}]
    if isinstance(r.get("broll"), dict):
        out.append({"id": "broll", "params": {"enabled": bool(r["broll"].get("enabled"))}})
    if isinstance(r.get("color_grade"), dict):
        out.append({"id": "grade", "params": {"enabled": bool(r["color_grade"].get("enabled"))}})
    sources = []
    if (r.get("overlay") or {}).get("engine"):
        sources.append("overlay")
    if r.get("interludes"):
        sources.append("interludes")
    if (r.get("overlay_cards") or {}).get("enabled"):
        sources.append("overlay_cards")
    if (r.get("pop") or {}).get("enabled"):
        sources.append("pop")
    if sources:
        out.append({"id": "overlays", "params": {"sources": sources}})
    out.append({"id": "texto", "params": {"captions_enabled": bool((r.get("captions") or {}).get("enabled")),
                                           "hook_enabled": bool((r.get("hook") or {}).get("enabled"))}})
    if isinstance(r.get("watermark"), dict):
        out.append({"id": "marca", "params": {"file": bool(r["watermark"].get("file"))}})
    if isinstance(r.get("audio"), dict):
        out.append({"id": "audio", "params": {"loudnorm": "loudnorm" in r["audio"]}})
    if isinstance(r.get("encode"), dict):
        out.append({"id": "encode", "params": {"preset": r["encode"].get("preset"), "crf": r["encode"].get("crf")}})
    return out


def validate_layers(r: dict, name: str = "?") -> None:
    """`layers` (se declarada) precisa ser a pilha derivada dos blocos: ordem, duplicidade e
    presença/parâmetros divergentes = ERRO nomeado. Sem `layers`, vale a pilha default atual."""
    if "layers" not in r:
        return
    layers = r["layers"]
    ids = [c.get("id") if isinstance(c, dict) else None for c in layers] if isinstance(layers, list) else []
    if not isinstance(layers, list) or not layers or any(not isinstance(c, dict) for c in layers):
        raise SystemExit(f"receita '{name}': $.layers precisa ser lista não-vazia de camadas {{id, params}}")
    if len(ids) != len(set(ids)):
        raise SystemExit(f"receita '{name}': $.layers com camada duplicada: {ids}")
    desconhecidas = [i for i in ids if i not in LAYER_ORDER]
    if desconhecidas:
        raise SystemExit(f"receita '{name}': $.layers com camada desconhecida {desconhecidas} (válidas: {', '.join(LAYER_ORDER)})")
    if ids != sorted(ids, key=LAYER_ORDER.index):
        raise SystemExit(f"receita '{name}': $.layers fora de ordem (esperado {DERIVED_ORDER_HINT}): {ids}")
    esperado = derive_layers(r)
    if layers != esperado:
        raise SystemExit(
            f"receita '{name}': $.layers diverge dos blocos da receita "
            f"(declarado={layers} derivado dos blocos={esperado}); corrija a pilha ou o bloco espelhado")


DERIVED_ORDER_HINT = " < ".join(LAYER_ORDER)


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
    ov = {k: v for k, v in (overrides or {}).items() if k not in SPEC_ONLY_OVERRIDES}
    if ov:
        from factories.edit import validar as V
        erros = [f for f in V.validate_recipe_strict(ov, partial=True, path="$.overrides") if f["nivel"] == "ERRO"]
        if erros:
            raise SystemExit(f"receita '{name}': overrides inválidos: " + "; ".join(f["msg"] for f in erros))
    validate_layers(apply_presets(deep_merge(r, {})), name)   # pilha vs blocos, antes dos overrides do spec
    r = apply_presets(deep_merge(r, ov))
    _strict_validate(r, RECIPES_ROOT / name, partial=False)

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
