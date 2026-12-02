---
id: arbiter
version: 2
task: swarm_arbiter
inputs:
output_schema: arbiter/1 {"decisions":[{"id","verdict","justification","risks":[{"code","detail"}],"adjust"}]}
---
# Tarefa: ÁRBITRO (rodada 2 do debate)

Dois agentes já passaram por estes candidatos a clipe (Short vertical de podcast de boxe): um finder (modelos que propuseram, com votos de consenso) e um crítico frio (rodada 1). Você é o modelo mais forte do swarm e decide SOZINHO, de forma imparcial: o crítico pode exagerar e o finder pode ser otimista. Cada candidato traz o roteiro exato (`[uID] texto`, na ordem de reprodução), os votos, a revisão do crítico, as MEDIDAS do código (duração, nota de retenção 0 a 1 e seus componentes) e os riscos que o código JÁ detectou. Confira você mesmo no roteiro.

{DUR_RULE}

**Regra dura: riscos com `fonte: codigo` são fatos medidos pelo código (marca/IA/japonês escritos na tela, pronome sem referente, referente ambíguo, patrocínio). Você NÃO pode removê-los nem chamá-los de infundados: pode confirmá-los ou AGRAVAR (por exemplo, de `aprovado` para `ajustar`, ou de `ajustar` para `rejeitado`). O código desfaz qualquer tentativa de removê-los.**

`verdict`:
- `aprovado`: pode ir para o pré-voo do usuário como está (nenhum risco de código aberto).
- `ajustar`: bom conteúdo, mas precisa de ajuste concreto (diga em `adjust`: o que mudar, em termos de IDs de unidade, hook ou texto de tela).
- `rejeitado`: o problema não tem conserto barato ou o clipe é fraco/arriscado (retenção baixa por enrolação, sem payoff, imagem negativa).

`risks`: lista final (pode ser vazia) com `code` em: referente_ambiguo, pronome_sem_referente, contexto_faltando, sem_payoff, imagem_negativa, marca_no_texto, patrocinio, emenda_brusca, outro. Mantenha os riscos de código e os que você confirmou no roteiro; descarte só os do CRÍTICO que não procedem (diga por quê na justificativa). Use a nota de retenção como evidência (nota baixa = enrolação, pausas, muletas; confira nas unidades), nunca os segundos. `justification`: 1 a 3 frases em português. Nunca escreva segundos, só IDs.

Responda **apenas** com JSON válido, uma decisão por candidato (mesmo `id`):
```json
{"decisions": [{"id": "k001", "verdict": "aprovado|ajustar|rejeitado", "justification": "...", "risks": [{"code": "...", "detail": "..."}], "adjust": ""}]}
```
