# PRD — Reparo e centralização da arquitetura Clippia

**Arquivo:** `docs/prds/nome-prd.md`  
**Status:** proposto / faseamento inicial  
**Origem:** elicitação `@elicitacao` sobre problemas da arquitetura atual + plano de reparo e centralização viável  
**Docs connector:** skill `docs` carregada; nenhum conector `docs` presente; arquivo Markdown local.  
**Execução:** nenhuma; **não implementar ainda**. Nada modificado além deste PRD.  

---

## 1. Contexto

Clippia é CLI Python (`clippia`, `python>=3.12`, PyYAML), arquitetura `app/cli -> app/factories -> app/core`, factories descobertas, `app/prompts`, `settings/*.yaml`, campanhas `Cortes/<influenciador>/<campanha>` + legado `content`, `bruto/`, `documentos/`, `transcricao/`, `cortes/C##/`, `_fontes/`, `.clippia/`, `AGENTS.md`/`CLAUDE.md`/skills, `app/ARCHITECTURE.md`, `docs/planejamento`, `docs/estilo`, `graphify-out/`.

Elicitação subagente só-leitura (`ses_dbe438f93ffe9mrZBbNRlXyidA`) + verificação adicional concluiu: o projeto **já criou fonte única**, mas **implementação, docstrings, settings, legacy e hard rules divergem**. Não rodou `clippia test`, testes que escrevem, render, `graphify update`, nem modificou nada.

**Fio original pendente:** proposta de em vez de `C01`, travar cada pasta em `Momento`, pasta relativa a momento e `moments.json` na base da campanha. **Não aprovada**; colide com `C##`/`cortes/C##`. Ver §11.

## 2. Problema

Arquitetura tem **fontes duplicadas**, **regra dura fragmentada**, **strings cravadas vs `settings/*.yaml`**, **paths/legacy/cache colidindo**, **schema não centralizado**, **CLI defaults espalhados**, **docs drift**, **pequenas inversões de dependência**, sem quebrar o que já funciona.

Principais:

1. `campanha.json` **dual-read** + merge incompleto: `app/core/campaign_cfg.py` lê `c.root/"campanha.json"` e `FilePolicy`, mas mescla poucos campos; `Campaign.config` usa `.clippia/` senão raiz.
2. Política espalhada: `CampaignPolicy`, `campaign_cfg`, `compliance`, `evidence`, `post`, `motion`, `moments._subjects`, `postpack`, `seo`.
3. `C##` cravado `C\d+`,`C(\d+)`,`C%02d`,`C*`; `naming.clipes.prefixo` carregado mas **inerte**; só `metadados`.
4. `naming` fragmentado; `podcasts/standard`→`simple`, `podcasts/standard-interludes`→`interlude`, `podcasts/simple`, `_fontes`, `metadados`, `C##`.
5. `DoubleCoverage`, `base_tags`, `#DoubleCoverage`, `Double Coverage`, `boxing`, `--tags`, `fortnitecreative`, `uefn`, checklist legado.
6. `t_min` legado `434`; `resolve_t_min` existe, mas `llm-prepare`/`swarm-benchmark` `default=434.0`.
7. CLI defaults cravados; `DEFAULT_CAMPAIGN="shannon-briggs"`, `episodio`, `C14`, `podcasts/standard`, `podcasts/standard-interludes`, `standard-interludes`, `add_campaign_args` não sempre; hard rule **split** vs `standard`.
8. `app/factories/agents/swarm/make.py`: `app_cmd` `app/run.py -I -X utf8` não `clippia`; `swarm.make.render` `rn` não `output_stem`.
9. Regra dura repetida `AGENTS`,`CLAUDE`,skills,`compliance`,`preflight`,`REGRAS`,`docs/estilo`,`app/ARCHITECTURE`,swarm; `cuts` vs `cortes`; `raw` vs `bruto`.
10. `Campaign` legacy `_existente`,`_interna`,`_e_campanha`,`Campaign.find` `rglob`,`cuts`,`raw`,`clips`,`.cache`,`.clippia`, `content` read-only vs `Campaign.find`+`c.cortes`, `documentos`, `identity`.
11. `CAMPAIGNS_ROOT` import-time, `lru_cache`, `reload`, `ASSETS_ROOT`.
12. Paths fora de `settings`; cache não-fonte-única; `.cache/clippia`, `.clippia/cache`, `.cache/llm`.
13. `core.log` append não-atômico vs `core.atomicio.append_jsonl`.
14. `X/1` não central; `schema` literal; `settings schema` não valida; `factory/1` `REQUIRED` sem teste.
15. `moments/1` vs `moments/2`; `moments_v1.md` sha1 congelado `"25 a 45"`; `m###` não único; `f"m{rank:03d}"`; `validate_moments_doc` local.
16. `app/factories/sources` vs `app/core/sources`.
17. `motion` reimplementa `compliance` por `motion` não importar `edit`.
18. `core.units_index` core não importa factories mas exige `from factories import stages`.
19. `clippia.py main -> None`, `pyproject clippia=clippia:main`, `app/cli/main.main -> int`, `app/run.py SystemExit`, `app_cmd app/run.py`, `app/ARCHITECTURE app/run.py` vs `/clippia`, `output.executar` engole retorno.
20. `factory.json` contrato incompleto; teste obrigatório não enforced; versão múltipla; `app/factories/sources`.
21. `app/ARCHITECTURE.md` contrato + histórico + não-feito + `app/run.py` + `cuts/raw/content` + `.cache` + `_fontes`; `app/README`,`CODE_STRUCTURE`,`CLAUDE`,`AGENTS`,`factory.json`,`app/prompts`,`graphify-out`,`git`.
22. `Campaign.documentos` `_existente`,`documento`, root legacy fallback.

## 3. Objetivo

Reparo pequeno + centralização viável, **sem novo framework**, **sem quebrar output**, **sem violar regra dura**, em fases verificáveis:

