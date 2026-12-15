# Gates — Receitas e specs em YAML total, em camadas

Critérios de aceite por fase (PRD §10). Um gate só fecha com evidência no report do implementador.

## G0 — Loader estrito dual-read (F0)
- [ ] Receita YAML e JSON com o mesmo conteúdo resolvem idênticas (teste de paridade).
- [ ] Chave duplicada no mesmo nível → ERRO nomeado com arquivo/linha/caminho, sem carregar.
- [ ] Âncora, alias e merge key (`<<`) → ERRO nomeado.
- [ ] Campo de texto (`hook`, `title`, `cta_question`, `descricao`, `tags[]`) não-string → ERRO "ponha entre aspas" (nunca coage).
- [ ] Campo desconhecido, tipo errado e obrigatório ausente vs. schema → ERRO com `$.caminho` na carga da receita.
- [ ] Suíte existente verde (`clippia test`).

## G1 — Receitas YAML com `layers:` (F1)
- [ ] 15 receitas trackeadas + `podcasts/elegant` em `recipe.yaml`; nenhum `recipe.json` em `recipes/`.
- [ ] Toda receita declara `layers:`; ordem válida `layout < broll < grade < overlays < texto < marca` (grade acima de broll); camada duplicada/fora de ordem/divergente do bloco → ERRO de validação.
- [ ] Receita sem `layers` continua carregando (pilha default atual).
- [ ] Filtro de saída byte-idêntico ao anterior em todas as receitas (goldens); qualquer diff explicado pelo desenho ou ausente.
- [ ] Suíte verde.

## G2 — Specs `clip.yaml` + snapshot + resolver único (F2)
- [ ] Todo escritor de spec novo grava `clip.yaml` canônico + `recipe.yaml` resolvida + `saida.json` em `_fontes/<v>/`, escrita atômica.
  - **Exceção aceita (fix round 1):** o layout legado do render e o derivado do `cmd_seams` (`clip-<v>.json`) continuam JSON por compat de layout legado; toda escrita nova é layout novo em YAML. Reescritas tardias (`vision --write`, `--no-camera` do swarm) preservam o formato de spec já validado (montagem + freeze) sem revalidar — detalhe e justificativa na seção "Divergências e exceções aceitas" do plano.
- [ ] `cliplayout` é o único resolver de spec (`clip.yaml` OU `clip.json` legado); `promoted_clip`, `version_clip`, audit, post e fases passam por ele.
- [ ] `clip_json_sha1` de spec novo = sha1 dos bytes canônicos (ordenado/LF/UTF-8); legado = bytes do arquivo; ambos verify ok nos testes.
- [ ] Amostras sintéticas de `clip.json` legado abrem em promoted/audit/post; nenhum clipe real em `Cortes/` tocado.
- [ ] Um clipe novo monta ponta a ponta até `--preflight-only` (teste/sintético, sem render real).
- [ ] Suíte verde.

## G3 — Presets renomeados com alias (F3)
- [ ] Apêndice A do plano preenchido: todo preset atual com nome novo (família visual + ≤1 traço) ou justificativa de manutenção.
- [ ] Nome antigo (com e sem categoria, ex.: `simple-plus`) resolve para o novo com AVISO de deprecação; specs congelados legados resolvem igual.
- [ ] Nenhuma referência a nome antigo no código/docs/testes fora de `RECIPE_ALIASES`/alias e do histórico.
- [ ] Doc `19-receitas-podcast-e-regras.md` e status do PRD atualizados.
- [ ] Suíte verde; goldens renomeados sem diff de filtro não-explicado.

## Transversais
- [ ] Nenhum commit inclui arquivo das áreas sujas não-relacionadas (scraper, settings, desktop/, profiles/, PRDs studio/workflow).
- [ ] Hunks pré-existentes embutidos em arquivos sobrepostos estão listados no report.
- [ ] `graphify update .` executado ao final (CLAUDE.md), com o destino do `graphify-out/` registrado no report.
