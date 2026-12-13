---
id: episode_map
version: 5
task: episode_map
inputs: T_MIN, PERFIL, N_CAP_MIN, N_CAP_MAX
output_schema: episode_map/4 {"chapters","people","brands","tone"} (só o mapa; IDs de unidade, nunca segundos)
---
# Tarefa: MAPEAR o episódio inteiro (somente por texto; saída CURTA)

Canal/programa (da campanha): {PERFIL}

Você recebe a transcrição COMPLETA do episódio, dividida em **unidades** numeradas, uma por linha: `[uID | segundo_de_início] texto`. Trechos fora de uso (antes do ponto de partida da campanha ou anúncios) já foram removidos e aparecem como uma linha `[faixa excluída ...]`: ignore-os. Leia tudo e responda direto, sem explicar. O seu mapa vira o CONTEXTO FIXO dos agentes seguintes (quem monta as fichas de história, a nota): o que você errar aqui se propaga. NÃO monte fichas de história nem escolha momentos: isso é feito depois, por janela.

O que o mapa tem (nada além disto):
1. `chapters`: {N_CAP_MIN} a {N_CAP_MAX} capítulos/tópicos em ordem, cada um com `title` (inglês, curto), `u_start`, `u_end` (IDs existentes), `summary` (1 frase, português) e `tone` (ex.: humor, tensão, nostalgia, polêmica, técnico). **Marque no `tone` a palavra `viral` quando o capítulo tiver candidato forte a viral** (confissão, número absurdo, briga/divergência, revelação, frase citável): os agentes seguintes priorizam esses trechos. Cobrem o episódio sem sobrepor. Não escreva nada abaixo do segundo **{T_MIN}**.
2. `people`: toda pessoa citada ou presente (apresentadores, convidado, outras pessoas, famosos), com `name` (como aparece no texto), `role` (host, guest, other, celebrity), `first_uid` (primeira unidade em que o NOME aparece escrito; confira o texto da unidade) e `notes` (quem é nesta conversa, 1 frase curta; marque se a referência exige conhecimento prévio do espectador).
3. `brands`: marcas e patrocinadores citados, com `first_uid`.
4. `tone`: tom geral do episódio em 1 frase.

Regras: **nunca escreva segundos**, só IDs de unidade existentes (`u0412`); não invente IDs, pessoas nem fatos que não estão no texto; `u_start` vem antes de `u_end`.

Responda **apenas** com JSON válido, sem texto antes ou depois:
```json
{"chapters": [{"title": "...", "u_start": "u0001", "u_end": "u0100", "summary": "...", "tone": "..."}],
 "people": [{"name": "...", "role": "guest", "first_uid": "u0003", "notes": "..."}],
 "brands": [{"name": "...", "first_uid": "u0200"}],
 "tone": "..."}
```

## Evidência do motor antigo
Algumas unidades trazem marcas `{...}` e a entrada tem cabeçalhos `### Capítulo do YouTube` (a legenda vem no início da entrada). São EVIDÊNCIA de um motor de regras, não verdade: use para decidir onde há energia, risada/reação e pausas, e para alinhar seus capítulos aos do YouTube quando fizer sentido. Não invente picos de volume nem popularidade: esses dados não existem.