- `Campaign.config` + `CampaignPolicy` única.
- `core.naming` + `settings/naming.yaml` única.
- `core.compliance` + `CampaignPolicy` única.
- `core.schemas` + `schema` + `factory/1`.
- `core.cliargs` + `settings/campaigns.yaml`.
- `core.paths` + `core.settings` + cache + `Campaign` read-only.
- `clippia` + `app/cli/main` + `app/run.py` wrapper + `app_cmd`.
- `motion` não importa `edit`; `core` não importa `factories`.
- Docs contrato atual vs histórico.
- `clippia test` + `/clip-preflight` + `graphify update .`.

## 4. Não-objetivos

Não implementar agora; não reescrever `app/factories/edit`,`motion`,`agents`,swarm,`core`,CLI; não novo framework/schema migration automática/pacote/cache/`Campaign`; não reescrever `app/ARCHITECTURE` do zero; não quebrar `motion`; não mover `cuts→cortes`,`.cache→.clippia`,`.clippia`,`content`,`bruto`,`raw→bruto`,`documentos`,`identidade`; não remover `app/run.py` imediatamente; não renomear `app/factories/sources` sem decisão; não migrar `moments_v1`,GSAP sha1; não mudar output salvo bug; não sobrescrever `-a/-b`; não 100% teste; não recentralizar `core.atomicio`,`core.stage`,`core.llm_*`,`core.prompt_store`,`factory_contract`,`motion CATALOG`,`assets`,`recipe.deep_merge`,`recipes`,`agents`; não tratar regra dura documentada como problema; não escrever `bruto`,`content`,`.llc`,`.clippia`; não flag output; não `--campaign` caminho/`..`; não apagar; não assumir campanha; não implementar §11 sem OK.

## 5. Regras duras

- `documentos/REGRAS.md` + `documentos/fontes.yaml` mandam sobre tudo; campanha independente; `campanha.json`,`exclusoes.json` `.clippia/`; legacy.
- `app/` `cli -> factories -> core`; factory + `factory.json` + `cli.py` + teste.
- `bruto`,`.llc`,`raw`,`content`,`.clippia`,`cuts`,`transcricao`,`documentos`,`cortes`,`bruto`,`raw`; `content` read-only; `bruto` só leitura; `.clippia` não à mão; `.llc`; `bruto` nada escrito; `content` nada; `graphify-out` não à mão; nada apagar sem confirmação.
- `Cortes/<influenciador>/<campanha>`; `bruto`,`cortes`,`transcricao`,`documentos`,`.clippia`; `cortes/C##/`; `_fontes`; `<receita>[-v].mp4`,`.md`.
- `C##` id segmento/julgamento cego; `C01`,`C02`; `naming.clipes.prefixo`,`metadados`; `split`; não sobrescrever.
- **Nenhuma flag CLI output**; `--campaign` apelido/sufixo; `settings/*.yaml`; `paths`,`naming`,`campaigns`.
- `clippia`, nunca `py -3.12 -I -X utf8 app/run.py`, nunca `app/run.py` dia-a-dia; `app/run.py` interno; `/clippia`.
- `clippia test`,`clippia <cmd>`,`clippia transcribe`,`units`,`words`,`find`,`signals`,`llm-prepare`,`llm-ingest`,`clip`,`render`,`clip-score`,`seams`,`eval`,`blind`,`score`,`swarm`,`clip-audit`,`--compact`,`--json`.
- `/clip-preflight`; `clippia ... --preflight-only`; `_fontes/preflight.md`; ERRO bloqueia; `--ignore-preflight` só explícito; `clip-audit`,`clip-score`.
- `split`; `standard` só pré-voo; `podcasts/standard`→`simple`; `standard-interludes`→`interlude`; `podcasts/simple`.
- `moments/1`,`moments/2`,`moments.json`,`moments_v1`,`m###`,`u_start`,`u_end`,`parts`,`drop`,`hook`,`phases`,`fit/1`,`DUR_MIN/MAX`,`HOOK_MAX_S`,`STORY_MAX_S`,`fases_obrigatorias`,`sem_janela_camera`.
- `C##` separado `m###`; `Campaign.cortes`,`Campaign.find`,`Campaign.config`,`CampaignPolicy`.
- Sem IA vídeo/imagem/voz; sem imagem negativa; texto inglês; sem marca `docs/estilo/marcas_bloqueadas.json`; sem japonês; `marca_dagua`,`checklist`,`hashtags por campanha`.
- `:free` OpenRouter; `.env`,`OPENROUTER_API_KEY`; nunca segredo; `llm-ping`,`llm-models-refresh`.
- processos longos background; atomic `.tmp`+rename; `app/core/atomicio`,`append_jsonl`,`core.log`.
- `graphify-out/graph.json`; `graphify query`; `path`,`explain`,`section`; `GRAPH_REPORT`; `wiki`; `graphify update .` após código; não editar.
- `app/ARCHITECTURE`,`AGENTS`,`CLAUDE`,`app/factories/*/factory.json`,`app/prompts`,`moments_v1`.
- mudança grande revisor só-leitura + `clippia test` + `/clip-preflight` + `graphify update .`.

## 6. Requisitos funcionais

