#!/usr/bin/env python3
"""Validate recipe.json schemas (recipe/1)"""
import json
import glob
import sys

errors = []
for f in glob.glob('app/factories/edit/recipes/**/recipe.json', recursive=True):
    try:
        with open(f) as fp:
            data = json.load(fp)
        required = ['name', 'version', 'engine', 'stages']
        for req in required:
            if req not in data:
                errors.append(f'{f}: missing required field {req}')
        valid_engines = ['ffmpeg-skill', 'remocn', 'hyperframes', 'internal']
        if 'engine' in data:
            if isinstance(data['engine'], str):
                if data['engine'] not in valid_engines:
                    errors.append(f'{f}: invalid engine {data["engine"]}')
            elif isinstance(data['engine'], dict):
                for stage, eng in data['engine'].items():
                    if eng not in valid_engines:
                        errors.append(f'{f}: stage {stage} invalid engine {eng}')
            else:
                errors.append(f'{f}: engine must be string or dict')
    except json.JSONDecodeError as e:
        errors.append(f'{f}: invalid JSON - {e}')
    except Exception as e:
        errors.append(f'{f}: {e}')

if errors:
    for e in errors:
        print(f'ERROR: {e}', file=sys.stderr)
    sys.exit(1)
print('All recipe.json schemas valid (recipe/1)')