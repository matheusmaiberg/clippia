# Gates — busca total

| Gate | Fase | Critério |
|---|---|---|
| G1.1 | F1 | `clippia search Opetaia --internal` retorna hits internos sem rede |
| G2.1 | F2 | Subagente externo devolve hits com link/view/timestamp/frase em inglês |
| G2.2 | F2 | Todo hit externo marcado usado/não-usado por clippers, com evidência |
| G2.3 | F2 | Sem fonte: resposta diz “não encontrado” (nunca timestamp inventado) |
| G3.1 | F3 | Relatório final traz bloco interno + externo + ≥1 par sugerido com função |
| G3.2 | F3 | `editing/research.md` existe e é a fonte referenciada pelo prompt |
