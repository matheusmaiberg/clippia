# Plano de implementação — Catálogo único da biblioteca de assets

**PRD pai:** `prd.md` (mesma pasta) · **Status:** aguardando OK do PRD · **Data:** 2026-12-12

Regra geral: cada fase termina com a suíte verde (`py -3.12 -I -X utf8 -m pytest app/tests -q`; as 8 falhas pré-existentes — `test_render_snapshots`, `test_effects_broll`, `test_preflight_referentes` ×2, `test_make_ids_real` — não contam) e com `gates.md` da fase pasando. Nada de flag de CLI com caminho de saída; caminhos em `settings/paths.yaml`.

## F0 — Base do contrato (sem mover dado)

| # | Passo | Arquivos | Quem |
|---|---|---|---|
| F0.1 | Schemas novos em `app/core/asset_schema.py`: `asset/1` (contrato do catálogo) e `catalog-index/1`, com `normalize_asset` / `normalize_catalog_index` (idempotentes, nunca levantam, leitura v1compatível não se aplica aqui — é formato novo, mas o índice carrega itens v1/v2 de manifesto existente) | `app/core/asset_schema.py`, `app/tests/test_assets_schema.py` | subagente |
| F0.2 | `domains` + `not_for` entram no bloco `visual` (image-meta/2) e no nível do item: `normalize_visual` aceita as chaves novas, `validate_visual` valida o enum **`combat-sports | sports | business | finance | gaming | entertainment | music | general`** (Q2: `finance` separado), `score()` ignora (busca por domínio é filtro, não peso) | `app/core/asset_schema.py`, `app/factories/assets/meta.py` | subagente |
| F0.3 | Prompt `app/prompts/asset_describe_v2.md` (bump de v1): pede `domains` (enum) e `not_for` além do resto; cache continua por sha1 da imagem — só o prompt novo invalida | `app/prompts/asset_describe_v2.md`, `app/factories/assets/describe.py` (aponta pro v2) | subagente |

**Rollback F0:** schemas novos são aditivos; apagar as 2 funções + voltar o prompt pra v1 devolve o estado anterior. Nada em disco muda.

## F1 — Raiz nova e módulo do catálogo

| # | Passo | Arquivos | Quem |
|---|---|---|---|
| F1.1 | `roots.biblioteca: "C:/Users/mathe/Videos/biblioteca"` em `settings/paths.yaml` (Q1 decidida na rev. 1 do PRD); `core/paths.py` ganha `BIBLIOTECA_ROOT` com resolução: se `roots.biblioteca` definida → usa; senão fallback `content/assets` (read-only). A raiz fica fora do repo → garantir que não caia em commit (gitignore local do usuário ou convenção: `biblioteca/` é dado, não código) | `settings/paths.yaml`, `app/core/paths.py`, `app/tests/test_paths.py` (se existir) ou novo | subagente |
| F1.2 | Módulo novo `app/factories/assets/catalog.py`: `build()` (varre manifesto global + sidecars + manifestos de episódio conhecidos e gera `_catalogo/**/<sha1>.json` + `index.json`), `check()`, `export(campanha)` | `app/factories/assets/catalog.py` | subagente |
| F1.3 | Comandos: `assets-catalog build|check|export|migrate` em `app/factories/assets/cli.py` + `factory.json` + `test_cli_registry.py` (COMANDOS_ANTIGOS) + limite do `test_cli_output.py` se estourar | `app/factories/assets/cli.py`, `factory.json`, testes | subagente |

**Rollback F1:** módulo novo + comandos novos não alteram readers; apagar a pasta `biblioteca/_catalogo/` devolve. `content/` não é tocado.

## F2 — Popular o catálogo (sem remover nada)

| # | Passo | Arquivos | Quem |
|---|---|---|---|
| F2.1 | `assets-catalog build` em cima do estado real: 63 itens do manifesto global (40 imagens com sidecar, 19 sons, 4 recortes sem sidecar) | comando + log | eu (orquestra) |
| F2.2 | `assets-catalog check` verde: 0 órfãos, sha1 bate | comando | eu |
| F2.3 | Backfill delta do `asset_describe_v2` pra preencher `domains`/`not_for`: `--force --folder imagens/pessoas` primeiro (onde a busca mais usa), depois o resto — **pedir OK do usuário com o nº de requisições antes de rodar** (cache por sha1; só prompt novo invalida) | `assets-describe --force` | subagente (rede) |

