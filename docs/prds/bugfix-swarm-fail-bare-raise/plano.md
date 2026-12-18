# PRD - Bugfix: bare raise invalido em swarm.cli._fail

## 1. Contexto

Caca de bugs apos `bugfix-undefined-names-f821`.
`py -3.12 -m ruff check app --select PLE0704 --output-format=concise` aponta:

- `app/factories/agents/swarm/cli.py:46:9: PLE0704 Bare raise statement is not inside an exception handler`

Reproducao em runtime (worktree, `PYTHONPATH=app`):

```python
from factories.agents.swarm import cli
cli._fail(SystemExit(2), 'k')
# imprime "ERRO: SystemExit: 2" e depois levanta RuntimeError: No active exception to reraise
```

## 2. Causa raiz

`_fail()` trata `SystemExit` com `raise` puro, mas `_fail()` nao esta dentro de um bloco `except`; portanto nao ha excecao ativa para re-erguer. O resultado e `RuntimeError` em vez de propagar o `SystemExit` original.

Hoje os chamadores filtram `SystemExit` antes de chamar `_fail()` (`except SystemExit: ... raise; except Exception as e: _fail(e, key)`), entao o ramo e latente; ainda assim e defeito real (contrato da funcao quebrado / lint PLE0704).

## 3. Objetivo

Corrigir `_fail()` para propagar `SystemExit` corretamente, sem mudar o comportamento dos fluxos existentes.

## 4. Escopo

Fase unica:
- `app/factories/agents/swarm/cli.py`: em `_fail()`, trocar `raise` por `raise e` (minimo; preserva o objeto `SystemExit`).
- Teste unitario pequeno e deterministico cobrindo `cli._fail(SystemExit(2), "k")` propaga `SystemExit` com `code == 2` (e nao `RuntimeError`).

Fora de escopo: refatorar handlers de CLI, alterar codigos de saida, tocar PLE2515 em testes (caracteres intencionais de fixture; nao e bug de runtime), settings/receitas/bruto/.llc.

## 5. Criterios de aceite

- `py -3.12 -m ruff check app --select PLE0704 --output-format=concise` limpo.
- Reproducao acima passa a levantar `SystemExit(2)` (nao `RuntimeError`).
- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` verde.
- Teste novo/afetado verde.
- Smoke import `factories.agents.swarm.cli`.

## 6. Evidencias exigidas

- diff
- ruff PLE0704
- reproducao antes/depois (ou pos-fix)
- testes/smoke
