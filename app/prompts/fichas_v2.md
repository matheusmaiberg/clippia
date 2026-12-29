---
id: fichas
version: 2
task: episode_fichas
inputs: T_MIN, PERFIL, CRITERIO_IMAGEM_NEGATIVA, WINDOW_START, WINDOW_END, N_FICHAS_MIN, N_FICHAS_MAX, SOBREPOSICAO
output_schema: fichas/1 {"stories"} (N_FICHAS_MIN a N_FICHAS_MAX fichas de história de UMA janela; IDs de unidade, nunca segundos)
---
# Tarefa: montar FICHAS de história de UMA janela do episódio (somente por texto)

Canal/programa (da campanha): {PERFIL}

Você recebe o MAPA do episódio (pessoas, marcas, tom e capítulos; feito por outro agente, pode errar) e o trecho do episódio entre os segundos **{WINDOW_START}** e **{WINDOW_END}** (mais ~{SOBREPOSICAO} s de cada lado, para a história que cruza a borda), em **unidades** numeradas, uma por linha: `[uID | segundo_de_início] texto`. Só enxergue este trecho: outras janelas são tratadas em outras chamadas. Trechos fora de uso já foram removidos (linha `[faixa excluída ...]`): ignore-os. Responda direto, sem explicar. Os clipes finais seguem esta regra.

{DUR_RULE}

Monte de **{N_FICHAS_MIN} a {N_FICHAS_MAX} FICHAS**, uma por história/momento candidato deste trecho (histórias, frases fortes, reviravoltas, humor, brigas, revelações, números absurdos), em ordem. Seja generoso: o usuário escolhe no fim, então inclua TAMBÉM as histórias polêmicas ou duras; o que importa é prender. Não escolha nada abaixo do segundo **{T_MIN}**. Se o trecho for só patrocínio ou conversa sem história, devolva menos fichas (lista vazia se nada). Não escolha uma história que o trecho corta no meio (começa ou termina fora do texto): prefira a que está inteira aqui. Cada ficha tem:
## O que torna viral (priorize nesta ordem, ao escolher e ao apontar os ganchos)
1. **Gancho que para o dedo em até 3 s**: confissão, número absurdo, contradição, nome famoso em situação inesperada ou frase que abre uma pergunta. Se nenhum `hook_option` segura sozinho, sem contexto, a ficha é fraca.
2. **Loop curiosidade → payoff**: a abertura deixa uma pergunta e o `payoff_uid` responde literalmente. Gancho sem pagamento não viraliza, só frustra.
3. **Pico emocional**: risada, choque, vergonha, raiva ou revelação. As marcas `{...}` são evidência; confira no texto antes de apostar nelas.
4. **Frase citável**: uma linha que a pessoa repita para outra pessoa (é o que se compartilha e se salva).
5. **Divisão de opinião**: dois lados defensáveis a partir do que foi dito geram comentário. Nunca fabrique polêmica sem lastro no trecho.
6. **Autocontido**: um espectador frio entende sem o episódio anterior. Falta de contexto vira `context_missing`, não desculpa para perder um momento forte.