**Rollback F2:** catálogo é derivado; `build` de novo regenera. Nada do usuário é movido.

## F3 — Leituras de busca pelo índice (modo duplo)

| # | Passo | Arquivos | Quem |
|---|---|---|---|
| F3.1 | `assets-find` e `assets-check` passam a ler `index.json` quando existir; fallback pro modo atual se o índice estiver ausente/atrasado (`check` no load) | `app/factories/assets/cli.py`, `meta.py::find` | subagente |
| F3.2 | Filtro de domínio: `assets-find` sem `--campaign` = sem filtro (Q5); com `--campaign` usa `assets.domain` da campanha; `--domain X` troca; `--all-domains` bypassa | `cli.py`, `meta.py` | subagente |
| F3.3 | `split` `pick` e `broll_reuse` aplicam o mesmo filtro (campanha vem do contexto do clipe) | `app/factories/edit/people.py`, `app/factories/edit/broll_reuse.py` | subagente |
| F3.4 | Teste de fixture: foto de boxe + campanha `business` → `assets-find knockout` retorna 0; com `--all-domains` retorna a foto; e asset `finance` não aparece em campanha `business` (Q2) | `app/tests/test_assets_find_domain.py` (novo) | subagente |

**Rollback F3:** flag de fallback volta os readers pro modo antigo em 1 commit; readers nunca perdem o caminho antigo até G3 passar.

## F4 — Manifesto de episódio vira export + migração dos restos legados

| # | Passo | Arquivos | Quem |
|---|---|---|---|
| F4.1 | `assets-catalog export --campaign X` regenera `assets/<ep>/_manifest/manifesto.json` (mesmo formato `episode-assets/2` que `load_episode_manifest` já lê) a partir do catálogo + `used_in` | `catalog.py`, `cli.py` | subagente |
| F4.2 | `assets-catalog migrate` (restos legados `cortes/**/_manifest` + manifestos de episódio) seguindo a **regra de migração de dados do usuário**: dry-run que não escreve → `--apply --confirm <sha1 do plano>` → journal com mapa inverso → verificação por sha1 (arquivo existe, mesmo conteúdo) → rollback → nada apagado | `catalog.py`, `cli.py`, `app/tests/test_assets_catalog_migrate.py` | subagente |
| F4.3 | **Q4 decidida (rev. 1): sim** — migrar nesta fase os 2 manifestos de episódio ativos **e** os restos legados `david-benavidez/cortes/**/_manifest/`; os `_manifest/` ficam no lugar como export até o P5 do effects-library (nada apagado aqui) | — | feito |

**Rollback F4:** journal + mapa inverso; `load_episode_manifest` continua lendo v1/v2 durante toda a transição (já normaliza).

## F5 — Docs e fechamento

| # | Passo | Arquivos | Quem |
|---|---|---|---|
| F5.1 | `app/ARCHITECTURE.md` §Biblioteca: catálogo, índice, `domains`, export de manifesto | `app/ARCHITECTURE.md` (+ índice se >40 KB) | eu |
| F5.2 | SKILL.md: comandos `assets-catalog *` na tabela | `.claude/skills/clippia/SKILL.md` | eu |
| F5.3 | `prds.resumo.md`: entrada nova na tabela | `docs/prds/prds.resumo.md` | eu |
| F5.4 | Suíte completa verde (menos as 8 pré-existentes) + `assets-check` 53/63 + `assets-find` com e sem domínio | comandos | eu |

## Dependências entre fases

```
F0 (contrato) ──► F1 (módulo+raiz) ──► F2 (popular) ──► F3 (leituras pelo índice)
                                                        └─► F4 (export + migração, depende de Q4)
                                                              └─► F5 (docs)
```

F3 e F4 podem rodar em paralelo depois de F2 (donos de arquivo diferentes: F3 toca `edit/people.py`/`broll_reuse.py`/`cli.py`, F4 toca `catalog.py` + testes novos — `cli.py` é o único ponto de contato, separar os dois PRs de subagente).
