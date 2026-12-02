"""Few-shot por campanha (`examples` de `moments.llm.build_input`): `<campanha>/avaliacao/fewshot.json` = {"itens": [{"start", "end", "nota"}]} com cortes REAIS que o usuário
aprovou. Cada item vira 1 linha com a ESTRUTURA (gancho / começo / fecho) tirada das unidades por código. Campanha sem arquivo = sem few-shot (Caleb, por enquanto).
Use só trechos FORA da região avaliada (a prata do benchmark) para não contaminar a medida: no Briggs são cortes manuais de 0-434 s."""
from __future__ import annotations

from core.atomicio import read_json

from . import episode_map


def examples(c, idx, max_items: int = 3) -> list[str]:
    f = c.avaliacao / "fewshot.json"
    if not f.exists():
        return []
    out = []
    for n, it in enumerate(read_json(f).get("itens", [])[:max_items], 1):
        i, j = idx.first_starting_at_or_after(float(it["start"])), idx.last_ending_at_or_before(float(it["end"]))
        if j < i:
            continue
        hk = episode_map.code_hook_options(idx, i, j, 1)
        hook_t = idx.units[idx.pos[hk[0]]].text if hk else idx.units[i].text
        out.append(f"- Exemplo {n} ({idx.units[j].end - idx.units[i].start:.0f} s; {it.get('nota', 'corte aprovado pelo usuário')}; JÁ FEITO: imite a ESTRUTURA, nunca repita o tema): "
                   f"gancho «{hook_t[:110]}» | começo «{idx.units[i].text[:110]}» | fecho «{idx.units[j].text[:110]}»")
    return out
