# Plano — busca total (interna + externa)

**PRD:** `docs/prds/busca-total/prd.md` · **Status:** proposto, aguardando OK
**Depende de:** `docs/prds/busca-rapida/prd.md` (F1–F2)

## Fases

### F1 — `clippia search <PALAVRA>` (interna reutilizada)
- Reusa a busca interna de `busca-rapida`; `--internal` roda só este lado.
- Verificar: `clippia search Opetaia --internal` devolve os hits do banco.

### F2 — Subagente externo + `editing/research.md`
- Criar `editing/research.md` com prompt-mestre, critérios 3–5 s e formato de saída.
- Subagente de pesquisa (Gemini/YouTube) retorna hits com usado/não usado.
- Verificar: relatório externo com links reais; “não encontrado” onde não há fonte.

### F3 — Consolidação e pares sugeridos
- Blocos interno/externo + pares (externo 3–5 s × momento interno) com função sugerida.
- Verificar: par Opetaia (David/Jake) sai como ponte gancho→payoff.

## Rollback
Aditivo: comando novo + doc novo. Remover `search` e `research.md` volta ao estado atual.