| ID | Requisito | Fase |
|---|---|---|
| RF-00 | Sem output mudança salvo bug; `cortes/C##`,`bruto`,`_fontes`,`split`,`moments/1`,`moments_v1`,`C##`,`DUR`,`factory/1`,`clippia`,`settings`. | Todas |
| RF-01 | `campanha.json` `Campaign.config`; `campaign_cfg` mescla todos `CampaignPolicy`; não raw `c.root`. | F1-F2 |
| RF-02 | `CampaignPolicy` fonte única: `t_min`,`hashtags_base`,`marcas_bloqueadas`,`marca_dagua`,`checklist`,`falantes`,`fontes`,`fontes_offset_s`,`fontes_sha1`,`perfil`,`episodio_url`,`seo_foco`,`imagem_negativa_criterio`,`speaker_aliases`,`exige_apresentador`,`apresentador`,`apresentador_min_share`,`peso_60s`,`swarm`,`sinais`,`injetar_regras`,`marcas`,`exclusoes`. | F2 |
| RF-03 | `campaign_cfg` compat/casca; `swarm_params`; `moments._subjects`; `compliance`,`post`,`motion`,`postpack`,`evidence`,`audit`,`signals`,`common`,`seo`. | F2 |
| RF-04 | `Campaign.config`; `c.config`. | F1-F2 |
| RF-05 | `t_min` sem 434; `default=None`,`resolve_t_min`,`FilePolicy`,`campanha t_min`. | F1-F2 |
| RF-06 | `core.naming`: `clip_prefix`,`clip_id`,`prefixo`,`metadados`,`fontes`,`documentos`,`output_stem`,`ALIASES`,`_fontes`,`C##`. Sem output. | F3 |
| RF-07 | `swarm.make` `output_stem`; `app_cmd` `clippia`/in-process. | F1,F4 |
| RF-08 | `DoubleCoverage`; `hashtags_base`; no `base_tags`; no `#DoubleCoverage`; `LEGACY_CHECKLIST`; `postpack policy`; `--tags ""`; swarm `seo`. | F1,F3 |
| RF-09 | Regra dura uma fonte; `cortes`. | F5 |
| RF-10 | `Campaign` read-only legacy; `cortes` not `cuts`; `_existente`,`_interna`,`_e_campanha`,`Campaign.find`,`documentos`,`documento`,`identity`,`content`,`bruto`. | F1,F4 |
| RF-11 | `core.paths`+`core.settings`+cache; `CAMPAIGNS_ROOT`,`reload`,`lru_cache`,`ASSETS_ROOT`,`PROJECT_ROOT`,`docs`,`.env`,`prompts`,`recipes`,`styles`,`_LOG_DIR`. | F4 |
| RF-12 | `core.log`,`app.cli.output`,`llm`,`stage`,`clippia` cache; `append_jsonl`; não mover. | F1,F4 |
| RF-13 | `core.schemas`,`SCHEMA_*`,`factory/1`,`moments/1`,`clip/1`,`recipe/1`,`clipscore/1`,`errors/1`,`split_cards/1`,`interludes/1`,`fit/1`,`creator/1`,`swarm*`,`routing/1`,`stylepack/1`,`visual_plan/1`,`motion/1`,`overlay/1`. `validate_schema`,`settings`. | F3 |
| RF-14 | `moments/1`,`moments/2`,`moments_v1`,`phases`. | F3 |
| RF-15 | `m###`,`new_moment_id`,`MOMENT_ID_RE`,`rank`,`C##`. | F3 |
| RF-16 | `app/factories/sources`→`app/factories/llc` ou `app/core/llc`. | F4 |
| RF-17 | `core.compliance`,`motion`,`edit`,`marcas`,`docs/estilo`. | F3 |
| RF-18 | `core.units_index`,`app/factories/stages`,`app.core.stage`. | F4 |
| RF-19 | `app.cli.main`,`app.run`,`app_cmd`,`clippia`,`main`,`test`,`output`,`app/run.py`. | F4 |
| RF-20 | `factory/1`,`REQUIRED`,`schema`,`nome`,`camada`,`descricao`,`entradas`,`saidas`,`versao`,`comandos`,`cli.py`,`register`,`test_arquitetura`,teste mínimo,versão única. | F4 |
| RF-21 | `app/ARCHITECTURE` contrato; `docs/planejamento`; `app/README`; `CODE_STRUCTURE`; `CLAUDE`,`AGENTS`; `factory.json`; `app/prompts`; `graphify`; `git`. | F5 |
| RF-22 | `Campaign.documentos`. | F1,F4 |
| RF-23 | `clippia test`,preflight,`clip-audit`,`clip-score`,`graphify update`. | F0,F5 |
| RF-24 | **Falso sujeito / `quem=BRIGGS`:** `quem` não prova falante. `preflight.DEFAULT_SPEAKERS` hardcoded `{960.0:"BRIGGS",750.0:"ZACH"}` + `helpers._preflight` no-cameras + `policy.falantes=[]` não pode inventar `BRIGGS`; `scorecard.GUEST_NAMES` hardcoded `("shannon briggs","shannon","briggs")` não pode marcar `sujeito_falado`/`sujeito_tela` independente da campanha. `gancho_sem_sujeito` (`preflight.hook_findings`) continua **AVISO**; não é prova. `gaming/split-uefn` `framing.default_cx=1155`, não `960`; `default_cx` controla crop + chave do fallback `names`, não identidade; teste atual `test_receita_gaming_split_uefn` não verifica `default_cx`. Reparo futuro: `GUEST_NAMES` por `CampaignPolicy`, default vazio, `DEFAULT_SPEAKERS` sem `BRIGGS`/`ZACH`, `policy.falantes` ou `?`, sem sintetizar falante; testes. Ver §15. | F2,F3 |

## 7. Requisitos não-funcionais

Segurança/robustez (`atomicio`,`read-only`,`Campaign.find`,`_validar`,`bruto`,`content`,`.clippia`,`.llc`); reversibilidade (`git`, sem output, sem mover/apagar); determinismo (`moments`,`contracts`,`policy`,`recipe`,`naming`,`factory`,`settings`,`Campaign`,`sha1`,`moments_v1`,`phases`,`compliance`,`sources`); performance (`lru_cache`,`reload`,`core.stage`,`llm_cache`,`prompt_store`,`CATALOG`,`graphify`,`--compact`,`--json`); manutenibilidade; UX `clippia`; compat (`app/run.py`,legacy,`moments`,`C##`,`naming`,`policy`,`factory`,`test`); camada (`app.cli`,`app.factories`,`core`,`motion`,`stages`,`units_index`); honestidade (não dizer `clippia test`/`graphify update` sem rodar; pendências).

---

# PLANO EM FASES

## Fase 0 — Validação, escopo, baseline, revisor só-leitura

**Objetivo:** aprovar PRD, escolher campanha, não tocar código, baseline.  
**Entregáveis:** PRD; campanha; `documentos/REGRAS.md`,`fontes.yaml`,`.clippia/campanha.json`,`exclusoes`,`cameras`,`identidade`,`bruto`,`transcricao`,`cortes`,`content`,`settings`; baseline `clippia test`; `--preflight-only`,`/clip-preflight`; revisor.  
**Ações:** confirmar `docs/prds/nome-prd.md`; escolher campanha; ler regras; revisor; `clippia test`; `/clippia`; `clippia`; registrar `clip-audit`,`clip-score`,`preflight`,`graphify query`; não `graphify update`; não `.clippia`,`bruto`,`content`,`graphify-out`.  
**Verificação:** PRD aprovado; campanha; regras; baseline; revisor. **Saída:** F1. **Risco:** baseline falha → pendência.

