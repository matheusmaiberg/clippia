#!/usr/bin/env python3
"""
ICM Links Validator — valida links internos Markdown em docs/planejamento/
Uso: python links.py [--graph] [--root PATH]
"""
import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).parent.parent

MD_LINK_RE = re.compile(r'\[([^\]]+)\]\(([^)]+)\)')

def find_md_files(root: Path):
    return list(root.rglob("*.md"))

def resolve_link(base: Path, link: str, root: Path) -> Path | None:
    """Resolve link relativo a arquivo .md"""
    if link.startswith(("http://", "https://", "mailto:", "file://")):
        return None  # externo, pular
    if link.startswith("#"):
        return None  # anchor interno, pular
    # Skip Windows absolute paths (C:\...) and Unix absolute paths (/...)
    if re.match(r'^[A-Za-z]:[\\/]', link) or link.startswith('/'):
        return None
    # Remover anchor
    link_path = link.split("#")[0]
    if not link_path:
        return base  # link só com anchor
    # Resolver relativo ao diretório do arquivo base
    target = (base.parent / link_path).resolve()
    # Verificar se está dentro do root
    try:
        target.relative_to(root)
    except ValueError:
        return None  # fora do root
    return target

def check_links(root: Path, graph_mode: bool = False):
    broken = []
    all_links = []
    
    for md_file in find_md_files(root):
        content = md_file.read_text(encoding="utf-8")
        for match in MD_LINK_RE.finditer(content):
            label, link = match.groups()
            target = resolve_link(md_file, link, root)
            all_links.append((md_file, label, link, target))
            
            if target is not None and not target.exists():
                broken.append((md_file, label, link, target))
    
    if graph_mode:
        # Modo grafo: imprimir adjacência para viz.py
        nodes = set()
        edges = []
        for src, label, link, target in all_links:
            src_rel = src.relative_to(root)
            nodes.add(str(src_rel))
            if target and target.exists():
                try:
                    tgt_rel = target.relative_to(root)
                    nodes.add(str(tgt_rel))
                    edges.append((str(src_rel), str(tgt_rel), label))
                except ValueError:
                    pass  # fora do root
        print(f"NODES:{len(nodes)}")
        for n in sorted(nodes):
            print(f"  {n}")
        print(f"EDGES:{len(edges)}")
        for src, tgt, lbl in edges:
            print(f"  {src} -> {tgt} [{lbl}]")
    
    if broken:
        print("BROKEN LINKS:", file=sys.stderr)
        for src, label, link, target in broken:
            print(f"  {src.relative_to(root)}: [{label}]({link}) -> {target.relative_to(root) if target else 'external'}", file=sys.stderr)
        return 1
    
    if not graph_mode:
        print(f"OK: {len(all_links)} links checked, 0 broken")
    return 0

def main():
    parser = argparse.ArgumentParser(description="ICM Links Validator")
    parser.add_argument("--graph", action="store_true", help="Output graph format for viz.py")
    parser.add_argument("--root", type=Path, default=ROOT, help="Root directory to scan")
    args = parser.parse_args()
    
    sys.exit(check_links(args.root, args.graph))

if __name__ == "__main__":
    main()