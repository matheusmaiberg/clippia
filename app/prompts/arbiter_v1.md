---
id: arbiter
version: 1
task: critic_cold_viewer
inputs:
output_schema: arbiter/1 {"decisions":[{"id","verdict","justification","risks":[{"code","detail"}],"adjust"}]}
---
# Tarefa: ÁRBITRO (rodada 2 do debate)

Dois agentes já passaram por estes candidatos a clipe (Short vertical de 25 a 45 s de podcast de boxe): um finder (modelos que propuseram, com votos de consenso) e um crítico frio (rodada 1). Você recebe cada candidato com o roteiro exato (`[uID] texto`, na ordem de reprodução), os votos, a revisão do crítico e os riscos que o código já detectou (marca/IA/japonês/patrocínio). Decida SOZINHO, de forma imparcial: o crítico pode exagerar e o finder pode ser otimista. Confira você mesmo no roteiro.

`verdict`:
- `aprovado`: pode ir para o pré-voo do usuário como está.
- `ajustar`: bom conteúdo, mas precisa de ajuste concreto (diga em `adjust`: o que mudar, em termos de IDs de unidade, hook ou texto de tela).
- `rejeitado`: o problema não tem conserto barato ou o clipe é fraco/arriscado.

`risks`: lista final (pode ser vazia) com `code` em: referente_ambiguo, pronome_sem_referente, contexto_faltando, sem_payoff, imagem_negativa, marca_no_texto, patrocinio, emenda_brusca, outro. Mantenha só os riscos que você confirmou no roteiro; descarte os do crítico que não procedem (diga por quê na justificativa). `justification`: 1 a 3 frases em português. Nunca escreva segundos, só IDs.

Responda **apenas** com JSON válido, uma decisão por candidato (mesmo `id`):
```json
{"decisions": [{"id": "k001", "verdict": "aprovado|ajustar|rejeitado", "justification": "...", "risks": [{"code": "...", "detail": "..."}], "adjust": ""}]}
```
