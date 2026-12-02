---
id: episode_map
version: 1
task: episode_map
inputs: T_MIN
output_schema: episode_map/1 {"chapters","people","brands","tone","candidates"} (IDs de unidade, nunca segundos)
---
# Tarefa: MAPEAR o episódio inteiro (somente por texto)

Você recebe a transcrição COMPLETA de um episódio de podcast de boxe, dividida em **unidades** numeradas, uma por linha:
`[uID | segundo_de_início] texto`. Leia tudo antes de responder e devolva um mapa que outros agentes vão usar para achar clipes curtos (Shorts de 25 a 45 s).

O que o mapa tem:
1. `chapters`: 6 a 14 capítulos/tópicos em ordem, cada um com `title` (inglês, curto), `u_start`, `u_end` (IDs existentes), `summary` (1 a 2 frases, português) e `tone` (ex.: humor, tensão, nostalgia, polêmica, técnico). Os capítulos cobrem o episódio sem sobrepor.
2. `people`: toda pessoa citada ou presente (apresentadores, convidado, lutadores, famosos), com `name` (como aparece no texto), `role` (host, guest, boxer, celebrity, other), `first_uid` (primeira unidade em que é citada) e `notes` (quem é nesta conversa, em 1 frase; marque se a referência exige conhecimento prévio do espectador).
3. `brands`: marcas, patrocinadores e casas de aposta citados, com `first_uid` (ex.: casa de apostas). Trechos de patrocínio/promo NÃO servem para clipe.
4. `tone`: tom geral do episódio em 1 frase.
5. `candidates`: 12 a 20 momentos candidatos AMPLOS (histórias, frases fortes, reviravoltas, humor, brigas, revelações), cada um com `u_start`, `u_end` (faixa generosa, 20 a 120 s), `why` (1 frase) e `kind` (historia|frase|humor|reacao|outro). Não escolha nada abaixo do segundo **{T_MIN}** (o começo do episódio é material de exemplo). Evite patrocínio.

Regras: **nunca escreva segundos**, só IDs de unidade existentes (`u0412`); não invente IDs, pessoas nem fatos que não estão no texto; `u_start` vem antes de `u_end`.

Responda **apenas** com JSON válido, sem texto antes ou depois:
```json
{"chapters": [{"title": "...", "u_start": "u0001", "u_end": "u0100", "summary": "...", "tone": "..."}],
 "people": [{"name": "...", "role": "guest", "first_uid": "u0003", "notes": "..."}],
 "brands": [{"name": "...", "first_uid": "u0200"}],
 "tone": "...",
 "candidates": [{"u_start": "u0300", "u_end": "u0340", "why": "...", "kind": "historia"}]}
```

## Evidência do motor antigo
Algumas unidades trazem marcas `{...}` e a entrada tem cabeçalhos `### Capítulo do YouTube` (a legenda vem no início da entrada). São EVIDÊNCIA de um motor de regras, não verdade: use para decidir onde há energia, risada/reação, histórias e pausas, e para alinhar seus capítulos aos do YouTube quando fizer sentido. Não invente picos de volume nem popularidade: esses dados não existem.
