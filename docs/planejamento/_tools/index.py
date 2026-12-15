#!/usr/bin/env python3
"""
ICM Index Generator — indexa arquivos por papel ICM (Contract/Factory/Product/Dead)
Uso: python index.py [--root PATH] [--json]
"""
import argparse
import json
import re
import sys
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).parent.parent

# Padrões de front-matter ICM
ROLE_RE = re.compile(r'^role:\s*(\w+)', re.MULTILINE)
SCHEMA_RE = re.compile(r'^schema:\s*([\w/]+)', re.MULTILINE)
VERSION_RE = re.compile(r'^version:\s*(\d+)', re.MULTILINE)

# Mapeamento de pasta -> papel esperado (fallback se sem front-matter)
FOLDER_ROLE_MAP = {
    "00_contexto": "Contract",
    "01_extracao": "Contract",
    "02_exportacao": "Contract",
    "03_estilo": "Factory",
    "04_edicao": "Contract",
    "05_interludios": "Factory",
    "06_swarm": "Factory",
    "07_avancado": "Contract",
    "08_ferramentas": "Factory",
    "09_branches": "Contract",
    "10_workflow": "Contract",
    "arquitetura": "Contract",
    "_archive": "Dead",
    "_tools": "Catalog",
    "_inventory": "Catalog",
}

def detect_role(filepath: Path) -> str:
    """Detecta papel ICM via front-matter ou pasta"""
    try:
        content = filepath.read_text(encoding="utf-8")
        # Procurar front-matter YAML no topo
        if content.startswith("---"):
            end = content.find("\n---", 3)
            if end > 0:
                fm = content[3:end]
                role_match = ROLE_RE.search(fm)
                if role_match:
                    return role_match.group(1).capitalize()
    except Exception:
        pass
    # Fallback: pasta
    for folder, role in FOLDER_ROLE_MAP.items():
        if folder in filepath.parts:
            return role
    return "Unknown"

def scan(root: Path):
    index = defaultdict(lambda: defaultdict(list))  # role -> folder -> files
    counts = defaultdict(int)
    
    for md_file in root.rglob("*.md"):
        if md_file.name in ("CONTEXT.md", "AGENTS.md"):
            continue  # pular índices
        rel = md_file.relative_to(root)
        role = detect_role(md_file)
        folder = rel.parts[0] if rel.parts else "root"
        index[role][folder].append(str(rel))
        counts[role] += 1
    
    return index, counts

def print_index(index, counts, as_json=False):
    if as_json:
        print(json.dumps({"index": dict(index), "counts": dict(counts)}, indent=2, ensure_ascii=False))
        return
    
    print("=== ICM Index by Role ===")
    for role in ["Contract", "Factory", "Product", "Dead", "Catalog", "Unknown"]:
        if role not in index:
            continue
        print(f"\n{role} ({counts[role]}):")
        for folder in sorted(index[role].keys()):
            files = index[role][folder]
            print(f"  {folder}/ ({len(files)}):")
            for f in sorted(files):
                print(f"    - {f}")
    
    print(f"\n=== Totals ===")
    for role in ["Contract", "Factory", "Product", "Dead", "Catalog", "Unknown"]:
        if role in counts:
            print(f"  {role}: {counts[role]}")

def main():
    parser = argparse.ArgumentParser(description="ICM Index Generator")
    parser.add_argument("--root", type=Path, default=ROOT, help="Root directory")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()
    
    index, counts = scan(args.root)
    print_index(index, counts, args.json)

if __name__ == "__main__":
    main()