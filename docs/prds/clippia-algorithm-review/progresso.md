# Progresso — Revisão do algoritmo do Clippia (F0–F6)

**Branch:** `feat/clippia-algorithm-review` · **Worktree:** `clippia-algorithm-review`
**Base:** `cfdc328` · **PRD:** `docs/prds/clippia-algorithm-review/prd.md` · **Gates:** `gates.md` (mesma pasta)

Testes por tarefa/suíte rodados do worktree com `python -m unittest` (cwd `app/`) — nunca o
binário global `clippia`, que aponta para o checkout principal (ruling de processo no ledger).
Só testes existentes (PRD §8); expectativa de teste existente só mudou onde o comportamento
removido (fase `medidas`, gate de roteiro) era o objeto do teste. `graphify-out/graph.json`
não existe neste repo — `graphify update` pulado em todas as fases (constraint condicional).

## Commits por fase

| Fase | Gate/Task | Commit(s) | Resumo | Teste (existente, workdir `app/`) |
|---|---|---|---|---|
| F0 | G0 | — (baseline em `cfdc328`) | Rede de proteção antes da Task 1 | `python -m unittest discover -s tests -p 'test_*.py'` → **Ran 2810, FAILED (errors=2, skipped=3)** pré-existentes; identidades dos 2 errors não capturadas no F0 (saída truncada por pipe) |
| F1/RF2 | G1/Task 1 | `e26b83d` feat(units): registra transcript_source (plataforma\|whisper) no artefato units/1 | Campo aditivo `transcript_source` em `units/1`; doc antigo sem o campo → `None` (Review Focus nº 1) | `tests.test_core tests.test_workflow` → **32 OK**; extra `test_units_for_plataforma_primeiro_whisper_reserva` → 1 OK. Revisão limpa |
| sync | — | `4a9e124` merge: sincroniza feat/clippia-algorithm-review com origin/main pos-PR82 | Merge de `origin/main` (PRs #63/#67/#69/#70) sem conflitos; linhas-âncora da Task 3 conferidas pós-merge, idênticas ao plano | `tests.test_core tests.test_workflow` pós-merge → **32 OK** |
| F2/RF5 | G2/Task 2 | `8b14092` feat(swarm): medidas computadas na nota; fase medidas sai do grafo · `2800649` test: mapa do workflow e e2e de medidas sem a fase medidas | Fase `medidas` fora de `swarm.json`/`fases.json`; nota computa as medidas internamente, preservando prompt, desempate `loop` e coluna `\| loop \|` (aceite (d)); `--until medidas` falha com a lista de fases (Focus nº 2) | `tests.test_swarm_medidas tests.test_workflow tests.test_swarm_moments_md` → **Ran 88, OK (skipped=1)**; vizinhas (`test_swarm_nota/test_swarm_e2e/test_swarm_metrics_nota`) → Ran 55 OK. Revisão limpa |
| F3/RF1 | G3/Task 3 | `d89d5c9` feat(preflight): escopo roteiro roda antes do B-roll no swarm make · `fa79d68` fix(preflight): achados_plano nao entra no escopo roteiro | Escopo `roteiro` de `preflight()` antes de `broll_plan`/`visual_plan`; `broll_obrigatorio` (material) não bloqueia no roteiro (Focus nº 3, fix round 1), `broll_receita_sem_suporte` continua ERRO (nº 5); AVISO `transcript_source_plataforma` | `tests.test_preflight_viewer_promise tests.test_swarm_make_simple_plus tests.test_make_ids_real tests.test_pendencias tests.test_plano_consolidado` → **Ran 65, OK (skipped=1)** (após o fix). Revisão limpa após fix round 1 |
| F4/RF4 | G4/Task 4 | `2c384dd` docs(swarm): nomeia subetapas do pool e declara find/signals como debug manual | Subetapas nomeadas na ordem real de processamento: sinais → heurístico → pregate → viewer_promise/gate (brief estava invertido nos dois últimos; código real confere em `pool.py`); só texto em `nota`/`motivo`, fingerprint inalterado | `tests.test_workflow` → **Ran 19 OK**. Revisão limpa |
| F5/RF3+RF6 | G5/Task 5 | `bfd82f0` docs(workflow): declara Concat principal e legado sob demanda; tabela de dono por raiz | `fases.json` declara Concat principal (sem fase executável, R-RF3/A8) e `clip_json`→`render` LEGADO sob demanda explícita; help do `workflow make` idem; tabela dono-por-raiz em `06-principios-e-portas.md` | `tests.test_workflow` → **Ran 19 OK**; controlador conferiu `workflow status` real (motivos LEGADO + subetapas do pool, sem `medidas`). Revisão limpa |
| F6 | G6/Task 6 | este fechamento (docs) | Suíte inteira no worktree + `progresso.md`/`gates.md`/cabeçalho do PRD preenchidos; sem mudança de comportamento de código | Suíte inteira (abaixo) |

## Suíte inteira do fechamento (F6/G6)

Comando (workdir `<worktree>/app`, saída completa em `%TEMP%\task6-suite.log`, resumo extraído dele):

```
python -m unittest discover -s tests -p 'test_*.py'
→ Ran 2872 tests in 303.152s — FAILED (errors=2, skipped=3)
```

- Baseline F0 (`cfdc328`): Ran 2810, FAILED (errors=2, skipped=3). Contagem de errors/skipped
  idêntica; Ran maior pelos testes trazidos pelo sync com `origin/main` (`4a9e124`).
- Errors nomeados (2, nenhum `FAIL:`):
  `ERROR: test_alucinacao_antes_validacao_menor_que_5pc_g97 (test_effects_intent_eval.TestEvalEfeitos...)` e
  `ERROR: test_alucinacao_apos_validacao_zero_g96 (test_effects_intent_eval.TestEvalEfeitos...)` —
  ambos `UnicodeEncodeError` (cp1252 não codifica `≤`) em `print` de `app/factories/effects/cli.py:958`.
- As identidades do baseline F0 não foram capturadas (ledger), então a comparação é por
  contagem + escopo: `effects/cli.py` e `test_effects_intent_eval.py` não aparecem em
  `git log cfdc328..HEAD` (intocados pelas Tasks 1–5 e pelo sync). Nenhum error novo atribuível à branch.

## Rulings

- **R-Q1 (PRD §11.1):** pré-voo de roteiro = regra interna ao `swarm make`, sem artefato novo e
  sem fase nova no `fases.json` (resolve R1/A8). Entregue na Task 3.
- **R-Q2 (PRD §11.2):** align por janela **fora** deste plano — follow-up separado, com custo
  wav2vec2/janela medido antes (R3). Este plano entrega só o registro `transcript_source` + AVISO.
- **R-Q3 (PRD §11.3):** legado declarado fora da rota padrão só por texto (`fases.json`
  motivos/`nota` + help do `workflow make`); `clip`/`render`/`swarm make` seguem sob demanda explícita.
- **R-Q4 (PRD §11.4):** tabela de dono por raiz neste PRD (RF6) **e** formalizada como doc de
  arquitetura em `docs/planejamento/arquitetura/06-principios-e-portas.md` (Task 5).
- **R-medidas:** alternativa B do PRD §6 quebraria o aceite (d) — `loop.score` desempata e entra
  no prompt. Fase sai do grafo, cômputo vai para dentro da nota (`medidas.run(ctx)`), saídas
  idênticas com `medidas=["loop"]`. Aprovado pelo usuário na revisão do plano.
- **R-RF3:** nenhuma fase executável `concat` no `fases.json` (Concat é MCP/skill do editor, não
  argv; fase com `gera=[]` nunca fica pronta — A8). Só declaração textual.
- **Processo:** testes do worktree via `python -m unittest` (cwd `app/`), nunca o binário global
  `clippia`; implementadores nunca em paralelo; commit só ao fim da verificação verde da tarefa.
- **2026-12-24 (usuário):** PR + merge autorizados ao controlador após a revisão final da branch —
  a Task 6 **não** abre PR, não mergeia e não dá push (revoga o Step 4 do brief).

## Minors deferred (triagem na revisão final da branch — não bloqueantes)

- Task 2: `test_swarm_medidas.py:511-519` compara dois runs da mesma configuração (tautológico isolado); intenção preservada por testes vizinhos reforçados.
- Task 3: fake em `test_swarm_make_simple_plus.py:91-92` devolve `erros=[]` incondicional no escopo roteiro (fiel p/ material; regressão de ERRO factual de roteiro não detectada nessas suítes).
- Task 4: `fases.json:10` diz `pregate.Gate` onde o objeto é instanciado antes dos sinais (`pool.py:1244`); alinhar p/ `pregate.Gate.process` é cosmético/opcional.
- Task 5: (a) `fases.json` usa `explicita` sem acento nos textos novos (arquivo ASCII); (b) tabela de dono omite `assets/` na enumeração de pastas (`paths.yaml:24`) — incompleto, não errado.

## Pendente após a Task 6

- Revisão final da branch (`main..HEAD`) contra os aceites (a)–(e) do PRD §8 — pelo controlador/revisor.
- PR + merge de `feat/clippia-algorithm-review` e limpeza de branches comprovadamente mergeadas — pelo controlador (autorizado pelo usuário em 2026-12-24; fora do escopo desta tarefa).
- Follow-up pós-merge anotado no ledger: teste old-system × new-system de moments na campanha Howard Lutnick (ep5: comparar run novo com o run gravado `20261222-022941`).
