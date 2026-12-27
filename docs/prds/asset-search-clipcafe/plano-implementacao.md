# Plano — `clippia asset search` (clip.cafe via requisição) + `download-asset --from`

> **For agentic workers:** execute tarefa a tarefa, checkbox marcada ao fechar. Plano enxuto por decisão do usuário (2026-12-26: implementar direto, rápido).

**Goal:** busca externa de B-roll por requisição JSON ao clip.cafe (sem DOM/browser), com download oficial do candidato via preview em folha.

**Spec:** `docs/prds/asset-search-clipcafe/prd.md` (design aprovado 2026-12-26).

**Global Constraints:** saídas só via `settings/*.yaml`; `bruto/` somente leitura; library-first; folha final + visão são os portões; erros nomeados (`429`/não-JSON); sem login nesta fase; escrita atômica; `origin` no topo do item do manifesto.

**Review Focus:** (1) mp4Url anônimo barrado → erro nomeado, nunca sessão escondida; (2) `429` da busca não pode derrubar a seção library; (3) candidato excluído na denylist nunca aparece nem gera preview; (4) preview não aprova asset — folha final continua portão; (5) janela fora dos limites do clipe nunca vira recorte quebrado.

---

### Fase 0 — Spikes de mídia (descartáveis, gate) — FEITA 2026-12-26

- [x] **S1/S2/S5 executados:** mp4 anônimo 206 c/ range, ffmpeg corta dele em 0,5 s; 4 frames do HLS = 168 KB total; poster 200. Preview vai de mp4 (mais barato que HLS).
  - S1: mp4 anônimo OK, seek/range OK → mídia direta (não yt-dlp)
  - S2: custo dentro do teto (~2 MB/~10 s) → frames do mp4
  - S5: re-resolução por id sem endpoint → `candidate.json` no preview

> Builder-check (2026-12-26): preview mora só dentro do `download-asset --from` (search nunca gasta visão); erro externo vira `external_error` sem derrubar library; folha final reprovando = comportamento atual (item p/ revisão humana, sem denylist automático); override `--start/--dur` só com flag explícita; conceito via `--concept` (precedência: flag > `candidate.json` > `--note`; sem nenhum, erro nomeado).

### Task 1: Adaptador clip.cafe + `Candidate` — FEITA

**Files:**
- Create: `app/factories/assets/search/__init__.py`, `candidates.py`, `clipcafe.py`
- Test: `app/tests/test_asset_search_clipcafe.py`

**Interfaces:**
- Produces: `Candidate` (dataclass, campos do §8.1 do PRD); `ClipCafeClient(transport=None)` com `search(query, scope="visual", filtros=None, limit=90) -> SearchResult{total, candidates, error, raw}`; `anchor(clip_id, q) -> dict|None`; `ClipCafeError` com `code` (`rate_limited`/`non_json`/`http`) e `retry_after`.

- [ ] teste com fixture JSON (página 0 real sanitizada) → candidatos mapeados; 429 → `ClipCafeError(rate_limited)`; HTML → `non_json`
- [ ] implementar (urllib stdlib, transporte injetável)
- [ ] rodar: `clippia test` filtrado ao arquivo novo

### Task 2: `clippia asset search` (library + external) — FEITA (`asset-search`)

**Files:**
- Modify: `app/factories/assets/cli.py` (parser `asset search` + cmd), `app/tests/test_cli_registry.py` (comando novo em `COMANDOS_ANTIGOS`), `app/factories/assets/factory.json` (se declarar comandos)
- Test: `app/tests/test_asset_search_cli.py`

**Interfaces:**
- Consumes: Task 1; `catalog.buscar_videos` + `meta.terms` (library, como `cmd_assets_find --video`); denylist `preview.ler_indice`/`buscar`.
- Produces: `dados{library, external, total_external, excluded_count, external_error}` sob `--json` global; flags `--scope/--provider/--limit/--external-only/--library-only/--campaign/--domain/--all-domains` + passthrough de filtros (§8.2).

