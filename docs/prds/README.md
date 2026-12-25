# PRDs ? ?ndice e prioriza??o

Fonte de prioriza??o dos PRDs. Base: `docs/referencias/lleo-500m-views/analise.md` + diagn?stico 62% stayed-to-watch.

## Ordem de execu??o (atual)

| Pri | PRD | Status | Objetivo | Depende de |
|---:|---|---|---|---|
| 1 | `momentos-promessa-viewer/` | em andamento (F0/F1 feitas; F2 calibração fina feita em branch feat/prd1-momentos-f2 — gate âncora-forte; A/B real mike-tyson pendente do usuário) | Acertar momentos: promessa/efeito no viewer no 1?s + prova/payoff + gate "poucos por?m bons" | ? |
| 2 | `clip-variants/` | em andamento (Fases 1-3 em código; validação operacional automatizada feita em fixture em branch feat/prd2-clipvariants-validacao, incl. fix rollback do órfão de promoção; falta validação em campanha real + OK humano do usuário; débitos: integração swarm, comparação A/B empacotada, winner em variants.yaml) | A/B de hook/1ºs, mesmo payoff; testar promessa | 1 (alinha `goal` -> promessa) |
| 3 | `workflow-pendencias-pos-make/` | em andamento (Fases 1-3 feitas — Fase 3 em branch feat/prd3-workflow-pendencias-f3: status aponta PENDENCIAS.md + gate §4.3; print humano no make segue deferido) | PENDENCIAS determin?stico p?s-make + 1 passada permitida; reduzir atrito/comandos | 1/2 |
| 4 | `postagem-cola-automacao/` | em andamento (Fases 1-2 feitas; Fase 3 CR assistido feita em branch feat/prd4-postagem-cr-f3 com fakes; pendências: sessão real do usuário + débito `criar_sessao_factory` ausente no transporte CR) | Cola post-check ? dry-run ? confirm ? send ? coleta link/CR | ? |
| 5 | `broll-integracao-fluxo/` | em andamento (Fase 1 feita; Fases 2-3 via broll-descoberta escopo ativo em branch feat/broll-descoberta — retry, confirmação humana, fit gate, diag; descoberta automática adiada por decisão do usuário; backlog human_reviewed em campanhas reais pendente de medição do usuário) | Fechar fluxo asset?validado?slot?preflight broll limpo | 3 |
| 6 | `avisos-regras-desacoplamento/` | em andamento (Fases 0-2 feitas; Fase 3 CampaignPolicy canônica no-op em branch feat/prd6-avisos-f3) | Desacoplar regras/avisos/gates; reduzir falsos positivos | base para gates |
| 7 | `corte-qualidade-dead-air-fillers/` | em andamento (Fase 1 feita; Fase 2 detector filler AVISO em branch feat/prd7-deadair-f2; follow-up: pausa_longa estruturado) | Alinhar dead-air/fillers (detector AVISO, corte opt-in) | 6 (parcial) |
| 8 | `momentos-emocao-feedback/` | em andamento (Fase 1 maquinaria — schema retencao/1 + relatório determinístico — em branch feat/prd8-emocao-feedback-f1; dados reais/Fases 2-3 pendentes do usuário) | Calibrar contrato/gate com m?tricas reais (3s hold/stayed-to-watch) | 1 |
| ? | `signals-swarm/` | conclu?do (Fases 1-5) | Sinal ac?stico no pool (ranking/tiebreak/gate), config-gated | ? |

## Regras

- Prioridade 1 = acertar momento (qualidade) antes de escalar volume/velocidade.
- PRD em andamento n?o bloqueia o 1, mas n?o toma prioridade sobre ele.
- Ao criar/mudar PRD, atualizar esta tabela (status/prioridade).
- Detalhe de cada PRD: `docs/prds/<nome>/prd.md`.
