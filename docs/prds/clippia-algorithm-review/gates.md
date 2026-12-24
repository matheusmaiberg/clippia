# Gates — Revisão do algoritmo do Clippia

**PRD:** `docs/prds/clippia-algorithm-review/prd.md` · **Plano:** `docs/prds/clippia-algorithm-review/plano-implementacao.md`
**Regra:** por fase = subagente implementador → testes existentes verdes → commit(s) semântico(s) → subagente revisor (spec + qualidade) → fix loop até limpo. Só testes existentes (PRD §8); expectativa de teste existente só muda onde o comportamento removido é o objeto do teste (fase `medidas`).
**Evidências:** comandos rodados do worktree com `python -m unittest` (cwd `app/`; o binário global `clippia` aponta para o checkout principal). Detalhe por fase em `progresso.md`. `graphify-out/graph.json` não existe neste repo — `graphify update` pulado em todas as fases.

## G0 — Rede de proteção (F0)

- [x] `clippia test` (suíte inteira) rodada antes da Task 1; resultado registrado no ledger (passou/falhou, contagem). Falha pré-existente vira baseline — não é atribuída às fases seguintes.
  - Evidência: `python -m unittest discover -s tests -p 'test_*.py'` (cwd `app/`) em `cfdc328` → **Ran 2810, FAILED (errors=2, skipped=3)** pré-existentes. Identidades dos 2 errors não capturadas (pipe truncou a saída) — gates seguintes comparam por contagem; o fechamento (G6) rodou salvando a saída completa. Sem commit (baseline).

## G1 — `transcript_source` (Task 1, RF2)

- [x] Artefato produzido por `units_for()` declara `transcript_source` = `"plataforma"` (`.yt/.drive/.tw.json`) ou `"whisper"` (`.json` oficial).
- [x] Doc antigo sem o campo: `UnitIndex.transcript_source is None`, sem erro (Review Focus nº 1).
- [x] `python -m unittest tests.test_core tests.test_workflow` (de `app/`) verde; commit `feat(units): ...` criado; revisão limpa.
  - Evidência: `tests.test_core tests.test_workflow` → **PASS, 32 OK**; extra `test_units_for_plataforma_primeiro_whisper_reserva` → 1 OK; sanidade inline do doc antigo → `None`. Commit **`e26b83d`** `feat(units): registra transcript_source (plataforma|whisper) no artefato units/1`; revisão limpa (0 Critical/Important/Minor). Pós-sync (`4a9e124`) a mesma suíte re-rodou → 32 OK.

## G2 — Medidas fora do caminho crítico (Task 2, RF5)

- [x] Grafo sem a fase `medidas`; `nota`/`moments` sem `medidas` nos `inputs`; `fases.json` sem a fase.
- [x] Saídas idênticas às de hoje com `medidas=["loop"]`: prompt da nota, desempate (inclui `loop`) e coluna `| loop |` no `moments.md` (aceite (d) do PRD §8; Review Focus nº 4).
- [x] `--until medidas` (swarm e workflow) falha com a lista de fases — erro claro, sem hang (Review Focus nº 2).
- [x] `medidas.json` presente quando `medidas` ativa, ausente com `"nenhuma"` (via `_files` da nota).
- [x] `python -m unittest tests.test_swarm_medidas tests.test_workflow tests.test_swarm_moments_md` verde; commits semânticos criados; revisão limpa.
  - Evidência: comando acima → **Ran 88 tests, OK (skipped=1)** (skip pré-existente de asset local); suítes vizinhas `test_swarm_nota/test_swarm_e2e/test_swarm_metrics_nota` → Ran 55 OK. Commits **`8b14092`** `feat(swarm): medidas computadas na nota; fase medidas sai do grafo` + **`2800649`** `test: mapa do workflow e e2e de medidas sem a fase medidas` (expectativas existentes atualizadas no mesmo commit, sem teste novo). Revisão limpa (Focus nº 2 e nº 4 verificados). Ruling R-medidas: o cômputo foi para dentro da nota exatamente para preservar prompt/desempate/coluna (aceite (d)).

## G3 — Pré-voo de roteiro (Task 3, RF1)

- [x] `make_ids`: ERRO de roteiro → `reprovado_no_preflight` **sem** `broll_plan` (nenhuma chamada LLM de B-roll, nenhum `download-asset` a jusante) — aceite (a) do PRD §8.
- [x] ERRO só de `broll_obrigatorio` não bloqueia no escopo `roteiro` (Review Focus nº 3); `broll_receita_sem_suporte` continua bloqueando (nº 5).
- [x] `make_one`: gate de roteiro antes do `visual_plan`.
- [x] AVISO `transcript_source_plataforma` no `preflight.md` quando a fonte é plataforma.
- [x] `python -m unittest tests.test_preflight_viewer_promise tests.test_swarm_make_simple_plus tests.test_make_ids_real tests.test_pendencias tests.test_plano_consolidado` verde; revisão limpa.
  - Evidência: comando acima → **Ran 65 tests, OK (skipped=1)** (skip pré-existente de asset local), após o fix round 1 (`achados_plano` fora do escopo `roteiro` — RF nº 3/aceite (a) vencem a letra do brief). Commits **`d89d5c9`** `feat(preflight): escopo roteiro roda antes do B-roll no swarm make` + **`fa79d68`** `fix(preflight): achados_plano nao entra no escopo roteiro`; re-revisão limpa. Verificação avulsa do `_preflight` real (script temporário não commitado, no relatório da Task 3): roteiro exclui `broll_pendente` do plano, completo mantém, e `broll_receita_sem_suporte` segue ERRO no roteiro.

