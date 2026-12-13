#!/usr/bin/env python3
"""Validate factory.json contracts (factory/1): schema real em app/factories/*/factory.json (chaves em PT, como o loader espera)."""
import json
import glob
import sys

errors = []
for f in sorted(glob.glob('app/factories/**/factory.json', recursive=True)):
    try:
        with open(f, encoding='utf-8') as fp:
            data = json.load(fp)
        required = ['schema', 'nome', 'camada', 'descricao', 'entradas', 'saidas', 'versao', 'comandos']
        for req in required:
            if req not in data:
                errors.append(f'{f}: missing required field {req}')
        if data.get('schema') != 'factory/1':
            errors.append(f"{f}: schema must be 'factory/1', got {data.get('schema')!r}")
        if 'versao' in data and not isinstance(data['versao'], str):
            errors.append(f'{f}: versao must be string')
        if 'comandos' in data and not isinstance(data['comandos'], list):
            errors.append(f'{f}: comandos must be list')
    except json.JSONDecodeError as e:
        errors.append(f'{f}: invalid JSON - {e}')
    except Exception as e:
        errors.append(f'{f}: {e}')

if errors:
    for e in errors:
        print(f'ERROR: {e}', file=sys.stderr)
    sys.exit(1)
print('All factory.json contracts valid (factory/1)')
