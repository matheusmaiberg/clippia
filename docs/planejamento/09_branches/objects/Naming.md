# Naming — System Map Object

## Descrição
Nomenclatura centralizada via `core.naming` + `settings/naming.yaml`. Define regras para: C## (julgamento cego), receitas, versões (-a/-b), arquivos de saída, pastas `cortes/C##/`. Fonte única travada em `settings/naming.yaml`.

## Contratos/Schemas Envolvidos
- `naming/1` — regras de nomenclatura (C##, receitas, versões, arquivos, pastas)

## Arquivos de Código
- `app/core/naming.py`
- `settings/naming.yaml`
- `app/factories/edit/recipes/*/recipe.json`
- `app/cli.py` (comandos clip, render)

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/c2-naming-compliance-schemas | create/refactor | core.naming, naming.yaml, recipe.json engine field |
| feat/paths-yaml-config | refactor | settings/naming.yaml (configuração paths YAML) |

## Dependências
- **Depende de**: Settings (naming.yaml)
- **Dependem deste**: Recipes, Paths, CampaignPolicy, Compliance, all CLI commands

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa
- [ ] schema validation passa (naming/1)