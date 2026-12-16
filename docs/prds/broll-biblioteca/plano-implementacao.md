# Plano de implementação — PRD Biblioteca de mídia consultável para B-roll

**PRD:** `prd.md` (mesmo diretório) · **Status:** proposto, aguardando OK
**Regras da execução:** somente testes locais (`clippia test` por arquivo); nada em `Cortes/` real; WIP alheio na árvore (`janela-*/recipe.yaml`, goldens) **não** é tocado nem entra no baseline — F0 registra o SHA e roda com a árvore como está, sem capturar esses arquivos como comportamento-alvo.

## F0 — Caracterização antes de mover (gate dos gates)

- [ ] Baseline: `test_broll_reuse.py`, `test_assets_catalog*.py`, `test_asset_resolve.py`, `test_broll_asset_ref.py` verdes; registrar saída.
- [ ] Teste que falha (hoje): fixture com asset só na biblioteca global (catálogo) ⇒ `build_index` **não** o enxerga (prova P1).
- [ ] Teste que falha (hoje): item `ai_generated=None`/sem `read_by` ⇒ `preencher` promove a `ok` (prova P3).

**Arquivos:** só testes. **Rollback:** n/a (nada muda).

## F1 — Gate único de promoção (RF3) — quick-win

- [ ] `_item` carrega `flags` (`revisado`, `sensitive`, `ai_generated`, `licenca` via `assets.api`/`usable()`).
- [ ] `preencher`: só promove a `ok` quem passa RF3; demais viram sugestão retornada (não gravada).
- [ ] Query: `busca` (EN) + palavra; `mostrar` fora do score; regra de dígitos no `tokens` com teste.

**Arquivos:** `app/factories/edit/broll_reuse.py`, `app/tests/test_broll_reuse.py`.
**Rollback:** reverter o arquivo; comportamento volta ao limiar atual.

## F2 — Projeção do catálogo como fonte do índice (RF1, RF2, RF6)

- [ ] `catalog.py`: `duration_s` na projeção (Q1: em memória, sem mudar schema persistido).
- [ ] `assets/api.py`: exporta projeção de vídeos com flags.
- [ ] `broll_reuse.build_index`: consome projeção + episódios da campanha + sidecars legados de `cortes/` (adapter); assinatura externa inalterada.
- [ ] `preflight.broll_meta`: delega à leitura única de `assets`.
- [ ] Suíte `assets*` + `broll_reuse` inteiras verdes.

**Arquivos:** `app/factories/assets/catalog.py`, `app/factories/assets/api.py`, `app/factories/edit/broll_reuse.py`, `app/factories/edit/preflight.py` (só `broll_meta`), testes dos dois lados.
**Rollback:** adapter desliga por retorno à varredura antiga (branch de 1 linha); índice do catálogo não muda no disco.

## F3 — Download alimenta a projeção (RF5)

- [ ] `download_asset` chama a porta de atualização da projeção ao concluir com sucesso.
- [ ] Teste: download em fixture ⇒ item aparece em `build_index` do reuso na mesma execução.

**Arquivos:** `app/factories/download/asset.py`, `app/tests/test_download*.py` (existente aplicável).
**Rollback:** remover a chamada; download continua gravando só o manifesto do episódio (como hoje).

## Fora deste plano

- Factory `factories/broll/` (PRD-2), planejador (PRD-2), validação/resolve/render (PRD-3).
- Migração de sidecars legados; qualquer escrita em árvore real do usuário.
