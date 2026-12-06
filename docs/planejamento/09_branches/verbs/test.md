# Test — Verbo do System Map

## Gatilho
- PR criado/atualizado (CI automático)
- Comando manual: `clippia test`
- Pre-merge validation

## Pré-condições
- Ambiente com dependências instaladas (Python 3.12, ffmpeg, skills)
- `graphify-out/graph.json` existe (ou roda `graphify update .` antes)

## Passos
1. `clippia test` — roda 202+ testes (unitários, integração, arquitetura)
2. `graphify update .` — atualiza knowledge graph (AST-only, sem custo API)
3. `clippia render --spec cuts/C14/_fontes/clip-a.json --recipe podcasts/split-cards --version a --preflight-only` — smoke test render

## Pós-condições
- Todos os testes passam (exit 0)
- `graphify-out/graph.json` atualizado
- Smoke test preflight → 0 ERRO

## Rollback
- Se teste falha: corrigir código, não pular testes
- Se graphify falha: verificar sintaxe Python, corrigir imports
- Se preflight falha: ajustar spec/recipe, não usar `--ignore-preflight` sem decisão explícita