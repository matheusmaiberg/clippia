---
id: episode_map
version: 2
task: episode_map
inputs: T_MIN
output_schema: episode_map/2 {"chapters","people","brands","tone","stories"} (fichas de história; IDs de unidade, nunca segundos)
---
# Tarefa: MAPEAR o episódio inteiro e montar FICHAS de história (somente por texto)

Você recebe a transcrição COMPLETA de um episódio de podcast de boxe, dividida em **unidades** numeradas, uma por linha:
`[uID | segundo_de_início] texto`. Leia tudo antes de responder. O seu mapa vira o CONTEXTO FIXO de todos os agentes seguintes (quem acha clipes, crítico, árbitro): o que você errar aqui se propaga. Os clipes finais seguem esta regra.

{DUR_RULE}

O que o mapa tem:
1. `chapters`: 6 a 14 capítulos/tópicos em ordem, cada um com `title` (inglês, curto), `u_start`, `u_end` (IDs existentes), `summary` (1 a 2 frases, português) e `tone` (ex.: humor, tensão, nostalgia, polêmica, técnico). Cobrem o episódio sem sobrepor.
2. `people`: toda pessoa citada ou presente (apresentadores, convidado, lutadores, famosos), com `name` (como aparece no texto), `role` (host, guest, boxer, celebrity, other), `first_uid` (primeira unidade em que o NOME aparece escrito; confira o texto da unidade) e `notes` (quem é nesta conversa, 1 frase; marque se a referência exige conhecimento prévio do espectador).
3. `brands`: marcas, patrocinadores e casas de aposta citados, com `first_uid`. Trechos de patrocínio/promo NÃO servem para clipe.
4. `tone`: tom geral do episódio em 1 frase.
5. `stories`: 12 a 16 FICHAS, uma por história/momento candidato (histórias, frases fortes, reviravoltas, humor, brigas, revelações), em ordem do episódio. Não escolha nada abaixo do segundo **{T_MIN}** (o começo é material de exemplo) e evite patrocínio. Cada ficha tem:
   - `u_start`, `u_end`: faixa da história inteira (do início real ao fim real; 20 a 120 s de fala), `kind` (historia|frase|humor|reacao|outro) e `why` (1 frase: por que prende).
   - `narrator`: **quem NARRA** (quem fala a maior parte da história): o nome da pessoa (convidado, apresentador ou outra). Não confunda quem CONTA com de quem a história FALA: se o apresentador conta o que aconteceu com o convidado, o narrador é o apresentador. Confira nas unidades.
   - `referents`: a quem cada "he/him/she/her/they" aponta nos primeiros momentos da história: lista de `{"pronoun": "he", "refers_to": "nome", "at_uid": "uID"}`. Se não dá para saber, diga `"refers_to": "?"`.
   - `context_missing`: 1 linha em inglês com o que um espectador FRIO (que nunca ouviu o podcast) não sabe e precisa para entender (vazio se nada).
   - `hook_options`: 2 a 3 `uID` (frases curtas e fortes, de até {HOOK_MAX} s de fala, que seguram o scroll; podem vir do meio ou do fim da história: cold open). Só IDs existentes dentro de `u_start`–`u_end`. Opcional: `hook_words` = `[i, j]`, índices (a partir de 0, inclusive) das palavras do 1º `hook_options`, quando só um trecho da frase for o gancho.
   - `payoff_uid`: a unidade em que a história fecha (punchline, reviravolta, resposta).
   - `risks`: riscos de compreensão/compliance que VOCÊ vê, cada um `{"code","detail"}` com `code` em: referente_ambiguo, pronome_sem_referente, contexto_faltando, imagem_negativa, marca_no_texto, patrocinio, emenda_brusca, outro. Lista vazia se nenhum. `imagem_negativa` = mostra convidado, apresentador ou podcast de forma negativa (droga, humilhação, acusação sem lastro).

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
