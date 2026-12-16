# Plano de implementação — PRD Planejador único de B-roll

**PRD:** `prd.md` (mesmo diretório) · **Pré-requisito:** contrato de candidatos do PRD-1 (`../broll-biblioteca/prd.md`) fechado (G2). **Status:** proposto, aguardando OK.
**Regras:** golden `broll.md` é o juiz — byte-idêntico na F1, diff revisado na F2. Nenhum teste real em `Cortes/`; nada de render/download.

## F0 — Caracterização dos dois planejadores

- [ ] Fixtures: receita `cada=5` e `cada=17`; spec com `phases[hook]`; spec com `broll[]` manual existente; trecho sem palavra concreta; gancho > `cada-min`.
- [ ] Para cada fixture: saída de A e de B lado a lado (teste de caracterização, sem mudar código de produção).
- [ ] Confirmar/refutar hipótese R2 (`overrides` em `make.py:517` vs `:532`).

**Arquivos:** `app/tests/test_broll_plan.py`, `app/tests/test_broll_slots.py` (novos casos).
**Rollback:** n/a.

## F1 — Split puro sem mudar saída (equivale à antiga "abordagem A")

- [ ] `broll_plan.py` fica só com formato (+ RF6 em `to_items`).
- [ ] `broll_texts.py` recebe `textos_do_plano` (comportamento idêntico, lote único ainda).
- [ ] `montar_plano_broll` recebe índice/gatilhos-objeto/textos injetados (RF7), assinatura externa igual.
- [ ] Golden byte-idêntico; suíte `test_broll_*` + `test_swarm_make_simple_plus` verdes.

**Arquivos:** `app/factories/edit/broll_plan.py`, `broll_texts.py` (novo), `broll_slots.py` (só primitivos depois da F2 — na F1 `plan/select` ainda existem), `app/factories/edit/api.py`, testes.
**Rollback:** reverter por arquivo; shims mantêm imports antigos.

## F2 — Planejador único (§7.2) + identidade (RF1–RF4)

- [ ] `broll_planner.py`: implementa a matriz; `helpers.py` passa a sugerir slots por ele.
- [ ] `plan/select` de `broll_slots.py` removidos; `zonas/candidates/fit/params` ficam.
- [ ] Identidade receita-aware (RF3) + `mesclar` validado (RF4) com aviso no cabeçalho.
- [ ] Golden regenerado **só** onde a matriz muda a saída; diff revisado item a item no PR.

**Arquivos:** `app/factories/edit/broll_planner.py` (novo), `broll_slots.py`, `broll_plan.py`, `helpers.py`, testes (`test_broll_*`, golden em `app/tests/golden/broll_plano/`).
**Rollback:** restaurar `plan/select` via shim (código sai em commit separado do switch de consumidor).

## F3 — Lotes de IA com degradação (RF5)

- [ ] `textos_do_plano` em lotes; erro/`BudgetExceeded` degrada só o lote.
- [ ] Custo reportado soma lotes; comportamento `[sem_ia]` por lote visível no cabeçalho.

**Arquivos:** `app/factories/edit/broll_texts.py`, `app/tests/test_broll_plan.py`.
**Rollback:** lote único volta com 1 constante.

## F4 (opcional, condicionada) — Factory física

Só se existir consumidor fora de edit/swarm: mover módulos para `factories/broll/` + `factory.json` + guarda em `test_arquitetura.py`; shims em `edit` até PR de limpeza. Sem consumidor novo, esta fase **não** acontece.

## Fora deste plano

Precedência spec×plano, `render_key`, params único no render, `_broll_inline` — PRD-3 (`../broll-integracao/`).