- [ ] teste: transporte falso → duas seções; excluído filtrado c/ backfill; 429 → library sai + `external_error`
- [ ] implementar cmd + parser; retorno dict vira `dados` (padrão `cmd_assets_preview_list`)
- [ ] registry verde; `clippia asset search --help` confere

### Task 3: Preview por folha + veredito de visão — FEITA

**Files:**
- Create: `app/factories/assets/search/preview.py`
- Modify: `app/factories/assets/preview.py` (namespaced ids `clipcafe:<id>` na denylist; `source` default youtube)
- Test: `app/tests/test_asset_search_preview.py`

**Interfaces:**
- Produces: `preview_candidate(candidate, conceito, runner=..., describer=None) -> Verdict{blocked, motivo, best_window, raw}`; folha em `research-previews/clipcafe-<id>/cheat.jpg` + linha no índice; aprovado cacheado por candidato+conceito.

- [ ] teste: ffmpeg falso gera folha; visão falsa diz texto visível → `blocked` + `excluido` no índice + pasta apagada
- [ ] implementar (frames 0/25/50/75% do HLS ou mp4 conforme Fase 0; prompt novo em `prompt_store`)

### Task 4: `download-asset --from clipcafe:<id>` — FEITA

**Files:**
- Modify: `app/factories/download/cli.py` (`--from`, `--concept`, `--skip-preview`; `--url/--start/--dur` opcionais), `app/factories/download/asset.py` (ramo: mídia direta → janela → cauda compartilhada; `origin` no item; reuso por `origin`)
- Test: estender `app/tests/test_download.py`

**Interfaces:**
- Consumes: Tasks 1–3. Produces: item do manifesto com `origin{provider, clip_id, slug, imdb, movie_slug, query, scope, sim, scene, match_in, preview_verdict}`; `asset:<sha12>` como hoje.

- [ ] teste: preview reprovado → nenhum arquivo; aprovado → item com `origin`; override `--start/--dur` dispensa preview; `--skip-preview` sem janela → erro nomeado
- [ ] implementar ramo reutilizando a cauda (folha→visão→manifesto→refresh) sem duplicar
- [ ] smoke real: 1 conceito de ponta a ponta; `clippia test` verde

### Task 5: Docs — FEITA

- [x] `referencias/garimpo-broll.md`: passo 2 ganha o clip.cafe (requisição) antes dos Shorts; SKILL do clippia: linhas do mapa de comandos.

## Pós-revisão (2026-12-26) — correções aplicadas

Revisão crítica reprovou com 3 bloqueantes + moderados; tudo corrigido e coberto por teste: denylist consultada no `--from`/preview antes da rede (leitura local do índice); validação nomeada das combinações de flags no `download-asset`; conceito invisível aborta só o download (sem denylist); tiles com timestamp queimado; âncora de diálogo ligada (sem exigir `ok`); probe do arquivo do provedor antes de promover; override clampado; tempdir sob `.metadata/logs` com sweep; reuso/pendente por origin com tolerância única; `--limit` 1–90; `source.site="clip.cafe"`; `origin` copiado no merge do catálogo.

Smoke real: busca viva 123 candidatos; download override gravou item com `origin` completo no manifesto de guillaume-dulude (pendente honesto com a visão NVIDIA em 503 screening; preview com visão pendente de re-teste quando o provedor voltar — fallback pro modelo backup já ligado).

## Self-review

- Cobertura: §8.1→T1, §8.2→T2, §8.3→T1, §8.4→T3, §8.5→T4, §8.6→T1/T2/T4, §8.7→T3, §9→Fase 0, §10→testes por tarefa, §12 critérios→smoke T4. Sem gaps.
- Tipos: `Candidate`/`SearchResult`/`Verdict` definidos na Task 1/3 e consumidos sem renomear depois.
