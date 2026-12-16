# Gates — PRD Biblioteca de mídia consultável para B-roll

Critério de pronto por fase. Falha em qualquer gate = fase não fecha.

## G0 — Baseline e prova dos defeitos (F0)

- [ ] Suítes `test_broll_reuse`, `test_assets_catalog*`, `test_asset_resolve`, `test_broll_asset_ref` verdes **antes** da mudança; saída registrada no progresso.
- [ ] Teste novo falha hoje por P1 (asset só no catálogo invisível ao reuso) e por P3 (`ok` sem revisão) — os dois viram o aceite de F1/F2.

## G1 — Gate único de promoção (F1)

- [ ] Item com `ai_generated=None`, ou `read_by` vazio, ou `sensitive` não-vazio, ou licença reprovada por `usable()` **nunca** sai de `preencher` com `status="ok"`.
- [ ] Item plenamente revisado continua promovendo com o mesmo `score/src_start` de hoje (ranking regressivo coberto por `test_broll_reuse`).
- [ ] `mostrar` fora do score: trocar o texto PT de um ponto não muda o candidato escolhido (teste).

## G2 — Projeção como fonte (F2)

- [ ] Asset presente só no catálogo/biblioteca aparece em `build_index` e pode ser rankeado.
- [ ] Filtro de duração: candidato com `duration_s` menor que o ponto continua excluído (regressão de P5 coberta).
- [ ] Sidecar legado em `cortes/*/assets/_manifest` continua entrando no índice (compat).
- [ ] `documentos`/`Cortes` reais intactos: `clippia test` não escreve fora de temp (conferir listagem antes/depois, molde dos gates existentes).

## G3 — Download → reuso (F3)

- [ ] Após `download_asset` em fixture, o item é retornado por `build_index` **sem** rebuild manual.
- [ ] Nenhum arquivo é movido/renomeado pelo download além do comportamento atual.

## G4 — Arquitetura

- [ ] `broll_reuse` não importa `edit.*` além do atual; a projeção vem de `factories.assets.api` (porta da factory dona).
- [ ] Nenhuma factory nova criada; nenhum caminho fora de `settings/*.yaml`.