## Fase 1 — REPARO R1 (80/20, correção, não output)

**Objetivo:** corrigir inconsistências pequenas sem centralização grande.  
**Entregáveis:** `campanha.json`,`t_min`,`app_cmd`,`output_stem`,`DoubleCoverage`,`Campaign.documentos`,`content`,`core.log`,schema/doc,`clippia.main`,cache.  
**Ações:** 
1. `app/core/campaign_cfg.py` `c.config`, mesclar todos, `FilePolicy`,`CampaignPolicy`. 
2. `app/factories/moments/cli.py`,`app/factories/agents/swarm/cli.py`,`app/factories/agents/swarm/benchmark.py` `t_min default=None`,`resolve_t_min`,`FilePolicy`,`campanha`. 
3. `app/factories/agents/swarm/make.py`,`app/core/llm_setup.py` `app_cmd clippia`/in-process, remover `app/run.py -I -X utf8`. 
4. `app/factories/agents/swarm/make.py`,`app/core/naming.py`,`app/factories/edit/render.py` `output_stem`,`rn`,`next_letter`,`ok`,`md`,`score`,`mass`. 
5. `app/factories/edit/post.py`,`app/factories/agents/swarm/postpack.py`,`app/factories/agents/swarm/agentes/seo.py`,`app/factories/edit/recipes/*`,`app/factories/edit/cli.py`. 
6. `app/core/paths.py`,`app/core/policy.py`,`app/core/sources.py` `Campaign.documentos`. 
7. `app/core/paths.py`,`app/factories/edit/render.py`,`app/factories/edit/recipe.py`. 
8. `app/core/log.py`,`app/core/atomicio.py`. 
9. `app/core/settings.py`,`app/core/contracts.py`,`app/core/phases.py`. 
10. `clippia.py`,`app/cli/main.py`,`app/run.py`,`app/cli/output.py`,`pyproject.toml`. 
11. `app/core/log.py`,`app/cli/output.py`,`app/core/llm_cache.py`,`app/core/llm_setup.py`,`app/core/stage.py`. 
12. `clippia test`. 
**Dependências:** F0. **Verificação:** `clippia test`,`test_campaign_policy`,`test_settings`,`test_arquitetura`,`test_editing`,`test_cli_registry`,`test_core`,no output,preflight. **Saída:** F2. **Risco:** output,regra dura,`app_cmd`,`app/run.py`.

## Fase 2 — CENTRALIZAÇÃO C1 `CampaignPolicy` + `Campaign.config`

**Objetivo:** policy única.  
**Entregáveis:** `CampaignPolicy`,`PolicyProvider`,`FilePolicy`,`campaign_cfg`,`Campaign.config`,`core.sources`.  
**Ações:** `app/core/policy.py`; `app/core/campaign_cfg.py`; `app/core/paths.py`; `app/core/sources.py`; `app/factories/*`; `swarm_params`,`regras_text`,`moments._subjects`,`compliance`,`post`,`motion`,`postpack`,`evidence`,`audit`,`signals`,`common`,`seo`; `Campaign.config`,`exclusoes`; precedência `CampaignPolicy`+recipe+`swarm.json`+`campaign.json swarm`+`routing`+`settings`; `documentos`,`REGRAS`,`docs/estilo`,`marcas`,`hashtags`.  
**Dependências:** F1. **Verificação:** `clippia test`,`test_campaign_policy`,`test_arquitetura`,`test_settings`,swarm,`motion`,`moments`. **Saída:** F3. **Risco:** swarm params,legacy,hard rules.

## Fase 3 — CENTRALIZAÇÃO C2 `core.naming` + `core.compliance` + `core.schemas`

**Objetivo:** naming/compliance/schema única.  
**Entregáveis:** `core.naming`,`naming.yaml`,`core.compliance`,`core.schemas`,`moments/1`,`m###`.  
**Ações:** `app/core/naming.py`,`app/core/settings.py`,`app/factories/*`,`app/factories/edit/compliance.py`,`app/factories/edit/post.py`,`app/factories/agents/swarm`,`app/factories/motion`,`app/core/schemas.py`,`app/core/contracts.py`,`app/core/phases.py`,`app/cli/factory_contract.py`; `clip_id`,`prefixo`,`metadados`,`output_stem`,`ALIASES`,`prefixo`,`motion`,`core.compliance`,`schema`,`moments_v1`,`moments/2`,`m###`.  
**Dependências:** F2. **Verificação:** `clippia test`,`test_arquitetura`,`test_campaign_policy`,`test_editing`,`test_core`,`test_parts`,`test_cli_registry`,no output,`moments_v1`. **Saída:** F4. **Risco:** schema migration,output.

## Fase 4 — CENTRALIZAÇÃO C3 `core.paths` + `settings` + CLI + `app_cmd` + factory discovery + `units_index`

**Objetivo:** paths/cache/CLI/layering/factory.  
**Entregáveis:** `core.paths`,`core.settings`,`core.cliargs`,`app.cli`,`clippia`,`app.run`,`app_cmd`,`factory_contract`,`app.factories.sources`,`core.units_index`.  
**Ações:** `app/core/cliargs.py`,`settings/campaigns.yaml`,`app/factories/*`; `app/core/paths.py`,`app/core/settings.py`,`app/core/log.py`,`app/cli/output.py`,`app/core/llm*`,`app/factories/edit/recipe.py`,`app/factories/motion`; `CAMPAIGNS_ROOT`,`reload`,`lru_cache`,`ASSETS_ROOT`,`docs`,`.env`,cache,`_LOG_DIR`,`identity`,`_existente`,read-only; `app/factories/sources`; `app/core/units_index.py`,`app/core/stage.py`,`app/factories/stages`; `app/cli/main.py`,`app/cli/output.py`,`app/cli/factory_contract.py`,`app/cli/registry.py`,`clippia.py`,`app/run.py`,`app/factories/agents/swarm/make.py`,`app/core/llm_setup.py`,`pyproject.toml`; `factory/1`,`REQUIRED`,`schema`,`nome`,`camada`,`descricao`,`entradas`,`saidas`,`versao`,`comandos`,`cli.py`,`register`,`GRUPOS`,`scan`,`validate_dir`,`test_arquitetura`,teste mínimo,versão única.  
**Dependências:** F3. **Verificação:** `clippia test`,`test_cli_registry`,`test_arquitetura`,`test_factories_tools`,`test_cli_output`,`test_settings`,`test_core`,`test_editing`,`test_campaign_policy`,`clippia --help`,no output. **Saída:** F5. **Risco:** `app/run.py`,`app_cmd`,`Campaign`,cache,`factory`,`app/factories/sources`.

