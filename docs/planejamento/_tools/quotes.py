#!/usr/bin/env python3
"""
ICM Quotes Extractor — extrai citações para cross-ref entre documentos
Uso: python quotes.py [--root PATH] [--json] [--min-len N]
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent

# Padrões de citação: [texto](path), "texto" (path), ver também path
CITATION_RE = re.compile(r'(?:\[([^\]]+)\]\(([^)]+)\)|["\']([^"\']+)["\']\s*\(([^)]+)\)|(?:ver|veja|see)\s+(?:também\s+)?([\w/._-]+\.md))', re.IGNORECASE)

def extract_quotes(root: Path, min_len: int = 10):
    quotes = []
    for md_file in root.rglob("*.md"):
        try:
            content = md_file.read_text(encoding="utf-8")
        except Exception:
            continue
        for match in CITATION_RE.finditer(content):
            groups = match.groups()
            if groups[0] and groups[1]:  # [texto](path)
                text, path = groups[0], groups[1]
            elif groups[2] and groups[3]:  # "texto" (path)
                text, path = groups[2], groups[3]
            elif groups[4]:  # ver também path
                text, path = f"ref: {groups[4]}", groups[4]
            else:
                continue
            if len(text) >= min_len:
                quotes.append({
                    "source": str(md_file.relative_to(root)),
                    "text": text[:200],
                    "target": path,
                    "line": content[:match.start()].count('\n') + 1
                })
    return quotes

def main():
    parser = argparse.ArgumentParser(description="ICM Quotes Extractor")
    parser.add_argument("--root", type=Path, default=ROOT, help="Root directory")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    parser.add_argument("--min-len", type=int, default=10, help="Minimum quote length")
    args = parser.parse_args()
    
    quotes = extract_quotes(args.root, args.min_len)
    
    if args.json:
        print(json.dumps(quotes, indent=2, ensure_ascii=False))
    else:
        print(f"=== Cross-references ({len(quotes)}) ===")
        by_source = {}
        for q in quotes:
            by_source.setdefault(q["source"], []).append(q)
        for src in sorted(by_source.keys()):
            print(f"\n{src}:")
            for q in by_source[src]:
                print(f"  L{q['line']}: \"{q['text']}\" -> {q['target']}")

if __name__ == "__main__":
    main()