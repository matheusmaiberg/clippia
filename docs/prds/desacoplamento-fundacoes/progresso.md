# Progresso — Desacoplamento fundações seguras

Branch `feat/desacoplamento-fundacoes` (worktree isolada, base `cb2b86b`). Orquestração: implementador → revisor → julgamento meu → merge/commit meu por parte.

## Julgamento da revisão do PRD (subagente, 2026-12-16)
Veredito do revisor: APROVAR COM AJUSTES. Julguei e **aceitei todos os pontos**:
- C1 (crítico): fachada `effects/api.py` precisa re-exportar `validar_conflitos` + `ativos_do_clip` além de `mesclar_achados` (`helpers.py:26-27` usa as três via `CF`).
- C2 (crítico): `track.py:453` importa `scene_cuts`, não `frame_rgb`. **Ruling:** mover `scene_cuts` junto para `core/frame.py` (sem exceção na guarda) — custo: um mover a mais, mesmo contexto.
- I1: guarda da Parte 3 generalizada para todas as factories exceto `edit`, exceções vazias.
- I2: imports trocados ficam no mesmo ponto (lazy preservado; só `audit/cli.py:15` top-level).
- I3: eager-load de `triggers` via fachada em `graph.py`/`render.py` registrado como aceitável; call sites lazy permanecem lazy.
- M1: guarda `test_effects_api_sem_logica` espelhada, explícita.
- M2: aceite da Parte 3 por guarda AST, não por grep textual.
- M3: `vision/cli.py:32,114,115` listados nominalmente.

## Parte 1 — completa (commit `d184545`, merge meu após revisão aprovada)
Implementador DONE, revisor: spec ✅ + qualidade aprovada, 0 crítico/importante. Testes reportados: arquitetura 19 OK (2 guardas novas), suíte relevante 132 OK, grep `effects.core` no edit = 0, identidade `is` confirmada.
Menores registrados (não bloqueantes, sem loop de correção): guarda de lógica da fachada é espelho fiel do padrão existente (só pega def/class/lambda) e imports em 3 linhas no `graph.py` — cosmético herdado da spec M1.

## Parte 2 — completa (commit `b20307d`, merge meu após revisão aprovada)
Implementador DONE_WITH_CONCERNS; revisor: spec ✅, corpos idênticos por AST, identidade `is` confirmada, patches de `camera.scene_cuts` seguem alcançando `camera.plan` (vision agora usa `core.frame.*` — alvo correto de mock futuro). Testes reportados: arquitetura+vision 26 OK, plano_consolidado+parts 55 OK.
Follow-ups registrados (não bloqueantes): teste commitado para os corpos de `core.frame` (mock de `subprocess.run`, caso imagem-estática sem `-ss`, parse `pts_time`) e para `track.scene_cuts_for`/`face.detect_center` via patch em `core.frame.*`; docstrings de `vision/face.py` ainda citam `edit/camera.py` como texto.

## Estado
- [x] Parte 1 — `effects/api.py` + troca dos 10 imports do edit + guardas
- [x] Parte 2 — `core/frame.py` (`frame_rgb` + `scene_cuts`) + troca em vision + guarda
## Parte 3 — completa (commit `d63aac2`, merge meu após revisão aprovada)
Implementador DONE; revisor: spec ✅ + qualidade aprovada em A e B, varredura AST própria com 66 imports fora do edit e 0 violações. Testes reportados: arquitetura 21 OK (guarda generalizada verde), audit/vision/track/campaign-postsend 117 OK.
Menores registrados (não bloqueantes): guarda nova subsume a do swarm (duplicação benigna mantida por literalidade da spec); `status/cli.py` sem suíte dedicada — ramo lazy de `cmd_status` continua sem execução em teste (padrão pré-existente) e o `try/except` em `status/cli.py:54-58` engoliria regressão; critério "terceiro segmento ≠ api" não flagra `import factories.edit` puro (0 ocorrências hoje).

## Estado
- [x] Parte 1 — `effects/api.py` + troca dos 10 imports do edit + guardas
- [x] Parte 2 — `core/frame.py` (`frame_rgb` + `scene_cuts`) + troca em vision + guarda
- [x] Parte 3 — completar `edit/api.py` (`review`) + fechar bypasses + guarda generalizada
- [x] Verificação final (suítes, grep dos alvos, relatório)

## Verificação final (controlador, fresca — 2026-12-16)
- `py -3.12 -m pytest app/tests/test_arquitetura.py app/tests/test_vision.py app/tests/test_effects_registry_cache.py -q` → **30 passed** (11,76s). Somando as suítes reportadas pelos implementadores por parte (132 + 117, com sobreposição), todas as áreas tocadas foram exercitadas.
- Grep dos alvos: `factories.effects.core` em `factories/edit` = 0; `factories.edit.camera` em `factories/vision` = 0 matches.
- Branch `feat/desacoplamento-fundacoes`: 7 commits sobre `cb2b86b` (PRD + 3 partes + 3 registros), 18 arquivos, +197/−49. Worktree limpa.
- **Pulado:** `graphify update .` — o worktree não tem `graphify-out/graph.json` (artefato ignorado, não viaja com o worktree); rodar no checkout principal após o merge, onde o grafo existe.
- **Pendente de decisão do usuário:** push da branch e abertura do PR no remoto; merge na branch de trabalho dele (`fix/cr-cdp-attach` tem `edit/graph.py` modificado não commitado — possível conflito na linha de import da Parte 1).

## Integração com origin/main (2026-12-16, após o outro agente mergear tracking/broll)
O `origin/main` estava +47 commits (PRs #41–#47: broll-biblioteca/integração/planejador, camera-plan, tracking-desacoplado/TrackDocument). Integrei `origin/main` na branch (merge `c957e36`) dentro do worktree isolado — o checkout principal (`fix/cr-cdp-attach`) não foi tocado.
- **Conflitos (2, só de união):**
  - `edit/api.py`: mantida a adição `review` (Parte 3) + módulos `broll_planner/broll_resolve/broll_slots/broll_texts` do main; `__all__` unificado.
  - `edit/render.py`: mantido `from factories.effects.api import mesclar_achados` (Parte 1) + `broll_resolve` (re-export legado) do main.
- **Ajuste extra:** o arquivo novo `edit/camera_plan.py` (do main) importava `factories.effects.core.{contract,registry}` em 2 métodos → convertido para `factories.effects.api` (completando a Parte 1 sobre o código novo; senão a guarda da Parte 1 falharia).
- **Verificação pós-merge:** grep `factories.effects.core` em produção fora de `effects/` = 0; `factories.edit.*` não-api fora do edit = 0; arquitetura+vision+effects_registry 41 passed; broll/effects/editing/render 195 passed; suíte completa em execução.
