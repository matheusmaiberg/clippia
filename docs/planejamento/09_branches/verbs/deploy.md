# Deploy — Verbo do System Map

## Gatilho
- Tag `vX.Y.Z-clippia` criada em `main`
- Release manual via GitHub Actions

## Pré-condições
- `main` estável (todos checks passam)
- Versão semântica válida (MAJOR.MINOR.PATCH)
- Changelog atualizado (futuro)

## Passos
1. `git tag vX.Y.Z-clippia` em commit de `main` validado
2. `git push origin vX.Y.Z-clippia`
3. GitHub Actions roda workflow de release (futuro)
4. Artefatos de release publicados (binários, docs, templates)
5. `clippia campaign-new` usa versão travada para templates

## Pós-condições
- Tag imutável apontando para commit estável
- Produção usa versão travada (`git checkout vX.Y.Z-clippia`)
- Dev continua em `main` para próxima iteração

## Rollback
- Não deletar tags de release
- Se bug crítico: `hotfix/<issue>` branch de `main`, fix, tag `vX.Y.Z+1-clippia`