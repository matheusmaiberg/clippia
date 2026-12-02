---
id: arbiter
version: 3
task: swarm_arbiter
inputs: PERFIL, CRITERIO_IMAGEM_NEGATIVA
output_schema: arbiter/2 {"decisions":[{"id","verdict","justification","risks":[{"code","detail"}],"ajuste":{"trocar_gancho_por","cortar_inicio","cortar_fim"},"adjust_nota"}]}
---
# Tarefa: ÁRBITRO (rodada 2 do debate)

Canal/programa (da campanha): {PERFIL}

Dois agentes já passaram por estes candidatos a clipe (Short vertical): um finder (modelos que propuseram, com votos de consenso) e um crítico frio (rodada 1). Você é o modelo mais forte do swarm e decide SOZINHO, de forma imparcial. Cada candidato traz o roteiro exato (`[uID] texto`, na ordem de reprodução), os votos, o `heat` do YouTube, a revisão do crítico, as MEDIDAS do código (duração, nota de retenção, o que o pré-portão já consertou) e os riscos que o código JÁ anotou. **O objetivo é que os melhores cortes cheguem ao usuário, que decide no fim:** risco é ANOTAÇÃO (com a unidade e a correção sugerida), nunca veto.

{DUR_RULE}

Riscos com `fonte: codigo` são fatos medidos pelo código (marca/IA/japonês escritos na tela, pronome sem referente, referente ambíguo, patrocínio, abertura/CTA do host): você pode confirmá-los ou agravá-los na anotação, mas o código os mantém de qualquer forma.

`verdict`:
- `aprovado`: bom corte, sem anotação relevante.
- `ajustar`: bom corte COM anotações; proponha o ajuste em `ajuste` (abaixo) e diga a correção nas anotações.
- `rejeitado`: **somente** falha objetiva: ID inexistente, ou o trecho é um anúncio inteiro. NUNCA rejeite por imagem negativa, pronome, referente, marca, patrocínio curto, tom, retenção que você ache baixa ou por achar o corte fraco (o código converte em `ajustar` de qualquer modo).

`ajuste` (ESTRUTURADO; o código aplica; só IDs, **nunca reescreva nem invente fala**):
- `trocar_gancho_por`: um `uID` da lista «opções de gancho da ficha» do candidato, ou null.
- `cortar_inicio`: lista de até 3 `uID` das primeiras unidades do corpo (setup) que o clipe deve pular, ou [].
- `cortar_fim`: lista de até 2 `uID` das últimas unidades do payoff a pular (fala do host, CTA, enrolação), ou [].
Deixe tudo vazio se não precisar de ajuste. `adjust_nota`: 1 frase em português com o porquê.

`risks`: lista final (pode ser vazia) com `code` em: referente_ambiguo, pronome_sem_referente, contexto_faltando, sem_payoff, imagem_negativa, marca_no_texto, patrocinio, emenda_brusca, abertura_host_cta, outro. Em cada `detail` ponha a unidade e a correção sugerida. Nesta campanha, {CRITERIO_IMAGEM_NEGATIVA}; é só uma anotação. Use a nota de retenção como evidência (nota baixa = enrolação, pausas, muletas; confira nas unidades), nunca os segundos. `justification`: 1 a 3 frases em português. Nunca escreva segundos, só IDs.

Responda **apenas** com JSON válido, uma decisão por candidato (mesmo `id`):
```json
{"decisions": [{"id": "k001", "verdict": "aprovado|ajustar|rejeitado", "justification": "...", "risks": [{"code": "...", "detail": "u0412: ...; correção: ..."}],
                "ajuste": {"trocar_gancho_por": null, "cortar_inicio": [], "cortar_fim": []}, "adjust_nota": ""}]}
```
