# Release — Verbo do System Map

## Gatilho
- Hotfix crítico em produção
- Tag `vX.Y.Z-clippia` para versão de produção

## Pré-condições
- `main` estável (CI passa)
- Issue identificado com escopo claro
- Fix testado isoladamente (worktree)

## Passos
### Hotfix
1. `git checkout main`
2. `git checkout -b hotfix/<issue>`
3. Aplicar fix mínimo
4. `clippia test` + preflight smoke
5. PR para `main` (CI abreviado: tests + preflight)
6. Merge rápido → tag `vX.Y.Z+1-clippia`

### Release Normal
1. Desenvolvimento em `feat/*` branches (ICM stages)
2. Merge sequencial via PRs com checks completos
3. Quando `main` tem features prontas para produção:
   - `git tag vX.Y.Z-clippia`
   - `git push origin vX.Y.Z-clippia`

## Pós-condições
- Hotfix: versão patch incrementada, produção atualizada
- Release: versão minor/major incrementada, tag imutável

## Rollback
- Hotfix com regressão: novo hotfix ou `git revert` na tag
- Release com problemas: não usar tag, fix em `main` → nova tag