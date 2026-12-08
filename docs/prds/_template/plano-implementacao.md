# Plano de implementação — <Título curto>

**PRD:** `docs/prds/<pasta>/prd.md` · **Gates:** `docs/prds/<pasta>/gates.md`
**Regra de execução:** o Opus planeja e revisa (só leitura); o Sonnet executa. Uma fase = um commit (ou poucos), com testes verdes e gate aprovado antes da próxima. Depois de fase que toca código: `graphify update .`.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).
<!-- Marque as fases: [dados do usuário] quando movem arquivos em Cortes\; [muda comportamento] quando mudam saída/validação de algo existente. -->

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 1 | F0 rede de proteção | — | — |

<!-- Justifique a ordem em 2-4 linhas quando houver trilhas que disputam os mesmos arquivos. -->

---

## F0 — Rede de proteção · P · Sonnet
<!-- Quase sempre: testes/golden que provam que nada mudou antes de mexer. -->
Entregáveis:
Arquivos:
Rollback:
Gate: G0.

## F1 — <nome> · <P/M/G> · <quem executa>
Entregáveis:
Arquivos: <!-- nomes reais do repo -->
Testes:
Rollback: <!-- como desfazer; para [dados do usuário]: comando --rollback e diário -->
Gate: G1.

---

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|

Fora do plano, de propósito: <!-- o que não será feito e por quê -->
