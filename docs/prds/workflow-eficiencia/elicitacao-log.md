# Elicitação — Eficiência do workflow (2026-12-13)

Artefato: `docs/prds/workflow-eficiencia/prd.md` (com `gates.md` e `plano-implementacao.md`).
Objetivo: reduzir o tempo para lançar um clipe — velocidade de código, menos comandos, e revisar o que precisa ser comando avulso vs. fase do workflow.

Nota: os subagentes de elicitação falharam por timeout de fila (infraestrutura), então os métodos foram aplicados diretamente.

| Método | O que revelou que os anteriores não | Decisão |
|---|---|---|
| Pre-mortem (falha em 3 meses) | O maior risco não é técnico: é o PRD virar mais uma camada de comandos que ninguém usa porque o `workflow run` já existe. Se `clip-edit --patch` e `render --contact-sheet` forem comandos avulsos novos, o operador continua sem saber a ordem. | F1 vira **fase do workflow** (`workflow make` ganha etapa de prova visual), não dois comandos novos soltos. O patch é uma etapa interna do `make`, não um comando separado que o usuário precisa decorar. |
| Red Team vs Blue Team | Blue: "deduplicar assets por URL+trecho é trivial". Red: a chave `video_id + start_s + dur_s` falha quando o usuário baixa o mesmo trecho com durações ligeiramente diferentes (1.8 s vs 2.0 s, como no C003). E o reúso pode devolver um asset com `visual` vazio, piorando o ranking. | Deduplicação aceita `dur_s` com tolerância (±0,2 s) e só reutiliza quando `visual.read_by` está preenchido; senão, baixa e descreve de novo. |
| Challenge YAGNI | O cache retomável no `make_ids` (F4) é útil, mas o C003 mostrou que o problema real é **spec mudando**, não no-op. Priorizar F4 antes de F1 seria otimizar o caso que menos acontece. | F4 fica por último e é o menor esforço. F1 (lote + prova visual) é o coração do PRD. |
| Analyze Logical Flow | O plano colocava F3 (deduplicação) antes de F1 (lote). Mas F1 é o que elimina os ciclos de revisão, que são o maior custo de parede. F3 é bug real, mas o ganho por clipe é menor. | Ordem ajustada: F0 → **F1** (lote + prova visual) → **F2** (gatilhos) → **F3** (deduplicação/reúso) → F4. F3 continua importante, mas F1 destrava o fluxo. |
| Stakeholder Round Table | Operador quer menos comandos; IA quer menos tokens; pipeline quer não quebrar contrato. Conflito: "menos comandos" pode significar mais magia dentro do `workflow make`, o que dificulta debugar. | O `workflow status` deve mostrar explicitamente quando uma etapa foi **pulada por cache/deduplicação** (ex.: "broll: 2 reutilizados, 0 baixados"). Transparência evita a sensação de caixa-preta. |
| Hindsight (o que dói depois) | Se a prova visual não detectar problema de **sincronia/áudio**, o usuário vai aprovar o contact sheet e depois rejeitar no `clip-review`, gerando retrabalho pior que o render intermediário. | A prova visual deve incluir um **preview de áudio** (primeiros 3 s) ou um aviso quando a mudança afeta áudio (música nova) — aí o contact sheet sozinho não basta. |

## Problemas adicionais encontrados

| # | Problema | Evidência | Solução |
|---|---|---|---|
| E1 | `fases.json` sugere `gatilhos-approve` sem `--run`, mas a CLI exige a flag. | `fases.json:13`, `effects/cli.py:541` [V] | Preencher `--run` automaticamente com o run mais recente que tem `gatilhos.rascunho.yaml`. |
| E2 | O `workflow status` marca `units` como "falta" mesmo depois de rodar com sucesso (saída "pronta não detectável"). | `workflow status` após `units` [V] | Corrigir a detecção de `units` pronta (artefato existe e é mais novo que a transcrição). |
| E3 | `gatilhos-draft` tentou 7 vezes antes de funcionar (provider errado, modelo descontinuado). | histórico do C003 [V] | Validar provider/modelo/catálogo **antes** de gerar o run, com erro acionável (não começar o draft para falhar no meio). |

## O que ficou de fora (YAGNI)

- **Cache de MP4 por hash para specs que mudaram** — o C003 tinha specs diferentes; só ajuda no-op.
- **Preview de vídeo completo em baixa resolução** — o contact sheet resolve 90% dos casos (título/legenda/B-roll); preview de vídeo fica como opção futura se a prova visual falhar na prática.
- **Unificar os formatos de B-roll restantes** — sem defeito observado além do `build_index` (corrigido em F3).
- **Framework de fases genérico** — fora de escopo, mesma linha do `workflow-desacoplado`.

## Plano priorizado 80/20

1. **F1 — lote + prova visual** (maior eliminação de ciclos de revisão)
2. **F2 — gatilhos fora do caminho + validação prévia de provider/modelo** (E3)
3. **F3 — deduplicação/reúso + tolerância de duração** (bug real, ganho por asset)
4. **F4 — cache no-op no `make_ids`** (menor prioridade)
5. **Quick wins:** E1 (`--run` automático), E2 (detecção de `units` pronta)
