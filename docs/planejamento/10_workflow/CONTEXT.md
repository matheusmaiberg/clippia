# CONTEXT.md — Workflow Dev + Use (10_workflow)

## Inputs
- `main` branch — pipeline estável, sempre renderizável
- `feat/*` branches — feature branches = ICM stages (01_extracao, 02_exportacao, etc.)
- `opencode worktree_create` — worktree isolado para experimentos
- `docs/planejamento/09_branches/impact-index.md` — System Map para merge controlado
- `.github/workflows/ci.yml` — CI pipeline (clippia test, graphify update, preflight smoke)

## Processo
1. **Main protegido**:
   - Branch protection: CI required, 1 review mínimo, linear history
   - CI roda: `clippia test` (202+), `graphify update .`, `clippia render --preflight-only` smoke (C14 split-cards)
   - Falha em qualquer check = block merge
2. **Feature branches = ICM stages**:
   - Cada stage (01-10) = branch `feat/<stage-name>` (ex: `feat/01-extracao-cuts`)
   - Desenvolvimento isolado; PR para main com checks obrigatórios
   - Merge sequencial respeitando dependências (00_contexto → 01_extracao → 02_exportacao → ...)
3. **Worktree para experimentos**:
   - `opencode worktree_create experimento` cria worktree isolado
   - Não suja main; descarta após experimento
   - Útil para: testar adapters, validar paridade SSIM, prototipar receitas
4. **Hotfix**:
   - Branch direto de `main` (`hotfix/<issue>`)
   - Merge rápido (CI abreviado: só `clippia test` + preflight smoke)
   - Backport para feature branches ativas se necessário
5. **Release / Produção**:
   - Tag `vX.Y.Z-clippia` trava versão para produção
   - Clipes em andamento usam versão travada (tag), dev continua em main
   - `clippia campaign-new` usa versão travada para templates
6. **Onboarding**:
   - Novo dev: `git clone` → `opencode worktree_create onboarding` → lê `AGENTS.md` → `00_contexto/CONTEXT.md` → roda walk test

## Outputs
- `.github/workflows/ci.yml` — CI pipeline automatizado
- `docs/planejamento/10_workflow/onboarding.md` — guia rápido novo dev (futuro)
- Tags `vX.Y.Z-clippia` — versões de produção travadas
- Worktrees isolados — experimentos sem risco

## Check
- `main` branch protection ativa: CI required, linear history
- CI roda e passa em PR de teste: `clippia test` (202+), `graphify update .`, preflight smoke
- `opencode worktree_create teste` cria worktree funcional; `clippia test` passa nele
- Tag `v1.0.0-clippia` criada; `git checkout v1.0.0-clippia` → `clippia render` funciona
- Hotfix branch de main → merge rápido → CI abreviado passa
- `AGENTS.md` roteia "Workflow dev+use" → `10_workflow/CONTEXT.md` em ≤2 reads
- `python docs/planejamento/_tools/links.py --graph` → links válidos para 09_branches, 00_contexto

## Próximas Stages
- **Contexto**: [00_contexto](../00_contexto/CONTEXT.md) — pipeline geral, roteamento para stages
- **Branches**: [09_branches](../09_branches/CONTEXT.md) — System Map para merge controlado