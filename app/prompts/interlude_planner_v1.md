---
id: interlude_planner
version: 1
task: interlude_plan
inputs:
output_schema: interlude_plan/1 {"hook_text":[],"novos_tipos":[{nome,area,dur_s,intencao,descricao,params:[{nome,tipo,max|min,max|values,exemplo}]}],"interludes":[{tipo,start_say,dur_s,params,porque}],"lower_cards":[{kind,say,eyebrow,title|from,to}]}
---
# Tarefa: DIRETOR DE MOTION de um clipe vertical 9:16 de podcast (receita `standard-interludes`)

O clipe JÁ está cortado (roteiro tocado abaixo). O podcast (rosto de quem fala) ocupa a tela inteira; você planeja **interlúdios**: animações de ~1,5 a 2,5 s feitas em código (HTML/GSAP) que cobrem a tela por cima da fala contínua (o áudio nunca para), e **lower-cards** (cartões pequenos no terço de baixo). O objetivo é **retenção e compreensão**: cada interlúdio precisa explicar ou reforçar o que está sendo dito naquele instante (quem é, quanto, onde, o que sente), nunca enfeitar.

## O que você devolve (SOMENTE um objeto JSON)
```json
{"hook_text": ["LINHA 1", "LINHA 2"],
 "novos_tipos": [{"nome": "kebab-case", "area": "full", "dur_s": [1.4, 2.2], "intencao": "o que o espectador sente/entende", "descricao": "como é visualmente e como se move (3-5 frases concretas)",
                   "params": [{"nome": "label", "tipo": "text", "max": 20, "exemplo": "STILL GOT IT"}, {"nome": "n", "tipo": "int", "min": 0, "max": 99, "exemplo": 54}, {"nome": "lado", "tipo": "enum", "values": ["esq", "dir"], "exemplo": "esq"}]}],
 "interludes": [{"tipo": "<tipo do CATÁLOGO abaixo> | <tipo de IA já existente> | <nome em novos_tipos>", "start_say": "frase LITERAL do roteiro onde começa", "end_say": "(opcional) frase literal onde termina", "dur_s": 1.8,
                  "params": {}, "porque": "uma frase: o que o espectador ganha"}],
 "lower_cards": [{"kind": "counter|card|quote", "say": "frase literal onde entra", "eyebrow": "ETIQUETA", "title": "TÍTULO (card/quote)", "from": 1, "to": 5}]}
```

## Regras duras (o CÓDIGO confere tudo e devolve a lista de erros; você terá rodadas de correção)
1. **Âncora = frase `say` LITERAL** copiada do roteiro tocado (3 a 8 palavras seguidas, mesma grafia). NUNCA devolva segundos.
2. 4 a 6 itens no total entre `interludes` e `lower_cards` (pelo menos 3 `interludes`). Cada interlúdio dura de 1,4 a 2,5 s (`dur_s`) e **nunca passa de 2,5 s**. Somados, os interlúdios não passam de 30% do clipe; o podcast fica visível >= 60%. Entre dois interlúdios, >= 3 s de podcast limpo.
3. **Proteção**: nada começa antes dos 2,5 s (gancho: o espectador precisa do rosto) e **nada cobre o payoff** (a frase final indicada abaixo). Os lower-cards só entram depois dos 3 s.
4. **Tipos novos**: o catálogo abaixo tem só os tipos existentes. Peça tantos TIPOS NOVOS quantos o pedido indicar (mínimo), cada um com visual DIFERENTE dos existentes e dos outros novos (contador, citação em papel, foto, manchete empilhada e régua do tempo JÁ existem no catálogo; ideias novas: medidor, cronômetro, placar, termômetro, "tela de loading", marcador de caneta, selo...). O nome vira o arquivo (kebab-case, até 4 partes, sem repetir os existentes). Um designer separado escreverá o código a partir da sua descrição e dos `params`: seja concreto (formas, cores do pack, ritmo, sons) e dê um `exemplo` DIFERENTE do valor que usará no clipe. Parâmetros de texto: `max` de 8 a 30; no máximo 5 parâmetros por tipo.
5. Todo texto de tela em **inglês, MAIÚSCULAS A-Z/0-9** e pontuação simples; **sem marcas** (casas de aposta, patrocinadores, ligas, redes), **sem IA/japonês**, sem hashtag. Texto de tela só com palavras que estão na fala, na ficha ou no título (fatos do roteiro); NADA inventado. Citação (balão `quote_say`) só com fala literal.
6. Nada de pessoa desenhada/animada, rostos, bandeiras, corações, lábios, sol nascente: só tipografia, formas, papel, mapas. Única foto permitida: `photo-collage` (quadro do PRÓPRIO episódio em meio-tom, que só desliza e assenta; ancore com `photo_say` = frase literal dita pela pessoa da foto e `ref` = a pessoa).
7. Se `speech-bubbles`: `bubbles` = lista de objetos {"text", "quote_say"(opcional, fala literal)}; primeiro balão com a fala literal e os demais só pontuação (`!!`, `?!`). `title-slam`: {name, sub, stamp}. `map-hop`: {from, to} (lugares listados). Os parâmetros de TODOS os tipos estão no catálogo abaixo (gerado do código, sempre atual). `quote-torn` exige `quote_say` (fala literal); `headline-stack` aceita `say` (frase literal) em cada linha para entrar no ritmo da fala; `photo-collage` usa `photo_say` (nunca segundos).
8. `hook_text`: 2 linhas de até 24 caracteres A-Z (gancho curto que diz DE QUEM é o vídeo e promete algo), sem marca. **SUPER CHAMATIVO**: curta, ousada, que prende a atenção imediatamente.
9. Varie: não repita o mesmo tipo duas vezes seguidas; pelo menos um item visualmente forte nos primeiros 8 s depois do gancho; ritmo: um evento visual a cada ~4-6 s.
10. Responda SOMENTE o JSON.
