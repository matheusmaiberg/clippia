# Gates — Catálogo único da biblioteca de assets

**PRD pai:** `prd.md` · cada gate é objetivo: passa/falha por comando ou teste, sem juicio.

## G0 — Contrato (fim da F0)

- [ ] `asset/1` e `catalog-index/1` existem em `app/core/asset_schema.py` com normalize idempotente
- [ ] `pytest app/tests/test_assets_schema.py -q` verde (inclui os testes novos de `domains`/`not_for`)
- [ ] `prompts-check` valida `asset_describe_v2.md` (`problems() == []`)
- [ ] `asset_describe_v1.md` ainda existe (não apagado — só o ponteiro no código muda)

## G1 — Raiz e módulo (fim da F1)

- [ ] `roots.biblioteca` preenchida em `settings/paths.yaml` (valor decidido na Q1) e `BIBLIOTECA_ROOT` resolve; sem valor → fallback `content/assets`
- [ ] `clippia assets-catalog --help` lista `build|check|export|migrate`
- [ ] `test_cli_registry.py` e `test_cli_output.py` verdes (comando novo registrado)
- [ ] `content/` intocado: `git status` sem arquivo novo em `content/` (é gitignored, então verificar por varredura: nenhum arquivo novo com mtime de hoje em `content/assets`)

## G2 — Catálogo populado (fim da F2)

- [ ] `clippia assets-catalog build` gera `_catalogo/` com **um JSON por sha1**; contagem = 63 (global) + itens dos 2 manifestos de episódio ativos, 0 órfãos
- [ ] `clippia assets-catalog check` → ok, 0 divergências de sha1
- [ ] `build` duas vezes → `index.json` idêntico byte a byte (determinístico)
- [ ] `build` em < 2 s para 63 itens (medido no log)
- [ ] Backfill do `asset_describe_v2`: 40/40 sidecars de imagem com `domains` preenchido e `read_by` = modelo + data do dia; re-run do `assets-describe --force` → 0 requisições novas (cache)

## G3 — Leituras pelo índice (fim da F3)

- [ ] Teste instrumentado: `assets-find` e `assets-check` com índice presente fazem **0 aberturas de sidecar** (contador no teste)
- [ ] Sem índice (pasta `_catalogo` renomeada num teste) → fallback pro modo antigo, mesmo resultado
- [ ] Filtro de domínio: fixture foto de boxe + campanha com `domain: business` → `assets-find knockout` = 0 resultados; `--all-domains` = retorna a foto; `--domain combat-sports` = retorna
- [ ] `split`/`pick` e `broll_reuse` passam no mesmo filtro (teste em `test_broll_reuse.py` + novo de pick)
- [ ] `pytest app/tests -q` verde menos as 8 pré-existentes; em especial `test_asset_resolve`, `test_assets_migrate`, `test_download`, `test_broll_asset_ref`

## G4 — Migração de dados do usuário (fim da F4) — TEM OS 4 ITENS OBRIGATÓRIOS

- [ ] **Dry-run não escreve**: rodar `assets-catalog migrate` sem `--apply` em cima dos 2 manifestos de episódio + restos legados → 0 arquivos alterados (verificado por mtime/hash antes-depois)
- [ ] **`--apply --confirm <sha1 do plano>`**: sem o confirm exato o comando para com erro; com confirm errado idem
- [ ] **Journal + mapa inverso**: arquivo de journal gravado com, para cada item movido, `{de, para, sha1}`; rollback restaura (teste restaura num tmp)
- [ ] **Verificação por sha1 + rollback + nada apagado**: após apply, cada arquivo referenciado existe com o mesmo sha1; `check` verde; teste de rollback devolve o estado inicial byte a byte
- [ ] `load_episode_manifest` continua lendo o manifesto exportado (v2) — teste existente `test_cliplayout_write.py` verde

## G5 — Fechamento (fim da F5)

- [ ] `app/ARCHITECTURE.md` §Biblioteca documenta catálogo/índice/domínios/export
- [ ] SKILL.md lista `assets-catalog *`
- [ ] `prds.resumo.md` tem a linha do PRD
- [ ] `clippia assets-check` = 53/63 (inalterado); `clippia assets-find knockout victory` = Tyson no topo, só domínio combat-sports quando a campanha declarar
- [ ] Suíte completa: `1182+ passed`, falhando só as 8 pré-existentes documentadas
