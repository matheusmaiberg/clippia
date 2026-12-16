#!/usr/bin/env python3
"""Validate recipe schemas (recipe/1, recipe.json legado ou recipe.yaml) pelo caminho real: recipe.load (merge de extends) + validar.validate_recipe.

Receitas-filhas no disco são parciais por desenho (extends a mãe); validar o arquivo cru exigiria
campos que só existem depois do merge. Antes este script exigia engine/stages no topo, que o
contrato recipe/1 nunca teve.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'app'))

from factories.edit import recipe as recipe_mod  # noqa: E402
from factories.edit import validar  # noqa: E402

errors = []
root = recipe_mod.RECIPES_ROOT
names = sorted({p.parent.relative_to(root).as_posix()
                for pat in ('**/recipe.json', '**/recipe.yaml')
                for p in root.glob(pat)})
if not names:
    errors.append(f'{root}: no recipe.json/recipe.yaml found')
for name in names:
    try:
        merged = recipe_mod.load(name)
    except SystemExit as e:
        errors.append(f'{name}: {e}')
        continue
    except Exception as e:
        errors.append(f'{name}: {e}')
        continue
    for f in validar.validate_recipe(merged):
        if f.get('nivel') == 'ERRO':
            errors.append(f"{name}: {f.get('msg', f)}")

if errors:
    for e in errors:
        print(f'ERROR: {e}', file=sys.stderr)
    sys.exit(1)
print(f'All recipe schemas valid (recipe/1): {len(names)} receitas')
