# Gates — Revisão do algoritmo do Clippia

**PRD:** `docs/prds/clippia-algorithm-review/prd.md` · **Plano:** `docs/prds/clippia-algorithm-review/plano-implementacao.md`
**Regra:** por fase = subagente implementador → testes existentes verdes → commit(s) semântico(s) → subagente revisor (spec + qualidade) → fix loop até limpo. Só testes existentes (PRD §8); expectativa de teste existente só muda onde o comportamento removido é o objeto do teste (fase `medidas`).

## G0 — Rede de proteção (F0)

- [ ] `clippia test` (suíte inteira) rodada antes da Task 1; resultado registrado no ledger (passou/falhou, contagem). Falha pré-existente vira baseline — não é atribuída às fases seguintes.

## G1 — `transcript_source` (Task 1, RF2)

- [ ] Artefato produzido por `units_for()` declara `transcript_source` = `"plataforma"` (`.yt/.drive/.tw.json`) ou `"whisper"` (`.json` oficial).
- [ ] Doc antigo sem o campo: `UnitIndex.transcript_source is None`, sem erro (Review Focus nº 1).
- [ ] `python -m unittest tests.test_core tests.test_workflow` (de `app/`) verde; commit `feat(units): ...` criado; revisão limpa.

## G2 — Medidas fora do caminho crítico (Task 2, RF5)

- [ ] Grafo sem a fase `medidas`; `nota`/`moments` sem `medidas` nos `inputs`; `fases.json` sem a fase.
- [ ] Saídas idênticas às de hoje com `medidas=["loop"]`: prompt da nota, desempate (inclui `loop`) e coluna `| loop |` no `moments.md` (aceite (d) do PRD §8; Review Focus nº 4).
- [ ] `--until medidas` (swarm e workflow) falha com a lista de fases — erro claro, sem hang (Review Focus nº 2).
- [ ] `medidas.json` presente quando `medidas` ativa, ausente com `"nenhuma"` (via `_files` da nota).
- [ ] `python -m unittest tests.test_swarm_medidas tests.test_workflow tests.test_swarm_moments_md` verde; commits semânticos criados; revisão limpa.

## G3 — Pré-voo de roteiro (Task 3, RF1)

- [ ] `make_ids`: ERRO de roteiro → `reprovado_no_preflight` **sem** `broll_plan` (nenhuma chamada LLM de B-roll, nenhum `download-asset` a jusante) — aceite (a) do PRD §8.
- [ ] ERRO só de `broll_obrigatorio` não bloqueia no escopo `roteiro` (Review Focus nº 3); `broll_receita_sem_suporte` continua bloqueando (nº 5).
- [ ] `make_one`: gate de roteiro antes do `visual_plan`.
- [ ] AVISO `transcript_source_plataforma` no `preflight.md` quando a fonte é plataforma.
- [ ] `python -m unittest tests.test_preflight_viewer_promise tests.test_swarm_make_simple_plus tests.test_make_ids_real tests.test_pendencias tests.test_plano_consolidado` verde; revisão limpa.

## G4 — Subetapas do pool nomeadas (Task 4, RF4)

- [ ] `swarm.json`/`fases.json` nomeiam, na ordem real: sinais → heurístico → viewer_promise/gate → pregate; `find`/`signals` declarados debug manual.
- [ ] Diff sem mudança de `params`/fases (fingerprint inalterado). `tests.test_workflow` verde; revisão limpa.

## G5 — Declarações e dono por raiz (Task 5, RF3+RF6)

- [ ] `workflow status` mostra o ramo principal (Concat) declarado e o legado como explícito — aceite (c) do PRD §8 (via texto de `fases.json`, sem fase executável nova).
- [ ] Tabela dono-por-raiz em `06-principios-e-portas.md`; nenhuma raiz movida/apagada — aceite (e) do PRD §8.
- [ ] `tests.test_workflow` verde; revisão limpa.

## G6 — Fechamento (Task 6)

- [ ] `clippia test` (suíte inteira) verde e ≥ baseline G0.
- [ ] `graphify update .` rodado (se houver gráfico) e incluído.
- [ ] `progresso.md` + este arquivo preenchidos com evidências; cabeçalho do PRD com rulings de §11.
- [ ] Revisão final da branch (`main..HEAD`) contra os aceites (a)–(e) limpa. Merge/push: decisão do usuário.
