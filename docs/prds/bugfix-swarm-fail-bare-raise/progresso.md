# Progresso - bugfix-swarm-fail-bare-raise

- [x] Fase unica - corrigir bare raise em `swarm.cli._fail` (commit `ff75dfa`).
- [x] Verificacao final e registro.

## Fase unica
Completa (commit `ff75dfa`). Implementador: DONE; revisor: spec OK + qualidade APROVADO, 0 achados.
Correcao:
- `app/factories/agents/swarm/cli.py`: `raise` -> `raise e` no ramo `SystemExit` de `_fail()` (preserva `SystemExit`/code original; corrige PLE0704 e contrato da funcao).
- `app/tests/test_swarm_cli.py`: teste de regressao deterministico (`cli._fail(SystemExit(2), "k")` propaga `SystemExit` com `code == 2`).

## Verificacao final (controller, fresca - 2026-12-16)
- `py -3.12 -m ruff check app --select PLE0704 --output-format=concise` -> `All checks passed!`
- Reproducao pos-fix (PYTHONPATH=app): `cli._fail(SystemExit(2), 'k')` propaga `SystemExit` com code 2 (exit 2), sem `RuntimeError`.
- `py -3.12 -m pytest app/tests/test_swarm_cli.py app/tests/test_arquitetura.py -q` -> **37 passed**.
- Smoke: `from factories.agents.swarm import cli` OK.
- Sem mudanca em settings/receitas/bruto/.llc. Nao rodei clip-review/gatilhos-approve/render. Sem push/PR.

## Observacoes / riscos
- Mudanca minima; chamadores que ja filtram `SystemExit` antes de `_fail()` mantem comportamento. Sem DT novo.
