#!/usr/bin/env python3
"""Validate factory.json contracts (factory/1)"""
import json
import glob
import sys

errors = []
for f in glob.glob('app/factories/**/factory.json', recursive=True):
    try:
        with open(f) as fp:
            data = json.load(fp)
        required = ['name', 'version', 'cli', 'description']
        for req in required:
            if req not in data:
                errors.append(f'{f}: missing required field {req}')
        if 'version' in data and not isinstance(data['version'], str):
            errors.append(f'{f}: version must be string')
    except json.JSONDecodeError as e:
        errors.append(f'{f}: invalid JSON - {e}')
    except Exception as e:
        errors.append(f'{f}: {e}')

if errors:
    for e in errors:
        print(f'ERROR: {e}', file=sys.stderr)
    sys.exit(1)
print('All factory.json contracts valid (factory/1)')