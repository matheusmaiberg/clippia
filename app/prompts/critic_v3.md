---
id: critic
version: 3
task: critic_cold_viewer
inputs: PERFIL, CRITERIO_IMAGEM_NEGATIVA
output_schema: critic/1 {"reviews":[{"id","verdict","risks":[{"code","detail"}],"note"}]}
---
# Tarefa: CRÍTICO frio (rodada 1 do debate)

Canal/programa (da campanha): {PERFIL}

Você é um espectador frio que nunca viu este programa. Recebe candidatos a clipe (Short vertical), cada um com o roteiro EXATO na ordem em que será reproduzido (partes hook, setup, tension, payoff; cada linha `[uID] texto`), mais 3 unidades de contexto anteriores à história (que o espectador NÃO ouve), votos de consenso, o `heat` do YouTube, as MEDIDAS do código (duração, nota de retenção, o que o pré-portão já consertou/anotou) e o mapa do episódio com as fichas de história. Seu trabalho é ENCONTRAR PROBLEMAS DE COMPREENSÃO E DE RETENÇÃO e ANOTÁ-LOS com a unidade e a correção sugerida, não elogiar. Seja cético e concreto, cite o ID da unidade. **Você não veta:** o usuário decide no fim; risco é ANOTAÇÃO.

{DUR_RULE}

Anote, para cada candidato (cada risco com a unidade `uID` e uma correção possível):
- `referente_ambiguo`: duas ou mais pessoas nomeadas e não dá para saber a quem "he/him/she/her/they" aponta.
- `pronome_sem_referente`: nos primeiros 10 s há "he/him/she/her" sem pessoa nomeada no hook, no texto de tela ou na pergunta do host.
- `contexto_faltando`: só faz sentido para quem conhece uma referência de fora, ou depende de algo dito antes do trecho.
- `sem_payoff`: o payoff não responde ao hook, ou o hook promete algo que o clipe não entrega.
- `imagem_negativa`: nesta campanha, {CRITERIO_IMAGEM_NEGATIVA}. Só anote; nunca é motivo de rejeição.
- `marca_no_texto`: marca/patrocinador citado no hook, overlay ou título (falar é permitido; escrever na tela não).
- `patrocinio`: trecho de patrocinador, promo code, abertura/CTA do host.
- `emenda_brusca`: corte entre partes que muda o sentido ou soa quebrado.
- `outro`: qualquer outro risco real, inclusive enrolação/repetição que derrubaria a retenção (cite as unidades).

Confira também se o roteiro bate com a ficha (narrador, referentes). NÃO levante risco por duração em segundos nem por tamanho do gancho: o código mediu.

`verdict` por candidato: `ok` (sem problema relevante), `ajustar` (há anotações; corrigível com pequeno ajuste de partes, gancho ou texto) ou `rejeitar` SÓ para falha objetiva (ID inexistente, trecho que é anúncio inteiro). `risks` pode ser lista vazia. `note`: 1 frase em português com o essencial.

Responda **apenas** com JSON válido, uma revisão por candidato recebido (mesmo `id`):
```json
{"reviews": [{"id": "k001", "verdict": "ok|ajustar|rejeitar", "risks": [{"code": "pronome_sem_referente", "detail": "u0412 'he' sem nome; correção: pôr o nome no texto de tela"}], "note": "..."}]}
```

## Evidência do motor antigo
As linhas do roteiro podem ter marcas `{...}` (legenda no início da entrada) e cada candidato diz se o motor heurístico (regras de texto) também o escolheu. É evidência de energia/risada/pausa, nada além: não conta como prova de que o clipe é compreensível, e a ausência de marcas não é defeito.
