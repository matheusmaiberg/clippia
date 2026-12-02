"""Mostra as palavras de um intervalo com tempo (depuração de cortes/legendas)."""
from __future__ import annotations


def words_in_range(doc: dict, ini: float, fim: float) -> list[str]:
    """Linhas "palavra@tempo" quebradas na pontuação final (. ? !), só com palavras cujo início está em [ini, fim]."""
    lines, cur = [], []
    for s in doc["segments"]:
        for x in s.get("words", []):
            if ini <= x["s"] <= fim:
                w = x["w"].strip()
                cur.append("%s@%.2f" % (w, x["s"]))
                if w[-1:] in ".?!":
                    lines.append(" ".join(cur))
                    cur = []
    if cur:
        lines.append(" ".join(cur))
    return lines
