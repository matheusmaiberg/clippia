# Design — Automação máxima do EP (transcrição → moments → handoff)

## Objetivo

Todo EP novo passa por um único comando (`clippia workflow run`) que:
transcreve com Whisper, monta os momentos (swarm/moments), gera a highlights
sheet visual e deixa um handoff completo para a IA relatar ao usuário onde
está tudo e como está configurado — com todas as configurações das engines
expostas em `settings/*.yaml` e refletidas no `clippia --help`.

## Estado atual (verificado)

- `workflow` (fases.json) já orquestra: download(manual) → captions →
  transcribe → units → episode_map → pool → nota → moments → gatilhos(manual)
  → clip_json/broll/preflight/render(legado swarm make) → review/post(manuais).
  `workflow run` para na primeira fase manual e nunca roda `clip-review`,
  `gatilhos-approve` nem render sem `--render`.
- `highlights_sheet` existe como API em `reference` mas NÃO é fase do
  workflow nem comando de CLI — foi gerada manualmente nos ep1/ep2 do Kazlic.
- Swarm já tem dimensionamento configurável (`--set chave=valor`,
  `campanha.json: swarm.dimensionamento`, defaults em `dimensionamento.py`)
  e grava a config efetiva em `run.json`.
- Settings globais hoje: `paths.yaml`, `campaigns.yaml`, `naming.yaml`,
  `scraper.yaml`. Whisper (modelo/threads/block) e sheets (per_minute) são
  flags/defaults de código, não vivem em `settings/`.
- O `--help` raiz lista comandos, mas vários (`download-episode`,
  `transcribe`, `units`, `align`, `clip`, `render`) só aparecem via
  `workflow`; o usuário não descobre flags das engines por ali.

## Arquitetura (4 fases, mesma branch)

### Fase A — Highlights como fase do workflow

- Nova fase `highlights` em `fases.json`, após `moments`, automática
  (não-manual), comando `clippia highlights --campaign {campaign} --episode {episode}`.
- Novo comando `highlights` (factory `reference` ou `stages`): resolve o
  vídeo do episódio em `bruto/` (único vídeo; ambíguo → erro nomeando os
  candidatos, nunca chuta), roda `highlights_sheet(video, transcricao/audio,
  per_minute=<config>)` e grava `highlights-ep<N>.jpg/.json` **ou**
  `highlights.jpg/.json` quando há um só episódio — convenção: nome
  sufixado quando a campanha tem 2+ lives em `fontes.yaml`, senão o par
  base. Nunca escreve em `bruto/`.
- `precisa`: `documentos/moments.md` (ou a transcrição `{ep}.json`? Não —
  moments é a prova de que o pipeline visual faz sentido; mas vídeo sem
  moments ainda pode ter highlights úteis... Decisão: `precisa` = vídeo em
  `bruto/*` + transcrição do EP; a fase roda mesmo se moments falhar, porque
  é insumo de garimpo visual independente.)
- Idempotência: se `highlights*.json` já existe e é mais novo que o vídeo,
  a fase conta como pronta pelo mecanismo existente do workflow (gera/precisa).

### Fase B — Handoff do EP (`ep-handshake`)

- Ao fim de `workflow run` (e exposto como comando próprio `clippia handoff-ep`),
  gravar `<campanha>/documentos/handoff-<ep>.md` (atômico, determinístico)
  contendo:
  1. **Onde está tudo**: caminhos absolutos de bruto, transcrição (json/srt/txt/wav),
     units, run do swarm (pasta + fases existentes/faltantes), moments.json,
     moments.md, highlights jpg/json, e o estado de cada fase do workflow.
  2. **Como foi configurado**: valores efetivos resolvidos — Whisper
     (modelo, threads, block), swarm (dimensionamento completo, t_min,
     provider, session-limit), sheets (per_minute, modo top-K/per-minute),
     cada um com a fonte (settings arquivo:chave, campanha.json, default, CLI).
     Idioma do handoff: **inglês** (decisão do usuário, 2026-12-27) — o md e a
     mensagem de retorno são em inglês, igual ao texto de tela dos clipes.
  3. **O que dá para mudar**: tabela nome → efeito → onde muda (arquivo:chave
     ou flag) — incluindo flags que hoje só existem em código.
  4. **Próximos passos para o usuário**: comandos exatos (gatilhos-approve é
     do usuário; escolher ids no moments.md; workflow make; Concat).
- Saída `--json` compacta do comando com `dados.{handoff, achados, config}`
  para a IA reportar sem ler o md inteiro.

### Fase C — Config global das engines em `settings/`

- Novo `settings/engines.yaml` (schema `clippia/engines/1`):
  - `whisper: {model, threads, batched, block_s}` — defaults do `transcribe`
    (CLI continua vencendo quando passa flag explícita).
  - `sheets: {highlights_per_minute, highlights_top_k, contact_every_s, contact_window_s}`
    — consumido por `highlights` e passível de uso futuro no contact_sheets.
  - `swarm:` apenas documenta a precedência existente (CLI `--set` >
    `campanha.json` > defaults do código) — sem mover a fonte de verdade do
    dimensionamento, que já funciona e está testada.
- Leitura via `core.settings` (padrão existente); chave inválida → erro
  nomeado; arquivo ausente → defaults atuais (compatibilidade total).

### Fase D — Help completo e honesto

- `clippia --help` passa a listar TODOS os comandos registrados (incluindo
  os hoje escondidos: download-episode, transcribe, units, align, clip,
  render, highlights, handoff-ep), agrupados por família (coleta, IA/moments,
  clipes, postagem, assets, utilitários), uma linha por comando.
- Cada `--help` de subcomando ganha, onde faltar, a fonte da config
  (ex.: "default: settings/engines.yaml whisper.model").
- Teste de regressão: conjunto de comandos do help == conjunto registrado
  no CLI (nenhum comando some em silêncio de novo).

## Restrições invioláveis (regras do repo)

- `bruto/` somente leitura; nada de escrita lá. Saídas só nos diretórios de
  `settings/paths.yaml`.
- IA nunca roda `clip-review` nem `gatilhos-approve` (só o usuário);
  `workflow` continua parando nas fases manuais.
- Upload/dry-run de postagem continua exigindo OK do usuário.
- Sem dependência nova; escrita atômica via `core.atomicio`; testes da raiz
  do repo/worktree com `python -m pytest` (nunca o binário `clippia` para
  validar código da branch).
- Branch `feat/sheets-avancadas`: commits semânticos por fase; push/PR/merge
  só com OK explícito do usuário.

## Fora de escopo

- Orquestrar o Concat (MCP do editor) dentro do `workflow run`.
- Auto-upload/publicação sem confirmação.
- Mudar o algoritmo do swarm ou do Whisper (só defaults/config).

## Critério de pronto

1. EP novo: `clippia workflow run --campaign <c> --episode <ep>` leva de
   `bruto/` até moments + highlights + handoff sem intervenção, parando só
   nas fases manuais já existentes.