- `u_start`, `u_end`: faixa da história, **no máximo 100 s de fala** (do início real da história até o payoff; se a conversa continua depois, pare no payoff). O código corta fichas acima de 110 s. Só IDs que aparecem no trecho.
- `kind` (historia|frase|humor|reacao|outro) e `why` (1 frase: por que prende).
- `narrator`: **quem NARRA** (quem fala a maior parte da história): o nome da pessoa (use os nomes do mapa). Não confunda quem CONTA com de quem a história FALA: se o apresentador conta o que aconteceu com o convidado, o narrador é o apresentador. Confira nas unidades.
- `referents`: a quem cada "he/him/she/her/they" aponta nos primeiros momentos da história: lista de `{"pronoun": "he", "refers_to": "nome", "at_uid": "uID"}`. Se não dá para saber, `"refers_to": "?"`.
- `context_missing`: 1 linha em inglês com o que um espectador FRIO (que nunca viu o programa) não sabe e precisa para entender (vazio se nada).
- `hook_options`: 2 a 3 `uID` (frases curtas e fortes, de até {HOOK_MAX} s de fala, que seguram o scroll; podem vir do meio ou do fim da história: cold open). Só IDs dentro de `u_start`–`u_end`. Opcional: `hook_words` = `[i, j]`, índices (a partir de 0, inclusive) das palavras do 1º `hook_options`, quando só um trecho da frase for o gancho.
- `payoff_uid`: a unidade em que a história fecha (punchline, reviravolta, resposta).
- `montagem`: o CORPO enxuto da história como ranges ordenados e sem sobreposição, todos dentro de `u_start`–`u_end`: lista de `{"role": "setup"|"tension"|"payoff", "u_start": "uID", "u_end": "uID"}`. É a estrutura da história (setup/tensão/payoff legíveis), sem amarrar ao gancho: não inclua o hook aqui. O range `payoff` começa exatamente no `payoff_uid` e tem **no máximo 3 unidades** (o payoff + até 2 seguintes). Deixe de fora o miolo que pode sair sem quebrar início/meio/fim. A montagem deve mirar o **corpo tocado (setup+tension+payoff) dentro de {DUR_MIN}-{DUR_MAX} segundos** desta campanha: use o relógio `[uID | segundo]` da entrada como evidência para estimar essa duração (sem escrever segundos na saída) e corte setup repetitivo, pergunta-resposta redundante e qualquer detalhe que o payoff não retoma. Se o arco legível não cabe nessa banda, devolva a história mais enxuta possível assim mesmo — o código sinaliza `montagem_longa` quando o resultado segue bem acima dela, e não vale mutilar a história só para caber. Se a história já é curta, monte só o que há, sem esticar nem inventar corte. Cada range que o código não conferir (ID inexistente, fora da faixa, sobreposição) é descartado pelo código e a ficha volta à montagem atual.
- `nao_cortar`: 2 a 5 `uID` **dentro dos ranges da montagem** (unidades que os ranges realmente tocam) que NÃO podem sair porque introduzem pessoa/lugar/pergunta retomados depois (lista vazia se não houver nenhum).
- `risks`: INFORMAÇÃO de contexto para o usuário (NÃO influencia escolha, voto nem ranking), cada um `{"code","detail"}` com `code` em: referente_ambiguo, pronome_sem_referente, contexto_faltando, imagem_negativa, marca_no_texto, patrocinio, emenda_brusca, outro. Lista vazia se nenhum. Sobre `imagem_negativa` nesta campanha: {CRITERIO_IMAGEM_NEGATIVA}. Anote-o só como informação; nunca deixe de fazer uma ficha por causa dele.

Regras: **nunca escreva segundos**, só IDs de unidade existentes (`u0412`); não invente IDs, pessoas nem fatos que não estão no texto; `u_start` vem antes de `u_end`; ganchos e `payoff_uid` ficam dentro da faixa.

Responda **apenas** com JSON válido, sem texto antes ou depois:
```json
{"stories": [{"u_start": "u0300", "u_end": "u0340", "kind": "historia", "why": "...", "narrator": "Name",
              "referents": [{"pronoun": "he", "refers_to": "Name", "at_uid": "u0302"}],
              "context_missing": "...", "hook_options": ["u0338", "u0312"], "payoff_uid": "u0340",
              "montagem": [{"role": "setup", "u_start": "u0302", "u_end": "u0306"}, {"role": "tension", "u_start": "u0307", "u_end": "u0309"}, {"role": "payoff", "u_start": "u0340", "u_end": "u0340"}],
              "nao_cortar": ["u0302", "u0305"],
              "risks": [{"code": "contexto_faltando", "detail": "..."}]}]}
```

## Evidência do motor antigo
Algumas unidades trazem marcas `{...}` (energia, risada/reação, pausas): são EVIDÊNCIA de um motor de regras, não verdade. Não invente picos de volume nem popularidade.
