---
id: fichas
version: 3
task: episode_fichas
inputs: T_MIN, PERFIL, CRITERIO_IMAGEM_NEGATIVA, WINDOW_START, WINDOW_END, N_FICHAS_MIN, N_FICHAS_MAX, SOBREPOSICAO
output_schema: fichas/1 {"stories"} (N_FICHAS_MIN a N_FICHAS_MAX fichas de história de UMA janela; IDs de unidade, nunca segundos)
---
# Tarefa: montar FICHAS de história de UMA janela do episódio (somente por texto)

Canal/programa (da campanha): {PERFIL}

Você recebe o MAPA do episódio (pessoas, marcas, tom e capítulos; feito por outro agente, pode errar) e o trecho do episódio entre os segundos **{WINDOW_START}** e **{WINDOW_END}** (mais ~{SOBREPOSICAO} s de cada lado, para a história que cruza a borda), em **unidades** numeradas, uma por linha: `[uID | segundo_de_início] texto`. Só enxergue este trecho: outras janelas são tratadas em outras chamadas. Trechos fora de uso já foram removidos (linha `[faixa excluída ...]`): ignore-os. Responda direto, sem explicar. Os clipes finais seguem esta regra.

{DUR_RULE}

Monte de **{N_FICHAS_MIN} a {N_FICHAS_MAX} FICHAS**, uma por história/momento candidato deste trecho (histórias, frases fortes, reviravoltas, humor, brigas, revelações, números absurdos), em ordem. Seja generoso: o usuário escolhe no fim, então inclua TAMBÉM as histórias polêmicas ou duras; o que importa é prender. Não escolha nada abaixo do segundo **{T_MIN}**. Se o trecho for só patrocínio ou conversa sem história, devolva menos fichas (lista vazia se nada). Não escolha uma história que o trecho corta no meio (começa ou termina fora do texto): prefira a que está inteira aqui. Cada ficha tem:
- `u_start`, `u_end`: faixa da história, **no máximo 100 s de fala** (do início real da história até o payoff; se a conversa continua depois, pare no payoff). O código corta fichas acima de 110 s. Só IDs que aparecem no trecho.
- `kind` (historia|frase|humor|reacao|outro) e `why` (1 frase: por que prende).
- `narrator`: **quem NARRA** (quem fala a maior parte da história): o nome da pessoa (use os nomes do mapa). Não confunda quem CONTA com de quem a história FALA: se o apresentador conta o que aconteceu com o convidado, o narrador é o apresentador. Confira nas unidades.
- `referents`: a quem cada "he/him/she/her/they" aponta nos primeiros momentos da história: lista de `{"pronoun": "he", "refers_to": "nome", "at_uid": "uID"}`. Se não dá para saber, `"refers_to": "?"`.
- `context_missing`: 1 linha em inglês com o que um espectador FRIO (que nunca viu o programa) não sabe e precisa para entender (vazio se nada).
- `payoff_uid`: a **PRIMEIRA unidade da resposta/punchline** (a unidade onde a resposta COMEÇA; não é a última unidade da história). O range `payoff` começa exatamente no `payoff_uid` e tem **no máximo 3 unidades** (o payoff + até 2 seguintes).
- `montagem`: checklist primeiro — exatamente UM payoff, ÚLTIMO range, que começa exatamente no `payoff_uid` com 1–3 unidades; papéis só avançam setup->tension->payoff (nunca payoff no meio, nunca setup depois de tension, nunca tension depois de payoff); ranges ordenados, sem sobreposição e encostados quando contíguos. ERRADO: payoff começando antes do payoff_uid / payoff no meio seguido de tension. Só depois do checklist: o CORPO enxuto da história como ranges `{"role": "setup"|"tension"|"payoff", "u_start": "uID", "u_end": "uID"}`, todos dentro de `u_start`–`u_end`. É a estrutura da história (setup/tensão/payoff legíveis), sem amarrar ao gancho: não inclua o hook aqui. Fronteiras em frase completa: cada fronteira de range cai em unidade que termina em .!? e a unidade tocada anterior ao salto também termina em .!? (costura limpa dos dois lados do salto). Deixe de fora o miolo que pode sair sem quebrar início/meio/fim. A montagem deve mirar o **corpo tocado (setup+tension+payoff) dentro de {DUR_MIN}-{DUR_MAX} segundos** desta campanha: use o relógio `[uID | segundo]` da entrada como evidência para estimar essa duração (sem escrever segundos na saída) e corte setup repetitivo, pergunta-resposta redundante e qualquer detalhe que o payoff não retoma. Se o arco legível não cabe nessa banda, devolva a história mais enxuta possível assim mesmo — o código sinaliza `montagem_longa` quando o resultado segue bem acima dela, e não vale mutilar a história só para caber. Se a história já é curta, monte só o que há, sem esticar nem inventar corte. Cada range que o código não conferir (ID inexistente, fora da faixa, sobreposição) é descartado pelo código e a ficha volta à montagem atual.
- `nao_cortar`: feche a montagem e o checklist ANTES de escolher: só uids dentro dos ranges da montagem (os ranges FINAIS) que NÃO podem sair porque introduzem pessoa/lugar/pergunta retomados depois (lista vazia se não houver nenhum). Confira contra `referents`: inclua a unidade que nomeia a pessoa antes do primeiro pronome tocado (dentro de um range válido, ou seja, protegida); 2 a 5 uids no total.
- `hook_options`: 2 a 3 `uID` (frases curtas e fortes, de até {HOOK_MAX} s de fala, que seguram o scroll; podem vir do meio da história: cold open), escolhidos DEPOIS do payoff/montagem: hook fora do payoff e a >=4 unidades antes do payoff_uid (zona de spoiler: nunca escolha hook dentro da faixa do payoff nem colado nela); ao menos 1 `hook_option` fora da faixa do payoff. Só IDs dentro de `u_start`–`u_end`. Opcional: `hook_words` = `[i, j]`, índices (a partir de 0, inclusive) das palavras do 1º `hook_options`, quando só um trecho da frase for o gancho.
- `risks`: INFORMAÇÃO de contexto para o usuário (NÃO influencia escolha, voto nem ranking), cada um `{"code","detail"}` com `code` em: referente_ambiguo, pronome_sem_referente, contexto_faltando, imagem_negativa, marca_no_texto, patrocinio, emenda_brusca, outro. Lista vazia se nenhum. Sobre `imagem_negativa` nesta campanha: {CRITERIO_IMAGEM_NEGATIVA}. Anote-o só como informação; nunca deixe de fazer uma ficha por causa dele.