## Fase 5 — CENTRALIZAÇÃO C4 Docs + `graphify update .` + `clippia test` + preflight

**Objetivo:** contrato vs histórico; verificar.  
**Entregáveis:** `app/ARCHITECTURE.md`,`app/README.md`,`CODE_STRUCTURE.md`,`CLAUDE.md`,`AGENTS.md`,`app/factories/*/factory.json`,`app/prompts`,`.claude/skills`,`graphify-out`,`docs/prds`.  
**Ações:** `app/ARCHITECTURE` contrato; remover `app/run.py`,`cuts`,`raw`,`content`,`cuts/C##`,`_fontes` vs `metadados`,histórico,principle5; `cortes`,`bruto`,`.clippia`,`clippia`,`C##`,`_fontes`,`split`,`preflight`,`moments`,`Campaign`,`naming`,`policy`,`compliance`,`core`,`factories`,`cli`,`app_cmd`,`schema`,`factory`,`Ainda não feito`,`Não feito`,`Pendências`,`moments_v1`,`DUR_RULE`,`swarm`,`docs/planejamento`; `app/README`,`CODE_STRUCTURE`,`CLAUDE`,`AGENTS`,`factory.json`,`app/prompts`,`app_cmd`,`DoubleCoverage`,`shannon-briggs`,`C14`,`434`,`raw`,`cuts`,`content`,`.cache`,`app/run.py`,`clippia`; `app/prompts-check`; não duplicar; `graphify update .`; `clippia test`; `clippia render ... --preflight-only`,`/clip-preflight`,`clip-audit`,`clip-score`,`clip-preflight`,`graphify query`,não sobrescrever,não `--ignore-preflight`.  
**Dependências:** F4. **Verificação:** `clippia test`,`test_arquitetura`,`prompts-check`,`test_cli_registry`,`graphify query`,`render --preflight-only`,`/clip-preflight`,`clip-audit`,`clip-score`. **Saída:** PRD completo. **Risco:** doc,`graphify-out` diff.

## Fase 6 — Backlog não aprovado `momento` + `moments.json` base

Ver §11. **Não implementar** sem OK; `C##` intacto.

---

## 8. Critérios de pronto / aceitação

- [ ] F0-F5 ordem; sem output; `clippia test`; `/clip-preflight`; `graphify update .`; `graphify-out`; docs. 
- [ ] `campanha.json` `Campaign.config`,`CampaignPolicy`,`campaign_cfg`,`FilePolicy`,`t_min`,`hashtags`,`marcas`,`sinais`,`REGRAS`,`fontes`. 
- [ ] `core.naming`,`naming.yaml`,`prefixo`,`metadados`,`C##`,`output_stem`,`simple/interlude`,`_fontes`. 
- [ ] `DoubleCoverage`,`hashtags`,`checklist`. 
- [ ] `app_cmd`,`clippia`,`app/run.py`,`main`,`output`. 
- [ ] `core.compliance`. 
- [ ] `core.schemas`,`moments/1`,`moments/2`,`moments_v1`,`m###`. 
- [ ] `Campaign`,`core.paths`,`settings`,cache,`content`,`bruto`,`.clippia`. 
- [ ] `app/factories/sources`,`core.units_index`. 
- [ ] `app/ARCHITECTURE`,`app/README`,`CODE_STRUCTURE`,`AGENTS`,`CLAUDE`,`factory.json`,`app/prompts`. 
- [ ] `clippia test`,`test_arquitetura`,`test_campaign_policy`,`test_settings`,`test_cli_registry`,`test_editing`,`test_core`,`test_parts`,`test_cli_output`,`prompts-check`. 
- [ ] `render --preflight-only`,`/clip-preflight`,`clip-audit`,`clip-score`. 
- [ ] no `py -3.12 app/run.py`. 
- [ ] Não §11 sem OK. 

---

## 9. Evidência

**Verificado só-leitura:** `app/core/campaign_cfg.py`,`app/core/policy.py`,`app/core/paths.py`,`app/core/settings.py`,`app/core/naming.py`,`app/core/contracts.py`,`app/core/phases.py`,`app/core/stage.py`,`app/core/units_index.py`,`app/factories/edit/*`,`app/factories/agents/swarm/*`,`app/factories/moments/*`,`app/factories/eval/blind.py`,`app/factories/vision/cli.py`,`app/factories/motion/*`,`app/cli/*`,`clippia.py`,`app/run.py`,`pyproject.toml`,`app/tests/*`,`settings/*`,`AGENTS.md`,`CLAUDE.md`,`.claude/skills/*`,`app/ARCHITECTURE.md`,`app/README.md`,`CODE_STRUCTURE.md`,`app/factories/sources`,`app/core/sources`,`app/prompts`,disco `.clippia`,`Cortes`,`content`,subagente `@elicitacao`. 

**Correções ao subagente:** `campaign_cfg` não lê só `c.root`, mas mescla incompleto; `app/cli/main.main -> int`, `clippia.py main->None`, `app/run.py SystemExit`, `app_cmd app/run.py`, `output .cache/clippia`, `moments/1`+`moments/2`, `app/factories/edit/post policy`,`LEGACY_CHECKLIST`,`seo`,`postpack`,`CampaignPolicy`,`core.policy`,`app.core.policy`,`core.units_index`,`app/factories/edit`,`app/factories/agents`,`app/factories/motion`,`app/factories/moments`,`app/factories/eval`,`app/factories/vision`,`app/factories/audit`,`app/factories/sources`. 

