---
id: dur_rule
version: 2
task: shared_snippet
inputs:
output_schema: texto (parágrafo único de duração; injetado como {DUR_RULE} em episode_map, moment_finder, critic e arbiter)
---
**Duração (regra ÚNICA do swarm, a mesma para todos os agentes):** o clipe tocado tem de {DUR_MIN} a {DUR_MAX} s (mínimo {DUR_MIN}, máximo {DUR_MAX}); o gancho falado, até {HOOK_MAX} s. Dentro dessa janela o tamanho é NEUTRO: um arco completo de 30 s vale tanto quanto um de 58 s; não prefira nem estique um clipe para chegar perto de {DUR_MAX} s (frase que não puxa para a próxima, enrolação, repetição e muleta derrubam a retenção que o código calcula). Você NÃO mede nem escreve segundos: o código mede a duração pelas unidades e aplica estes limites; não rejeite, não peça ajuste e não penalize por segundos.
