# PRDs ? ?ndice e prioriza??o

Fonte de prioriza??o dos PRDs. Base: `docs/referencias/lleo-500m-views/analise.md` + diagn?stico 62% stayed-to-watch.

## Ordem de execu??o (atual)

| Pri | PRD | Status | Objetivo | Depende de |
|---:|---|---|---|---|
| 1 | `momentos-promessa-viewer/` | proposto | Acertar momentos: promessa/efeito no viewer no 1?s + prova/payoff + gate "poucos por?m bons" | ? |
| 2 | `clip-variants/` | em andamento (Fase 1-3 em código; fase 3 falta validação operacional) | A/B de hook/1ºs, mesmo payoff; testar promessa | 1 (alinha `goal` -> promessa) |
| 3 | `workflow-pendencias-pos-make/` | em andamento (Fase 1 implementada 2026-12-18; Fase 2 pendente) | PENDENCIAS determin?stico p?s-make + 1 passada permitida; reduzir atrito/comandos | 1/2 |
| 4 | `postagem-cola-automacao/` | em andamento (Fase 1-2 implementadas 2026-12-18) | Cola post-check ? dry-run ? confirm ? send ? coleta link/CR | ? |
| 5 | `broll-integracao-fluxo/` | em andamento (Fase 1 implementada 2026-12-18) | Fechar fluxo asset?validado?slot?preflight broll limpo | 3 |
| 6 | `avisos-regras-desacoplamento/` | em andamento (Fase 0-1 no-op) | Desacoplar regras/avisos/gates; reduzir falsos positivos | base para gates |
| 7 | `corte-qualidade-dead-air-fillers/` | proposto (PRD criado 2026-12-18) | Alinhar dead-air/fillers (detector AVISO, corte opt-in) | 6 (parcial) |
| 8 | `momentos-emocao-feedback/` | proposto (depende do 1, PRD criado 2026-12-18) | Calibrar contrato/gate com m?tricas reais (3s hold/stayed-to-watch) | 1 |
| ? | `signals-swarm/` | conclu?do (Fases 1-5) | Sinal ac?stico no pool (ranking/tiebreak/gate), config-gated | ? |

## Regras

- Prioridade 1 = acertar momento (qualidade) antes de escalar volume/velocidade.
- PRD em andamento n?o bloqueia o 1, mas n?o toma prioridade sobre ele.
- Ao criar/mudar PRD, atualizar esta tabela (status/prioridade).
- Detalhe de cada PRD: `docs/prds/<nome>/prd.md`.