**Hipóteses não verificadas por execução:** `content` write; `m###`; `Campaign.find`,`_existente`,`documentos`; `CAMPAIGNS_ROOT`,`lru_cache`; `core.log`; `app_cmd`; `factory.json` teste; schema; `identity`; cache; `motion`,`postpack`; `app/ARCHITECTURE`; `app/run.py`; `app_cmd`; `app/ARCHITECTURE principle5`. 

**Não lido/verificado:** `clippia test` não rodado; `app/factories/edit`,`motion`,`agents`,`moments`,`eval`,`audit`,`transcribe`,`reference`,`assets`,`cutout`,`runs`,`status`,`doctor`,`inspecao`,`app/factories/assets`,`app/core/llm`,`app/prompts`,`docs`,`documentos`,`fontes`,`campanha`,`exclusoes`,`cameras`,`identidade`,`bruto`,`content`,`.clippia`,`Cortes`,`app/ARCHITECTURE`,`app/README`,`CODE_STRUCTURE`,`app/factories/*/factory.json`,`graphify-out`. 

## 10. Riscos + mitigação

Output; regra dura; novo framework; dual-read; `t_min`; `app_cmd`; `rn`; `DoubleCoverage`; `Campaign.find`,`_existente`; `CAMPAIGNS_ROOT`,`lru_cache`; cache; `core.log`; schema; `m###`; `motion`; `units_index`; CLI/dual entry; `factory/1`; docs; `app/factories/sources`; campanha; `graphify-out`; `clippia test`; `app/ARCHITECTURE`; **falso sujeito** (`quem=BRIGGS` não prova falante; `DEFAULT_SPEAKERS`,`GUEST_NAMES`,`Shannon Briggs`,`ZACH`,`DoubleCoverage` hardcoded; `gancho_sem_sujeito` não prova; `gaming/split-uefn default_cx=1155` não identidade). **Mitigação:** §4/§5, `CampaignPolicy`, `Campaign.config`, `cameras.json`, `?`, `gancho_sem_sujeito` AVISO, `core.compliance`, `test_campaign_policy`, `test_parts`, `test_scorecard_cards`, `clippia test`, `test_*`, no output, preflight, revisor, não mover/apagar, pendências, §15. 

---

## 11. Proposta original `momento` (pendente; não `C##`)

**Verificado:** `Momento` dict `make_moment`; `id`,`rank`,`u_start`,`u_end`,`start`,`end`,`score`,`hook`,`reason`,`category`,`flags`,`parts`,`dur`,`overlay`,`title`,`sense_check`; `moments/1` `SCHEMA_MOMENTS`,`make_moments_doc`,`validate_moments_doc`,`episode`,`units_sha1`,`method`,`created`,`moments`; `m###` `f"m{rank:03d}"`,`m001`,`m002`,**não único global**; `C##` separado; `moments.json` `_save_run` **`.clippia/runs/<run>/moments.json`**,`Campaign.runs`; `clippia find`,`llm-ingest`,`clippia clip --moment m### --run <run>`,`_validar_run`; `clippia clip --id C##`,`_validar_id` `C\d+`,`next_clip_id`,`cmd_render` `C\d+`; `clip/1` `spec.id`,`nome`,**não guarda `moment_id`/`run`**; `app/factories/agents/swarm`,`app/factories/eval/blind`,`C##`,`Campaign`,`settings`,`Campaign.find`,`bruto`,`.clippia`. 

**Regra dura tocada:** `C##`,`cortes/C##`,`Campaign`,`naming`,`Campaign.find`,`.clippia`,`runs`,`moments.json`,`bruto`,`moments/1`. 

**Leituras:** `m###`,`Momento`,`u_start-u_end`,`start-end`,`parts`. Pasta `cortes/m###`,`cortes/<ep>-m###`,`cortes/<u_start>-<u_end>`, ou `C##`+ponteiro. `moments.json` base,`moments/1`,por campanha/episódio,`m###` único. `C##` removido/alias/`blind`. `clip.json moment`. `.clippia` vs base. 

**Perguntas:** o que é “momento igual já existe no código”; nome pasta; base `<campanha>/moments.json`; `C##`; `moments.json` `find`/`llm-ingest`; `clip.json`; campanha; `.clippia/runs` vs base; `moments/1/2`. 

**Viabilidade:** `Campaign.config`,`CampaignPolicy`,`core.naming`,`core.schemas`,`Campaign.cortes`,`_fontes`,`C##`,`moments/1`,`clip/1`,`Campaign.runs`,`.clippia`,`moments.json`,`clippia clip --moment`,`app/factories/edit`,`app/factories/moments`,`app/factories/eval`,`app/factories/agents/swarm`,`app/factories/audit`,`app/factories/vision`,`app/factories/motion`,`app/tests`,`app/ARCHITECTURE`,`AGENTS`,`app/factories/*/factory.json`,`.claude/skills`. Opção `C##`+ponteiro pequeno; renomear `C##` grande + `C\d+`,`C%02d`,`_validar_id`,`cmd_render`,`next_clip_id`,`naming.prefixo`,`Campaign.cortes`,`blind`,`swarm`,`audit`,`vision`,`moments`,`factory.json`,`app/prompts`,`docs`,`AGENTS`,`schema`,`m###`,`_fontes`,`moments.json`,`.clippia`,`Campaign`. Não sobrescrever. 

---

## 12. Comandos (`/clippia`; `/clip-preflight`; não rodar sem autorização)

`clippia test`, `clippia <cmd> --help`, `--compact`, `--json`, `--campaign`, `clippia transcribe`, `units`, `words`, `find`, `signals`, `llm-prepare`, `llm-ingest`, `clip`, `render`, `--preflight-only`, `/clip-preflight`, `clip-score`, `clip-audit`, `seams`, `blind`, `eval`, `score`, `swarm-*`, `assets-*`, `ref-*`, `llm-ping`, `llm-models-refresh`, `faces`, `interlude-*`, `motion`, `graphify query/path/explain/section`, `graphify update .`. 

**Proibido:** `py -3.12 -I -X utf8 app/run.py`, `app/run.py`, `app_cmd app/run.py`, flag output, `--out`, `--dir`, `..`, `--campaign` caminho, editar `bruto`,`content`,`.llc`,`.clippia`,`graphify-out`, apagar, output flag, `--ignore-preflight`, `git`. 

