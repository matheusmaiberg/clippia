# PRD — Feedback de emoção/promessa (calibrar gate com métrica real)

- **Status:** Fase 1 (maquinaria) implementada 2026-12-18 — schema `retencao/1` + validação + relatório determinístico em `app/core/viewer_feedback.py` (arquivo canônico `<campanha>/.clippia/avaliacao/retencao.jsonl`, `Campaign.retencao`), provados por fixture sintética em `app/tests/test_viewer_feedback.py`. Dependência do PRD 1 satisfeita (`core/viewer_promise.py`: `VIEWER_EFFECTS`, `normalize_context_ok`, `gate()` lote/reserva). **Pendências do usuário:** preencher o registro com métricas reais de lote publicado; Fase 2 (comparação lote×reserva com dados reais) e Fase 3 (ajuste de regra com evidência) não iniciadas — nenhum ajuste de gate feito nesta fase.
- **Data:** 2026-12-18
- **Prioridade:** baixa/média (calibração; só depois do contrato mínimo)
- **Escopo:** fechar o laço "gate de promessa" ↔ resultado real de retenção. PRD pequeno.

## 1. Contexto e problema

O PRD `docs/prds/momentos-promessa-viewer/prd.md` (Fase 1) define o contrato por momento/variante: `viewer_effect` (enum), `promise_1s`, `payoff_proof`, `context_ok` e gate (lote vs reserva). A Fase 4 desse PRD prevê comparar **stayed-to-watch / 3s hold** dos clipes que passaram gate vs reserva.

Hoje não existe esse laço:
- O swarm tem calibração editorial (`app/factories/agents/swarm/agentes/metrics.py`: `nota_rotulos` compara nota IA vs rótulos humanos em `.clippia/avaliacao/rotulos.jsonl`, com MAE/top-10/Spearman). Isso mede concordância com curadoria humana, **não** retenção real do viewer.
- Não há ingestão automática no repo de métricas de plataforma (3s hold / stayed-to-watch). Qualquer calibração com retenção será manual/importada.
- Sem feedback, o enum `viewer_effect` e o gate podem ficar "bonitos no papel" mas desalinhados com o que segura atenção.

## 2. Objetivo

Calibrar o contrato/gate de promessa com métricas reais de viewer (3s hold / stayed-to-watch), comparando **lote (passou gate)** vs **reserva**, sem criar score opaco.

## 3. Não-objetivos

- Não criar score de viralidade/emoção opaco.
- Não automatizar decisão de publicação.
- Não ingerir analytics por API nesta fase (pode ser registro manual/CSV/JSON importado).
- Não trocar o gate determinístico por modelo.

## 4. Solução proposta

### 4.1 Registro de resultado (mínimo)

Artefato simples (manual/importado) por clipe publicado, referenciando `clip_id`/versão/variante:
- `stayed_to_watch` (%) e/ou `hold_3s` (% ou proxy disponível)
- janela/data da medição, plataforma, amostra mínima
- link para o momento/variante (id) e indicação `lote` ou `reserva`

Formato pequeno (JSONL/CSV) em área de avaliação da campanha (fora de `bruto/`), com schema nomeado.

### 4.2 Calibração do enum/gate

- Quebrar resultado por `viewer_effect`, por `context_ok`, e por "passou gate".
- Perguntas objetivas: qual `viewer_effect`/padrão de promessa aparece nos piores 3s hold? o gate separa lote de reserva na prática? há `context_ok=false` passando?
- Ajustes permitidos: refinar texto/heurística do gate, regras de clareza de `promise_1s`, ou enum (só com evidência; mudança versionada).
- Ajustes proibidos: peso oculto/score único.

### 4.3 Relatório

Tabela simples (determinística a partir do registro): n, mediana/média de stayed-to-watch e 3s hold por `passou_gate` e por `viewer_effect`. Sem ML.

## 5. Fases

### Fase 1 — Coleta manual mínima
- Definir schema do registro e preencher com lote publicado (amostra pequena).
- **Aceite:** 1 arquivo de registro válido para N clipes com gate/lote-reserva conhecido.

### Fase 2 — Comparação lote vs reserva
- Gerar relatório lote vs reserva (e por enum quando houver volume).
- **Aceite:** tabela reproduzível mostra diferença (ou ausência dela) sem score opaco.

### Fase 3 — Ajuste de regra
- Propor mudança de gate/enum só com evidência do relatório; registrar decisão.
- **Aceite:** mudança rastreada (antes/depois) e sem alterar contrato de campos da Fase 1 sem versão.

## 6. Riscos e mitigação

| Risco | Impacto | Mitigação |
|---|---|---|
| Amostra pequena / ruído de plataforma | conclusão errada | exigir amostra mínima; tratar como sinal, não verdade absoluta |
| Confundir causa (tema/hora/conta) com hook | ajuste ruim | comparar dentro de condições parecidas quando possível; manter reserva |
| Score opaco voltar por "atalho" | perde explicabilidade | proibir score único; só métricas observáveis + contrato |
| Métrica indisponível | bloqueio | aceitar proxy manual (3s hold ou stayed-to-watch) e registrar fonte |

## 7. Critérios de aceite

- Schema de registro definido (campos mínimos: clipe/versão, gate/lote-reserva, viewer_effect, métricas, data/plataforma/fonte).
- Relatório lote-vs-reserva calculado de forma determinística a partir do registro.
- Nenhum score opaco introduzido; decisões de ajuste citam métrica observada.
- Dependência explícita: só calibrar após `momentos-promessa-viewer` Fase 1 (campos/gate existem).

## 8. Relação com outros PRDs

- `docs/prds/momentos-promessa-viewer/prd.md`: **dependência direta** (Fase 1 define contrato/gate; Fase 4 define a calibração).
- `docs/prds/clip-variants/prd.md`: variantes A/B geram pares comparáveis (mesmo payoff, promessa diferente).
- `docs/prds/signals-swarm/prd.md`: sinais acústicos são proxy de payoff/energia, não de retenção de 1ºs; não substituir métrica real.
- `docs/prds/workflow-pendencias-pos-make/prd.md`: mecânica pós-make; independente.