## G4 — Subetapas do pool nomeadas (Task 4, RF4)

- [x] `swarm.json`/`fases.json` nomeiam, na ordem real de processamento: sinais → heurístico → pregate → viewer_promise/gate; `find`/`signals` declarados debug manual. (O texto original deste gate listava viewer_promise antes do pregate — a ordem real em `pool.py` é pregate por item antes de `viewer_promise` por candidato; vale a ordem real, conforme ledger/relatório da Task 4.)
- [x] Diff sem mudança de `params`/fases (fingerprint inalterado). `tests.test_workflow` verde; revisão limpa.
  - Evidência: `python -m unittest tests.test_workflow` (cwd `app/`, saída em `%TEMP%\task4_test_workflow.txt`) → **Ran 19 tests, OK**. Commit **`2c384dd`** `docs(swarm): nomeia subetapas do pool e declara find/signals como debug manual` (só os campos `nota`/`motivo`); revisão limpa. Minor deferred cosmético: `fases.json:10` diz `pregate.Gate` (instanciado em `pool.py:1244`) em vez de `pregate.Gate.process`.

## G5 — Declarações e dono por raiz (Task 5, RF3+RF6)

- [x] `workflow status` mostra o ramo principal (Concat) declarado e o legado como explícito — aceite (c) do PRD §8 (via texto de `fases.json`, sem fase executável nova).
- [x] Tabela dono-por-raiz em `06-principios-e-portas.md`; nenhuma raiz movida/apagada — aceite (e) do PRD §8.
- [x] `tests.test_workflow` verde; revisão limpa.
  - Evidência: `python -m unittest tests.test_workflow` (cwd `app/`) → **Ran 19 tests, OK**. Commit **`bfd82f0`** `docs(workflow): declara Concat principal e legado sob demanda; tabela de dono por raiz` (só texto: `nota`/motivos LEGADO em `fases.json`, string de help em `cli.py`, subseção em `06-principios-e-portas.md`); revisão limpa. Controlador conferiu `workflow status` real (código do worktree, campanha temporária): exibe motivos LEGADO + subetapas do pool e ausência de `medidas`. Minors deferred: `explicita` sem acento nos textos ASCII de `fases.json`; tabela omite `assets/` na enumeração (incompleto, não errado).

## G6 — Fechamento (Task 6)

- [x] `clippia test` (suíte inteira) verde e ≥ baseline G0.
  - Evidência: `python -m unittest discover -s tests -p 'test_*.py'` (cwd `app/`, saída completa em `%TEMP%\task6-suite.log`) → **Ran 2872 tests in 303.152s, FAILED (errors=2, skipped=3)**, exit 1. Contagem idêntica ao baseline G0 (errors=2, skipped=3; Ran 2810 → 2872 pelo sync com `origin/main`). Errors nomeados: `test_alucinacao_antes_validacao_menor_que_5pc_g97` e `test_alucinacao_apos_validacao_zero_g96` (`test_effects_intent_eval.TestEvalEfeitos`), ambos `UnicodeEncodeError` cp1252 no `≤` de `print` em `app/factories/effects/cli.py:958` — arquivos intocados em `cfdc328..HEAD` (nenhum error novo atribuível à branch; identidades do F0 não foram capturadas, comparação por contagem + escopo). Não é "verde" absoluto: é igual ao baseline, com os 2 errors pré-existentes nomeados.
- [x] `graphify update .` rodado (se houver gráfico) e incluído.
  - Evidência: `graphify-out/graph.json` **não existe** neste repo (conferido no worktree e na raiz) — pulado conforme a constraint condicional, sem inclusão.
- [x] `progresso.md` + este arquivo preenchidos com evidências; cabeçalho do PRD com rulings de §11.
  - Evidência: este preenchimento + `progresso.md` (commits F0–F6 e rulings) + `prd.md` (status e §11 Q1–Q4 resolvidas), no commit de fechamento da Task 6.
- [ ] Revisão final da branch (`main..HEAD`) contra os aceites (a)–(e) limpa. Merge/push: decisão do usuário.
  - Pendente fora da Task 6: por instrução do usuário de 2026-12-24 (revoga o "merge é do usuário" do brief original), PR + merge serão feitos pelo controlador depois da revisão final da branch. A Task 6 não abre PR, não mergeia e não dá push.
