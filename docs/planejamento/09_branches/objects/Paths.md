# Paths — System Map Object

## Descrição
Caminhos centralizados via `core.paths` + `settings/paths.yaml`. Fonte única para: raízes de saída (`C:\Users\mathe\Videos\Cortes\<influenciador>\<campanha>\`), pastas `bruto/`, `cortes/C##/`, `transcricao/`, `documentos/`, `.clippia/`. Nenhuma flag CLI muda diretório de output.

## Contratos/Schemas Envolvidos
- `paths/1` — estrutura de diretórios (bruto, cortes, transcricao, documentos, .clippia)

## Arquivos de Código
- `app/core/paths.py`
- `settings/paths.yaml`
- `app/core/settings.py`
- `app/core/sources.py`
- `app/cli.py` (resolução de campanhas/episódios)
- `app/factories/sources/*/factory.json`

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/paths-yaml-config | create/refactor | core.paths, paths.yaml, settings.py, sources.py, cli.py, factories/sources/* (HEAD mais novo que main — 124 arquivos, 467 ins, 5986 del) |
| feat/c2-naming-compliance-schemas | modify | naming.yaml (via settings) |
| feat/llm-prepare-batch-min | modify | paths.yaml, settings.py, sources.py, cli.py |

## Dependências
- **Depende de**: Settings (paths.yaml)
- **Dependem deste**: CampaignPolicy, Naming, Recipes, Swarm, all factories, CLI

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa
- [ ] schema validation passa (paths/1)