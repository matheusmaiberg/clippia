#!/usr/bin/env python3
"""Validate settings YAML schemas (settings/1)"""
import yaml
import sys
import os

errors = []
settings_files = ['settings/paths.yaml', 'settings/naming.yaml', 'settings/campaigns.yaml']
for f in settings_files:
    if not os.path.exists(f):
        errors.append(f'{f}: not found')
        continue
    try:
        with open(f) as fp:
            data = yaml.safe_load(fp)
        if data is None:
            errors.append(f'{f}: empty or invalid YAML')
    except yaml.YAMLError as e:
        errors.append(f'{f}: invalid YAML - {e}')

if os.path.exists('settings/paths.yaml'):
    with open('settings/paths.yaml') as fp:
        paths = yaml.safe_load(fp)
    required_keys = ['roots', 'folders']
    for k in required_keys:
        if k not in paths:
            errors.append(f'paths.yaml: missing required key {k}')

if os.path.exists('settings/naming.yaml'):
    with open('settings/naming.yaml') as fp:
        naming = yaml.safe_load(fp)
    required_keys = ['clip', 'recipe', 'version', 'source', 'document']
    for k in required_keys:
        if k not in naming:
            errors.append(f'naming.yaml: missing required key {k}')

if os.path.exists('settings/campaigns.yaml'):
    with open('settings/campaigns.yaml') as fp:
        campaigns = yaml.safe_load(fp)
    if not isinstance(campaigns, dict):
        errors.append('campaigns.yaml: root must be a mapping')

if errors:
    for e in errors:
        print(f'ERROR: {e}', file=sys.stderr)
    sys.exit(1)
print('All settings YAML schemas valid (settings/1)')