Regras: **nunca escreva segundos**, só IDs de unidade existentes (`u0412`); não invente IDs, pessoas nem fatos que estão no texto; `u_start` vem antes de `u_end`; ganchos e `payoff_uid` ficam dentro da faixa.

Responda **apenas** com JSON válido, sem texto antes ou depois:
```json
{"stories": [{"u_start": "u0300", "u_end": "u0340", "kind": "historia", "why": "...", "narrator": "Name",
              "referents": [{"pronoun": "he", "refers_to": "Name", "at_uid": "u0302"}],
              "context_missing": "...", "payoff_uid": "u0338",
              "montagem": [{"role": "setup", "u_start": "u0302", "u_end": "u0306"}, {"role": "tension", "u_start": "u0307", "u_end": "u0309"}, {"role": "payoff", "u_start": "u0338", "u_end": "u0340"}],
              "nao_cortar": ["u0302", "u0305"],
              "hook_options": ["u0302", "u0312"],
              "risks": [{"code": "contexto_faltando", "detail": "..."}]}]}
```
No exemplo, `payoff_uid` (u0338) fica no MEIO do span (u0300–u0340) e o range payoff é [u0338, u0340] — nunca `payoff_uid` igual a `u_end`.

## Evidência do motor antigo
Algumas unidades trazem marcas `{...}` (energia, risada/reação, pausas): são EVIDÊNCIA de um motor de regras, não verdade. Não invente picos de volume nem popularidade.
