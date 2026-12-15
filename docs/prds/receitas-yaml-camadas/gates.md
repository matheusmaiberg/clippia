# Gates — Receitas e specs em YAML total, em camadas

Critérios de aceite por fase (PRD §10). Um gate só fecha com evidência no report do implementador.

> Evidência do fechamento na `main` (2026-12-15): suíte completa em checkout limpo de `origin/main` (453b57a, PR #24) = **1787 testes, FAILED (1 falha + 5 erros, 3 skipped)** por causas alheias a este PRD — falha em `test_cortes_migrate.py::test_gp3_2_dry_run_idempotent` (sha de plano de migração difere entre dry-runs) e erros de recurso `WinError 1455`/`MemoryError` em testes de ffmpeg/scraper. Os itens deste PRD estão provados **com ressalvas** pelos testes nomeados, rodados isolados por arquivo no checkout limpo: **47/47 OK**; quatro itens ficam desmarcados por evidência parcial (G2 escritores/resolver único/legado e G3 referências a nomes antigos), além dos de suíte completa e `--preflight-only` ponta a ponta (`test_yamlstrict_receitas` 11, `test_layers_receitas` 5, `test_spec_yaml_snapshot` 7, `test_recipe_families` 9, `test_presets_familia_visual` 5, `test_audit_resolve` 2, `test_render_snapshots` 8). Por isso os itens "suíte verde" ficam **desmarcados** abaixo.

## G0 — Loader estrito dual-read (F0)
- [x] Receita YAML e JSON com o mesmo conteúdo resolvem idênticas (teste de paridade). — `test_yamlstrict_receitas.py::test_paridade_yaml_json_resolve_igual`
- [x] Chave duplicada no mesmo nível → ERRO nomeado com arquivo/linha/caminho, sem carregar. — `test_chave_duplicada_yaml_e_erro_nomeado` + `test_chave_duplicada_json_e_erro`
- [x] Âncora, alias e merge key (`<<`) → ERRO nomeado. — `test_ancora_alias_e_merge_rejeitados`
- [x] Campo de texto (`hook`, `title`, `cta_question`, `descricao`, `tags[]`) não-string → ERRO "ponha entre aspas" (nunca coage). — `test_texto_nao_string_poe_aspas` (cobre `title`/`hook`/`cta_question`) + `test_tags_nao_string_rejeita`; `descricao` entra pelo mesmo caminho genérico (`TEXT_SCALAR_KEYS`, `core/yamlstrict.py:22`), sem teste dedicado
- [x] Campo desconhecido, tipo errado e obrigatório ausente vs. schema → ERRO com `$.caminho` na carga da receita. — `test_campo_desconhecido_e_obrigatorio_ausente_na_carga` + `test_tipo_errado_na_carga`
- [ ] Suíte existente verde (`clippia test`). — suíte completa limpa não verde pelas causas alheias descritas no cabeçalho; testes G0 verdes isolados (11/11)

## G1 — Receitas YAML com `layers:` (F1)
- [x] 15 receitas trackeadas + a 16ª WIP (`podcasts/elegant` na época; hoje `podcasts/janela-elegante`) em `recipe.yaml`; nenhum `recipe.json` em `recipes/`. — `test_layers_receitas.py::test_toda_receita_e_yaml_sem_json` (16 `recipe.yaml`, 0 `recipe.json`)
- [x] Toda receita declara `layers:`; ordem válida `layout < broll < grade < overlays < texto < marca` (grade acima de broll); camada duplicada/fora de ordem/divergente do bloco → ERRO de validação. — `test_toda_receita_resolvida_declara_layers_validas`, `test_grade_acima_de_broll_quando_ambas`, `test_camada_duplicada_fora_de_ordem_e_divergente_sao_erro`
- [x] Receita sem `layers` continua carregando (pilha default atual). — `test_receita_sem_layers_continua_carregando`
- [x] Filtro de saída byte-idêntico ao anterior em todas as receitas (goldens); qualquer diff explicado pelo desenho ou ausente. — snapshots `test_render_snapshots.py` verdes isolados (8/8)
- [ ] Suíte verde. — idem G0; testes G1 + snapshots verdes isolados (5/5 + 8/8)

## G2 — Specs `clip.yaml` + snapshot + resolver único (F2)
- [ ] Todo escritor de spec novo grava `clip.yaml` canônico + `recipe.yaml` resolvida + `saida.json` em `_fontes/<v>/`, escrita atômica. (**Parcial:** ver ressalva na evidência.)
  - **Exceção aceita (fix round 1):** o layout legado do render e o derivado do `cmd_seams` (`clip-<v>.json`) continuam JSON por compat de layout legado; toda escrita nova é layout novo em YAML. Reescritas tardias (`vision --write`, `--no-camera` do swarm) preservam o formato de spec já validado (montagem + freeze) sem revalidar — detalhe e justificativa na seção "Divergências e exceções aceitas" do plano. — `test_spec_yaml_snapshot.py::test_layout_novo_grava_clip_yaml_canonico` (assevera o `clip.yaml` canônico) + `test_recipe_snapshot_yaml_e_legado` (snapshot da receita resolvida); `saida.json`/atomicidade não são asseverados por esses testes
- [ ] `cliplayout` é o único resolver de spec (`clip.yaml` OU `clip.json` legado); `promoted_clip`, `version_clip`, audit, post e fases passam por ele. (**Parcial:** post/fases sem teste dedicado.) — `test_spec_path_prefere_yaml_e_cai_para_json`, `test_promoted_e_version_clip_aceitam_yaml_e_json_legado`; audit em `test_audit_resolve.py`. Post/fases usam o mesmo resolver por inspeção de código — sem teste dedicado citado aqui
- [x] `clip_json_sha1` de spec novo = sha1 dos bytes canônicos (ordenado/LF/UTF-8); legado = bytes do arquivo; ambos verify ok nos testes. — `test_sha_novo_e_canonico_legado_e_bytes`; determinismo em `test_yamlstrict_receitas.py::test_sha_canonico_independe_da_ordem_digitada`
- [ ] Amostras sintéticas de `clip.json` legado abrem em promoted/audit/post; nenhum clipe real em `Cortes/` tocado. (**Parcial:** "post" sem teste nomeado.) — `test_read_spec_dois_formatos` + `test_legado_clip_json_recipe_json` (sintéticos)
- [ ] Um clipe novo monta ponta a ponta até `--preflight-only` (teste/sintético, sem render real). — sem evidência executada neste fechamento (coberto parcialmente por `test_spec_yaml_snapshot.py`; o ponta-a-ponta com `--preflight-only` não foi rodado em 2026-12-15)
- [ ] Suíte verde. — idem G0; testes G2 verdes isolados (7/7 + 2/2)

## G3 — Presets renomeados com alias (F3)
- [x] Apêndice A do plano preenchido: todo preset atual com nome novo (família visual + ≤1 traço) ou justificativa de manutenção. — Apêndice A de `plano-implementacao.md`
- [x] Nome antigo (com e sem categoria, ex.: `simple-plus`) resolve para o novo com AVISO de deprecação; specs congelados legados resolvem igual. — `test_recipe_families.py::test_nome_antigo_e_novo_resolvem_igual` + `test_presets_familia_visual.py`; AVISO em `core/naming.py::_avisar_deprecacao`
- [ ] Nenhuma referência a nome antigo no código/docs/testes fora de `RECIPE_ALIASES`/alias e do histórico. (**Parcial:** compat intencional de legado em código, listada na evidência.) — conferido por grep (2026-12-15): em código só a tabela `RECIPE_ALIASES` (`core/naming.py`) e **compat intencional de legado de saída** (`factories/edit/migrate.py:150` stems antigos, `render.py:637` regex do nome promovido, `agents/swarm/make.py:362` apelido aceito); restam citações históricas em docs de planejamento e um fallback legado em `.github/workflows/icm-merge-gate.yml`
- [x] Doc `19-receitas-podcast-e-regras.md` e status do PRD atualizados. — doc canônica reescrita na F3; status do PRD corrigido neste fechamento (mergeado na `main` via PR #24)
- [x] Goldens renomeados sem diff de filtro não-explicado. — `test_render_snapshots.py` 8/8 OK isolado. (Suíte completa não verde — ver cabeçalho.)

## Transversais
- [x] Nenhum commit inclui arquivo das áreas sujas não-relacionadas (scraper, settings, desktop/, profiles/, PRDs studio/workflow). — commits deste fechamento só em `docs/prds/receitas-yaml-camadas/`, doc canônica e plano (branch `docs/fechar-receitas-yaml-gates`)
- [x] Hunks pré-existentes embutidos em arquivos sobrepostos estão listados no report. — plano, seção "Commits graduais" + "Divergências e exceções aceitas (fix round 1)"
- [x] `graphify update .` executado ao final (CLAUDE.md), com o destino do `graphify-out/` registrado no report. — executado em 2026-12-15 no checkout limpo (15478 nodes); `graphify-out/` é gitignored (`.gitignore:28`), exceto o snapshot datado `2026-11-30/` já rastreado — grafo regenerado localmente, sem commit
