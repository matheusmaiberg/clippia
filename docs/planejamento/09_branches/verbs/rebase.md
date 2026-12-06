# Rebase — Verbo do System Map

## Gatilho
Branch `feat/*` desatualizada em relação a `main` (após merges de outras features)

## Pré-condições
- `main` estável (CI passa)
- Branch local tem commits não mergeados
- Conflitos resolvíveis localmente

## Passos
1. `git fetch origin`
2. `git rebase origin/main` na branch feature
3. Resolver conflitos em:
   - `app/factories/edit/adapters/` (prioridade: adapters novos)
   - `docs/planejamento/*/CONTEXT.md` (manter cross-refs atualizados)
   - `settings/*.yaml` (manter fontes únicas)
4. `git push --force-with-lease` (se branch já empurrada)
5. Re-executar `clippia test` localmente

## Pós-condições
- Branch feature baseada no `main` mais recente
- Conflitos resolvidos mantendo semântica ICM
- CI pronto para rodar no PR

## Rollback
- `git rebase --abort` se conflitos complexos
- Recriar branch a partir de `main` se necessário