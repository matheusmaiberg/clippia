# Progresso — Desacoplamento fachadas restantes (ciclo 2)

Branch `feat/desacoplamento-ciclo2` (worktree isolada `feat-desacoplamento-ciclo2`, base `2cffa76` = merge do PR #48). Orquestração: por fase, implementador → revisor → julgamento do controller → merge/commit do controller; nunca dois implementadores em paralelo.

## Estado inicial (arquiteto, 2026-12-16)

- [x] Diagnóstico verificado (AST com lazy + `graphify query`/`graph.json`/`GRAPH_REPORT.md` conferidos no código).
- [x] PRD escrito: `docs/prds/desacoplamento-fachadas-restantes/plano.md`.
- [x] PRD julgado pelo controller (2026-12-16): **APROVADO** com D1–D6 aceitas (registro abaixo). Revisão por subagente revisor fica substituída pela revisão do controller nesta etapa; a revisão por subagente é obrigatória em cada fase (implementador → revisor → controller).
- [x] Fase 1 — `vision/api.py` + `core/dictmerge.py` + quebrar `vision → edit` + guardas (commit `74061f9`, merge do controller após revisão aprovada).
- [x] Fase 2 — `moments/api.py` + rotear o swarm + guardas (commit `da7ee0e`, merge do controller após revisão aprovada).
- [x] Fase 3 — `motion/api.py` (`elements`) + rotear edit/swarm + guarda com exceção `interludes` (commit `1ab8c55`, merge do controller após revisão aprovada).
- [x] Fase 4 — `campaign/api.py`, `transcribe/api.py` + guarda genérica de fachadas (commit `39321b3`, merge do controller após revisão aprovada).
- [x] Verificação final (suítes, AST independente, smokes, `graphify update .`, relatório).

**Nenhum código, teste, settings ou receita alterado por este PRD.** Nenhuma suíte rodada sobre mudanças (só leitura/consulta).

## Baseline medido na base `2cffa76`

- Varredura AST em `app/factories/**/*.py` (inclui imports dentro de funções): 19 imports profundos cross-factory a rotear (8 em `edit → vision`; 6 em `agents/swarm → moments`; 3 de `elements` em `edit`/`agents → motion`; 2 em `edit → campaign` e `reference → transcribe`), 1 dependência reversa (`vision/track.py:35 → edit.api.recipe`) e 2 imports de `motion.interludes` em `edit/render.py:541,573` mantidos como exceção (import-time carrega `ai_templates.load_all()`/catálogo, `interludes.py:36-42`).
- Simulação da regra genérica "fora da factory só via `api`" com os 8 alvos que terão `api.py` após as 4 fases (assets, edit, effects, vision, moments, motion, campaign, transcribe): 28 violações na base (0 fora da lista acima), fechadas pelas 19 trocas; + 1 exceção nomeada (`interludes`). Com os alvos atuais (assets, edit, effects), a regra dá 0.
- `graphify`: `app_factories_edit_api` re-exporta 21 módulos do edit (inclui `review`); `edit/render` importa `vision.track`/`vision.trackdoc`; `visual_planner` importa `edit.api` e `motion.elements`; `pool`/`evidence`/`fit`/`pregate`/`retention` importam `moments.*`; `edit/advanced` importa `motion.elements`; `edit/camera_plan`/`edit/graph` importam `vision.trackdoc`; `edit/review` importa `campaign.tracking.TrackingFile`; `reference` importa `transcribe.transcribe_words`. O grafo **não** registra alguns imports lazy (`vision/track.py:35`, `vision/cli.py:32,114,115`) — o AST é a fonte para lazy.
- Import medido: `import factories.edit.api` já carrega `numpy` (e não carrega PIL, `markdown_it`, `vision.track`, `moments`, `motion.interludes`, `campaign.tracking`, `transcribe`); `import factories.agents.swarm.agentes.pool` hoje não carrega `numpy`.
- Fora do escopo (não-objetivos): SCCs internos (swarm 10 arquivos nos ciclos do grafo; `edit/helpers↔render`; `assets/catalog↔manifest↔meta`; `moments/features↔heuristic`), `from factories import stages` (13 call sites), `sources.llc` (biblioteca), `transcribe/repair.py:100 → stages.units`, imports profundos em testes.

## Pontos para o revisor do PRD julgar

- **D1:** manter `motion.interludes` fora de `motion/api.py` e como exceção nomeada em `test_factories_exceto_motion_so_importam_de_motion_pela_api` / `test_factories_com_api_so_sao_importadas_pela_api` (por causa de `ai_templates.load_all()` no import; alternativa de refatorar interludes fica fora).
- **D2:** `moments/api.py` re-exporta `signals` (numpy no import, dependência obrigatória em `pyproject.toml`) vs. deixar `evidence.py:66` como exceção. Proposta do arquiteto: aceitar o eager.
- **D3:** ordem 1 → 2 → 3 → 4; a guarda genérica da Fase 4 depende das fachadas 1-3 mergeadas.
- **D4:** custo de import da Fase 1 (`vision.api` carrega track/face/autocam; numpy já carregado; MediaPipe segue lazy).
- **D5:** non-objectives e candidatos de débito (seção 9 do plano) — confirmar que ficam fora e que minors de revisão entram em `docs/debitos/README.md` no mesmo ciclo (DT-019).
- **D6:** docstring de `edit/api.py:1` desatualizada — deixar como está (cosmético).

## Julgamento do PRD (controller, 2026-12-16)

Veredito: **APROVADO** (escopo seguro, fases independentes, evidência AST + graphify conferida). Decisões:
- **D1 aceita:** `motion.interludes` fora de `motion/api.py`, exceção nomeada `("factories/edit/render.py", "factories.motion.interludes")` nas guardas da Fase 3 e genérica.
- **D2 aceita:** `moments/api.py` re-exporta `signals` (numpy já é dependência obrigatória; sem mudança de saída). Registrar o fato no progresso da Fase 2.
- **D3 aceita:** ordem Fase 1 → 2 → 3 → 4; guarda genérica só na Fase 4.
- **D4 aceita:** custo de import da Fase 1 medido (numpy já carregado por `edit.api`; MediaPipe/PIL/markdown_it/interludes continuam fora).
- **D5 aceita:** não-objetivos ficam fora; débitos candidatos da seção 9 do plano registrados no `docs/debitos/README.md` já neste commit do PRD (DT-029 a DT-033).
- **D6 aceita:** docstring de `edit/api.py:1` intocada neste ciclo (virou DT-033).

## Fases

### Fase 1 — Fronteira `vision` (+ `core/dictmerge.py`)
Completa (commit `74061f9`). Implementador: DONE; revisor (subagente): spec ✅ + qualidade APROVADO, **0 achados** (Crítico/Importante/Menor). Guardas novas: `test_vision_api_sem_logica`, `test_vision_api_reexporta`, `test_factories_exceto_vision_so_importam_de_vision_pela_api`, `test_vision_nao_importa_edit_fora_do_cli`. Testes reportados: `test_arquitetura.py` 25 passed; `test_track.py test_vision.py test_graph_track.py test_editing.py test_render_snapshots.py` 104 passed + 21 subtests; smoke de import ok; AST 0 violações (8/8 imports edit→vision via api; `vision` fora do cli sem `factories.edit`). Controller reconferiu fresco: arquitetura 25 passed e smoke ok. Riscos aceitos: `deep_merge.__module__` = `core.dictmerge`; `vision.api` carrega numpy (já via `edit.api`). Nada novo para débito.

### Fase 2 — Fronteira `moments`
Completa (commit `da7ee0e`). Implementador: DONE; revisor: spec ✅ + qualidade APROVADO, 0 achados. Guardas novas: `test_moments_api_sem_logica`, `test_moments_api_reexporta`, `test_factories_exceto_moments_so_importam_de_moments_pela_api` (exceções vazias). Testes reportados: arquitetura 28 passed; suítes alvo 88 passed + 28 subtests; smoke evidence/pool ok; AST 0 violações fora de `moments/` (6 imports). Controller reconferiu fresco: arquitetura 28 passed e smoke ok. D2 confirmado em runtime: `moments.api` carrega numpy via `signals` (aceito), `swarm.cli` segue sem numpy/moments. Nada novo para débito.

### Fase 3 — Fronteira `motion`
Completa (commit `1ab8c55`). Implementador: DONE; revisor: spec ✅ + qualidade APROVADO, 0 achados. Guardas novas: `test_motion_api_sem_logica`, `test_motion_api_reexporta` (inclui `interludes` fora de `__all__`/`vars`), `test_factories_exceto_motion_so_importam_de_motion_pela_api` com exceção nomeada `("factories/edit/render.py","factories.motion.interludes")`. Testes reportados: arquitetura 31 passed; suíte alvo 80 passed + 23 subtests; smoke `ok` (motion.api não carrega interludes); AST só `render.py:541,573` permanecem lazy em interludes. Controller reconferiu fresco: arquitetura 31 passed e smoke ok. D1 respeitado.

### Fase 4 — Fronteiras `campaign`/`transcribe` + guarda genérica
Completa (commit `39321b3`). Implementador: DONE; revisor: spec ✅ + qualidade APROVADO, 0 achados. Guardas novas: `test_campaign_api_sem_logica`, `test_campaign_api_reexporta`, `test_transcribe_api_sem_logica`, `test_transcribe_api_reexporta`, `test_factories_com_api_so_sao_importadas_pela_api` (genérica; alvos via `fc.iter_dirs()`, exceção nomeada única `("factories/edit/render.py","factories.motion.interludes")`). Testes reportados: 77 passed na bateria da fase; smoke ok. Controller reconferiu fresco: arquitetura 36 passed; suíte alvo agregada das 4 fases 302 passed + 53 subtests (1 warning pré-existente deprecation `podcasts/standard`).

## Verificação final (controller, fresca — 2026-12-16)
- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` → **36 passed** (25.4s). (O delta 21→36 cobre as 15 guardas novas adicionadas nas Fases 1–4.)
- Suíte alvo agregada das 4 fases (25 arquivos de teste listados no PRD): **302 passed, 1 warning, 53 subtests**.
- Smokes de import: `factories.edit.api`, `factories.vision.api`, `factories.moments.api`, `factories.motion.api`, `factories.campaign.api`, `factories.transcribe.api` OK; `factories.edit.review` OK; `vision.track` sem import de `factories.edit` (AST) OK.
- Varredura AST independente (regra da guarda genérica, fora de teste): ALVOS = assets/campaign/edit/effects/moments/motion/transcribe/vision → **0 violações**; exceção única confirmada = `factories/edit/render.py -> factories.motion.interludes` (X1/X2, D1). `vision` fora do `cli.py` sem `factories.edit` → 0.
- `graphify update .` executado na worktree (AST only): 28 arquivos re-extraídos, grafo 17924 nós / 38053 arestas / 899 comunidades. `graphify-out/` segue ignorado e **não** entrou no commit (`git status -- graphify-out` vazio).
- Sem mudança em `settings/`, receitas, `bruto/`, outputs ou comportamento de render. Não rodei `clip-review`/`gatilhos-approve`/render (proibidos).

## Débitos (regra DT-019)

Qualquer Minor/Important não bloqueante apontado pela revisão deve ser registrado em `docs/debitos/README.md` no mesmo ciclo (linhas 11-12; DT-019 na linha 56), não apenas em `.superpowers/sdd/`. Candidatos já levantados neste desenho estão na seção 9 do plano (estágio→estágio em `transcribe/repair.py:100`, exceção de `interludes`, `sources.llc`, usos privados em `pool.py:410` e `render.py:784`, limitação de `from factories import <alvo>` nas guardas, docstring de `edit/api.py:1`).