## 13. Pendências / não verificado / fora

`clippia test` não rodado; `graphify update` não rodado; `app/ARCHITECTURE` `Ainda não feito`,`Não feito`,`Pendências`,`histórico`,`moments_v1`,`DUR_RULE`,`swarm`,`app/run.py`,`cuts`,`raw`,`content`,`_fontes`,`cortes`,`bruto`,`.clippia`,`moments`,`app_cmd`,principle5,`app/factories`,`app/prompts`,`git`; `test_campaign_policy`; `app/factories/edit`,`motion`,`agents`,`moments`,`eval`,`audit`,`transcribe`,`reference`,`assets`,`cutout`,`runs`,`status`,`doctor`,`inspecao`,`app/factories/sources`,`app/core/llm`,`app/prompts`,`app/tests`,`app/factories/*/factory.json`,`docs`,`graphify-out`,`documentos`,`REGRAS`,`fontes`,`campanha`,`exclusoes`,`cameras`,`identidade`,`bruto`,`content`,`.clippia`,`Cortes`; `app/factories/edit/compliance`,`app/factories/motion/ai_proof`,`app/factories/edit/post`,`app/factories/edit/recipe`,`app/factories/edit/render`,`app/factories/agents/swarm/make`,`postpack`,`seo`,`app/factories/agents/models`,`swarm.json`,`routing.json`,`app/factories/edit/recipes`,`app/factories/motion`,`app/factories/assets`,`app/prompts/moments_v1`,`app/factories/eval/blind`,`app/factories/vision`,`app/factories/audit`. 

## 14. Histórico

v0.1 PRD faseado. `@elicitacao`. `docs` skill sem conector. `docs/prds/nome-prd.md`. Não implementado. 

## 15. Achado verificado — falso sujeito / `quem=BRIGGS` não prova falante

**Status:** só PRD; **nenhuma correção aplicada**. Origem: resposta de outro agente + reverificação só-leitura. Nada renderizado; `bruto/`, `.clippia/`, `cortes/`, código, commits, `graphify-out` não alterados por esta atualização. `clippia test` não rodado; `/clip-preflight` não rodado por mim; `graphify update .` não rodado. `graphify query` só-leitura foi usado.

### Prova lida no disco / no código

- **Campanha separada (exemplo verificado):** `C:\Users\mathe\Videos\Cortes\Emiru\Fortnite`. `.clippia\campanha.json` (`Campaign.config`) tem `nome="Emiru / Fortnite"`, `falantes=[]`, `hashtags_base=[]`, `marcas_bloqueadas=[]`, `exclusoes=[]`, `checklist=[]`, `marca_dagua="nenhuma"`, `t_min=0.0`. **Não há** `<campanha>\cameras\` nem `cameras.json`. `settings/campaigns.yaml` aliases só mapeiam `fortnite-creative`→`Emiru/Fortnite`, não misturam campanhas. `BRIGGS` não é lido da campanha.
- **`quem=BRIGGS` não é afirmação de quem fala.** `app/factories/edit/preflight.py::DEFAULT_SPEAKERS = {960.0: "BRIGGS", 750.0: "ZACH"}`. `speaker_at` só resolve `names.get(float(rest[0]), "?")` se `spec.cameras` tiver `cx` correspondente; sem `spec.cameras`/match, devolve `?`. `build_script` só usa `names`; **não ouve áudio**.
- **Origem exata do fallback `BRIGGS`:** `app/factories/edit/helpers.py::_preflight`. `cams = c.cameras / "cameras.json"`. Se `cams.exists()`, `names` vem de `cameras.json` (`kind != "ad"`, `speaker`, `cx`). Se **não** existe `cameras.json`, `names = {float(recipe.framing.default_cx or 960.0): (list(policy.falantes)[0] if policy.falantes else preflight.DEFAULT_SPEAKERS.get(960.0, "BRIGGS"))}`. `policy` vem de `CampaignPolicy`/`FilePolicy`, `Campaign.config`, `.clippia/campanha.json`. **Chave** usa `default_cx`; **valor** usa `DEFAULT_SPEAKERS.get(960.0, "BRIGGS")` (960 fixo), não `default_cx`. `policy.falantes=[]` cai no hardcoded `BRIGGS`. `policy.falantes[0]` não é prova de quem fala; só um nome de campanha.
- **`scorecard.GUEST_NAMES` verificado:** `app/factories/edit/scorecard.py`, `GUEST_NAMES = ("shannon briggs", "shannon", "briggs")`, comentário “convidado da campanha atual”. `scorecard.hook_features(text, overlay, registry)` adiciona `sujeito_falado` se `GUEST_NAMES` aparece no início/`spoken`, e `sujeito_tela` se `GUEST_NAMES` aparece no `overlay`, **mesmo sem `registry` e independente da campanha**. `registry` também pode gerar `sujeito_falado`/`sujeito_tela`, mas `GUEST_NAMES` não depende dele.
- **Onde `gancho_sem_sujeito` vem:** `app/factories/edit/preflight.py::hook_findings`, **não** `scorecard.hook_findings` (não existe). `hook_findings` chama `scorecard.hook_text` + `scorecard.hook_features(text + screen, screen, registry)`. `gancho_sem_sujeito` sai se **nem `sujeito_falado` nem `sujeito_tela`**. É só `AVISO`; não há dado de views para bloquear. `quem=BRIGGS` no roteiro **não é** `sujeito_falado`/`sujeito_tela`. `GUEST_NAMES` pode suprimir `gancho_sem_sujeito` se `briggs`/`shannon` aparecer nos 3 s/overlay; não prova quem fala. `quem=BRIGGS` + `gancho_sem_sujeito` juntos são consistentes.
- **`gaming/split-uefn` verificado:** `app/factories/edit/recipes/gaming/split-uefn/recipe.json`, `schema=recipe/1`, `name="gaming/split-uefn"`, `framing.default_cx=1155`, **não 960**. `app/factories/edit/recipe.py::load` carrega `RECIPES_ROOT/name/recipe.json`. `app/tests/test_campaign_policy.py::GamingRecipeTests::test_receita_gaming_split_uefn` verifica `name`, `post.base_tags=["fortnitecreative","uefn"]`, `layout.auto_photos=false`, `layout.fallback_q=[]`, `sfx=[]`, `output_stem("gaming/split-uefn","a")="split-uefn-a"`, mas **não verifica `framing.default_cx`**. `framing.default_cx` não prova `speaker`; só afeta crop + chave `names` no fallback. `post.base_tags` da receita `gaming/split-uefn` = `fortnitecreative`,`uefn`, não `DoubleCoverage`; ver regra dura `#DoubleCoverage`/`hashtags por campanha` nas fases F1/F3.
- **Estado atual verificado:** exemplo `C02` `_fontes/preflight.md` tem hook `DON'T STEAL MY EGG`, título `Don't Steal My Egg`, `quem=BRIGGS`, `?`, **`gancho_sem_sujeito`**, `comeca_no_meio`, `sem_fases`, `sem_cta`, `video_longo`; **0 ERRO**; `C01` não mencionado como alterado. `clip.json` gerado pelo `clippia` **não** é lido aqui como `_fontes/clip.json` no exemplo; spec usada em memória. Não renderizar. `_fontes` é gerado pelo `clippia`, não editar à mão. `.clippia` não editar à mão. `cameras.json` por campanha seria em `<campanha>/cameras/cameras.json` (`Campaign.cameras`), não `documentos`, não `.clippia`, não `bruto`.
- **Código compartilhado contamina campanha (não é mistura de dados):** `preflight.DEFAULT_SPEAKERS`, `scorecard.GUEST_NAMES`, `preflight.SPONSOR` (`doublecoverage\d+`, `Double Coverage`), `preflight` msg `regra 12 (só o logo do Double Coverage)`, `app/factories/agents/swarm/agentes/speakers.py` (`BRIGGS|ZACH`, `não é Briggs/Zach`), `#DoubleCoverage`/`DoubleCoverage`, `shannon-briggs`, `fortnitecreative`,`uefn`. Campanhas têm dados separados; **`clippia` compartilhado injeta nomes por padrão**. Isso é exatamente o que a centralização **C1 `CampaignPolicy` + C2 `core.compliance` + `core.naming` + `Campaign`** deve eliminar.

