#!/usr/bin/env python3
"""Validate settings YAML schemas delegando ao loader real (core/settings.py).

O loader é a fonte única do contrato (paths/naming/campaigns): se ele rejeita, o CI rejeita.
Antes este script exigia chaves inventadas (folders/clip/recipe/...) que nunca existiram nos YAMLs.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'app'))

errors = []
for f in ['settings/paths.yaml', 'settings/naming.yaml', 'settings/campaigns.yaml']:
    if not os.path.exists(f):
        errors.append(f'{f}: not found')

if not errors:
    try:
        from core.settings import load
        load()
    except SystemExit as e:
        errors.append(str(e))
    except Exception as e:
        errors.append(f'settings: {e}')

if errors:
    for e in errors:
        print(f'ERROR: {e}', file=sys.stderr)
    sys.exit(1)
print('All settings YAML schemas valid (settings/1)')
