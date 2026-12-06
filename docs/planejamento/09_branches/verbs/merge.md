# Merge — Verbo do System Map

## Gatilho
Pull Request para `main` a partir de branch `feat/*`

## Pré-condições
- Branch passa `clippia test` (202+ testes)
- Branch passa `graphify update .` (AST-only)
- Branch passa `clippia render --preflight-only` smoke (C14 split-cards)
- CI verde no GitHub Actions

## Passos
1. PR criado com base `main`
2. CI roda automaticamente (tests, graphify, preflight smoke)
3. Review obrigatório (1 aprovação mínima)
4. Merge squash ou rebase (linear history)
5. Branch de feature deletada após merge

## Pós-condições
- `main` atualizado com feature integrada
- `graphify-out/graph.json` atualizado
- Tags de release não afetadas

## Rollback
- `git revert <merge-commit>` em `main`
- Re-executar CI para validar