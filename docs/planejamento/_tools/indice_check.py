#!/usr/bin/env python3
"""Confere se `00_contexto/architecture.indice.md` bate com os cabeçalhos de `docs/planejamento/_legacy/ARCHITECTURE.md`.

Uso (da raiz do repo): python -I docs/planejamento/_tools/indice_check.py
Sai 0 se tudo bate; 1 com a lista de problemas + os cabeçalhos atuais (linha, KB) para regenerar o índice.
Só biblioteca padrão. Regras: docs/prds/icm-economia-tokens-prd.md §8.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
ARCH = REPO / "docs" / "planejamento" / "_legacy" / "ARCHITECTURE.md"
INDICE = REPO / "docs" / "planejamento" / "00_contexto" / "architecture.indice.md"

ROW_RE = re.compile(r"^\|\s*(\d+)-(\d+)\s*\|")
LREF_RE = re.compile(r"\bl\.(\d+)")
RANGE_RE = re.compile(r"\b(\d+)-(\d+)\b")


def main() -> int:
    arch = ARCH.read_text(encoding="utf-8").splitlines()
    idx = INDICE.read_text(encoding="utf-8").splitlines()
    total = len(arch)
    h2 = {i + 1 for i, s in enumerate(arch) if s.startswith("## ")}
    heads = {i + 1 for i, s in enumerate(arch) if re.match(r"#{1,3} ", s)}
    errs: list[str] = []

    m = re.search(r"(\d+) linhas", idx[0] if idx else "")
    if not m or int(m.group(1)) != total:
        errs.append(f"cabeçalho do índice diz {m.group(1) if m else '?'} linhas; o original tem {total}")

    rows, row_lines, tarefa = [], [], []
    in_tarefa = False
    for s in idx:
        r = ROW_RE.match(s)
        if r:
            rows.append((int(r.group(1)), int(r.group(2))))
            row_lines.append(s)
        if s.startswith("## "):
            in_tarefa = s.lower().startswith("## leitura por tarefa")
        elif in_tarefa and s.startswith("- "):
            tarefa.append(s)
    if not rows:
        errs.append("nenhuma linha de tabela `| A-B |` no índice")
    else:
        if rows[0][0] != 1:
            errs.append(f"primeira faixa começa em {rows[0][0]}, esperado 1")
        if rows[-1][1] != total:
            errs.append(f"última faixa termina em {rows[-1][1]}, esperado {total}")
        for (a0, b0), (a1, _) in zip(rows, rows[1:]):
            if a1 != b0 + 1:
                errs.append(f"faixas não contíguas: {a0}-{b0} seguida de {a1}")
        starts = {a for a, _ in rows}
        for a, _ in rows[1:]:
            if a not in h2:
                errs.append(f"faixa começa em {a}, que não é um cabeçalho `## ` ({arch[a - 1][:60] if a <= total else 'fora do arquivo'!r})")
        for h in sorted(h2 - starts):
            errs.append(f"cabeçalho sem faixa própria: l.{h} {arch[h - 1][:70]!r}")
        for s in row_lines:
            for n in map(int, LREF_RE.findall(s)):
                if n not in heads:
                    errs.append(f"referência l.{n} na tabela não cai num cabeçalho")
        bounds_a, bounds_b = starts, {b for _, b in rows}
        for s in tarefa:
            for a, b in ((int(x), int(y)) for x, y in RANGE_RE.findall(s)):
                if a not in bounds_a or b not in bounds_b:
                    errs.append(f"'Leitura por tarefa' cita {a}-{b}, fora dos limites das faixas")

    if not errs:
        print(f"OK: {len(rows)} faixas batem com {total} linhas de docs/planejamento/_legacy/ARCHITECTURE.md")
        return 0
    print("FALHA: architecture.indice.md desatualizado", file=sys.stderr)
    for e in errs:
        print(f"  - {e}", file=sys.stderr)
    print("Cabeçalhos atuais (linha, KB até o próximo `## `):", file=sys.stderr)
    order = sorted(h2 | {1})
    for a, b in zip(order, order[1:] + [total + 1]):
        kb = sum(len(x.encode("utf-8")) + 1 for x in arch[a - 1:b - 1]) / 1024
        print(f"  {a}-{b - 1}  {kb:.1f} KB  {arch[a - 1][:80]}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