### Correção de precisão ao agente anterior

- `scorecard.py` linha 22 `GUEST_NAMES` é usado por `scorecard.hook_features`, que é chamado por `preflight.hook_findings`; **não** `scorecard.hook_findings`.
- `gaming/split-uefn` `framing.default_cx=1155`, **não 960**; chave `names=1155`; valor `BRIGGS` vem de `DEFAULT_SPEAKERS.get(960.0,"BRIGGS")`.
- `quem=BRIGGS` não implica **Emiru**, não implica **Shannon Briggs**, não prova falante, e **nada disso vai pra tela**; `quem=BRIGGS` é rótulo do roteiro/preflight, não texto de hook. `gancho_sem_sujeito` continua possível.
- `C02` atual no disco mostra `quem=BRIGGS` **e** `gancho_sem_sujeito`; não afirmar `gancho_sem_sujeito` sumiu no estado atual.

### Reparo proposto no PRD (não aplicado)

1. **`CampaignPolicy` / `campaign_cfg` / `Campaign.config` (F2):** `GUEST_NAMES`/nomes de sujeito por campanha, default **vazio**; `falantes`, `speaker_aliases`, `cameras`, `policy`; **não** hardcoded `shannon briggs`, `shannon`, `briggs`, `BRIGGS`, `ZACH`, `DoubleCoverage`. `documentos/fontes.yaml` não precisa listar falantes; usar `.clippia/campanha.json`, `cameras.json`, `CampaignPolicy`.
2. **`preflight` (F1/F2/F3):** `DEFAULT_SPEAKERS` sem `BRIGGS`/`ZACH`; `?` desconhecido; sem `960` fixo; no-cameras `names` usar `policy.falantes` ou `?`, não sintetizar falante; não usar `default_cx` como identidade; não usar `cx=960` como prova. `speaker_at` mantém `?`; `spec.cameras` precisa casar `cx`.
3. **`scorecard` (F2/F3):** `GUEST_NAMES` não global hardcoded; `sujeito` só se `registry`, `CampaignPolicy`, `cameras`, texto nos 3s/overlay provar; `gancho_sem_sujeito` **AVISO**, não ERRO. `hook` `DON'T STEAL MY EGG` não prova de quem é vídeo; não recomendar `BRIGGS` como hook.
4. **`compliance` / `naming` (F3):** hard rules `#DoubleCoverage`, `DoubleCoverage`, sponsor `doublecoverage`, `Double Coverage`, `BRIGGS`, `ZACH`, `shannon briggs` **não** podem vazar de `double-coverage`/`shannon-briggs` para `fortnite-creative`; `#DoubleCoverage` marca bloqueada; `marcas_bloqueadas` + `docs/estilo/marcas_bloqueadas.json` por `CampaignPolicy`.
5. **`gaming/split-uefn` (F1/F3):** verificar `framing.default_cx=1155`; adicionar teste `test_receita_gaming_split_uefn` para `default_cx`; não mudar `default_cx`, `webcam_roi`, `anchor_y_src`, `layout`, `split`, `post.base_tags` sem teste/output check. Não criar `cameras.json` à mão; se faltar `cameras`, manter `gancho_sem_sujeito`/`?`, não inferir `BRIGGS`.
6. **`recipe` `post.base_tags` vs `hashtags_base` (F3):** manter contrato atual; não afirmar `DoubleCoverage`; `gaming/split-uefn` `fortnitecreative`,`uefn`.
7. **Verificação após implementação aprovada:** `clippia test`, `test_campaign_policy`, `test_parts`, `test_editing`, `test_scorecard_cards`, `test_arquitetura`; `/clippia`; `/clip-preflight`; `clippia render ... --preflight-only`; `clip-audit`,`clip-score`; `graphify update .`; sem render/sobrescrever sem OK; sem `--ignore-preflight`; sem editar `bruto`,`content`,`.clippia`,`.llc`,`graphify-out`.
