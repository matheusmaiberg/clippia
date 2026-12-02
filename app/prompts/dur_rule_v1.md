---
id: dur_rule
version: 1
task: shared_snippet
inputs:
output_schema: texto (parágrafo único de duração; injetado como {DUR_RULE} em episode_map, moment_finder, critic e arbiter)
---
**Duração (regra ÚNICA do swarm, a mesma para todos os agentes):** o clipe tocado tem de {DUR_MIN} a {DUR_MAX} s (mínimo {DUR_MIN}, máximo {DUR_MAX}); o gancho falado, até {HOOK_MAX} s. Prioridade e peso maior para os que chegam perto de {DUR_MAX} s, mas SÓ quando a retenção se mantém até o fim: frase que não puxa para a próxima (enrolação, repetição, muleta, explicação lateral) derruba a nota de retenção que o código calcula e anula o bônus de duração. Nunca estique para bater tempo; um arco completo mais curto vence um arco esticado. Você NÃO mede nem escreve segundos: o código mede a duração pelas unidades e aplica estes limites; não rejeite, não peça ajuste e não penalize por segundos.
