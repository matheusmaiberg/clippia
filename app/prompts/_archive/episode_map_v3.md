---
id: episode_map
version: 3
task: episode_map
inputs: T_MIN, PERFIL, CRITERIO_IMAGEM_NEGATIVA
output_schema: episode_map/2 {"chapters","people","brands","tone","stories"} (fichas de história; IDs de unidade, nunca segundos)
---
# Tarefa: MAPEAR o episódio inteiro e montar FICHAS de história (somente por texto)

Canal/programa (da campanha): {PERFIL}

Você recebe a transcrição COMPLETA do episódio, dividida em **unidades** numeradas, uma por linha: `[uID | segundo_de_início] texto`. Trechos fora de uso (antes do ponto de partida da campanha ou anúncios) já foram removidos e aparecem como uma linha `[faixa excluída ...]`: ignore-os. Leia tudo antes de responder. O seu mapa vira o CONTEXTO FIXO de todos os agentes seguintes (quem acha clipes, crítico, árbitro): o que você errar aqui se propaga. Os clipes finais seguem esta regra.

{DUR_RULE}

O que o mapa tem:
1. `chapters`: 6 a 14 capítulos/tópicos em ordem, cada um com `title` (inglês, curto), `u_start`, `u_end` (IDs existentes), `summary` (1 a 2 frases, português) e `tone` (ex.: humor, tensão, nostalgia, polêmica, técnico). Cobrem o episódio sem sobrepor.
2. `people`: toda pessoa citada ou presente (apresentadores, convidado, outras pessoas, famosos), com `name` (como aparece no texto), `role` (host, guest, other, celebrity), `first_uid` (primeira unidade em que o NOME aparece escrito; confira o texto da unidade) e `notes` (quem é nesta conversa, 1 frase; marque se a referência exige conhecimento prévio do espectador).
3. `brands`: marcas e patrocinadores citados, com `first_uid`.
4. `tone`: tom geral do episódio em 1 frase.
5. `stories`: 14 a 20 FICHAS, uma por história/momento candidato (histórias, frases fortes, reviravoltas, humor, brigas, revelações, números absurdos), em ordem do episódio. Seja generoso: o usuário escolhe no fim, então inclua TAMBÉM as histórias polêmicas ou duras; o que importa é prender. Não escolha nada abaixo do segundo **{T_MIN}**. Cada ficha tem:
   - `u_start`, `u_end`: faixa da história, **no máximo 100 s de fala** (do início real da história até o payoff; se a conversa continua depois, pare no payoff). O código corta fichas acima de 110 s.
   - `kind` (historia|frase|humor|reacao|outro) e `why` (1 frase: por que prende).
   - `narrator`: **quem NARRA** (quem fala a maior parte da história): o nome da pessoa. Não confunda quem CONTA com de quem a história FALA: se o apresentador conta o que aconteceu com o convidado, o narrador é o apresentador. Confira nas unidades.
   - `referents`: a quem cada "he/him/she/her/they" aponta nos primeiros momentos da história: lista de `{"pronoun": "he", "refers_to": "nome", "at_uid": "uID"}`. Se não dá para saber, `"refers_to": "?"`.
   - `context_missing`: 1 linha em inglês com o que um espectador FRIO (que nunca viu o programa) não sabe e precisa para entender (vazio se nada).
   - `hook_options`: 2 a 3 `uID` (frases curtas e fortes, de até {HOOK_MAX} s de fala, que seguram o scroll; podem vir do meio ou do fim da história: cold open). Só IDs existentes dentro de `u_start`–`u_end`. Opcional: `hook_words` = `[i, j]`, índices (a partir de 0, inclusive) das palavras do 1º `hook_options`, quando só um trecho da frase for o gancho.
   - `payoff_uid`: a unidade em que a história fecha (punchline, reviravolta, resposta).
   - `risks`: INFORMAÇÃO de contexto para o usuário (NÃO influencia escolha, voto nem ranking), cada um `{"code","detail"}` com `code` em: referente_ambiguo, pronome_sem_referente, contexto_faltando, imagem_negativa, marca_no_texto, patrocinio, emenda_brusca, outro. Lista vazia se nenhum. Sobre `imagem_negativa` nesta campanha: {CRITERIO_IMAGEM_NEGATIVA}. Anote-o só como informação; nunca deixe de fazer uma ficha por causa dele.

Regras: **nunca escreva segundos**, só IDs de unidade existentes (`u0412`); não invente IDs, pessoas nem fatos que não estão no texto; `u_start` vem antes de `u_end`; ganchos e `payoff_uid` ficam dentro da faixa.

Responda **apenas** com JSON válido, sem texto antes ou depois:
```json
{"chapters": [{"title": "...", "u_start": "u0001", "u_end": "u0100", "summary": "...", "tone": "..."}],
 "people": [{"name": "...", "role": "guest", "first_uid": "u0003", "notes": "..."}],
 "brands": [{"name": "...", "first_uid": "u0200"}],
 "tone": "...",
 "stories": [{"u_start": "u0300", "u_end": "u0340", "kind": "historia", "why": "...", "narrator": "Name",
              "referents": [{"pronoun": "he", "refers_to": "Name", "at_uid": "u0302"}],
              "context_missing": "...", "hook_options": ["u0338", "u0312"], "payoff_uid": "u0340",
              "risks": [{"code": "contexto_faltando", "detail": "..."}]}]}
```

## Evidência do motor antigo
Algumas unidades trazem marcas `{...}` e a entrada tem cabeçalhos `### Capítulo do YouTube` (a legenda vem no início da entrada). São EVIDÊNCIA de um motor de regras, não verdade: use para decidir onde há energia, risada/reação, histórias e pausas, e para alinhar seus capítulos aos do YouTube quando fizer sentido. Não invente picos de volume nem popularidade: esses dados não existem.
