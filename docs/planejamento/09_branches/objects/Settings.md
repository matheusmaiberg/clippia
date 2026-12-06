# Settings — System Map Object

## Descrição
Configuração global via `settings/*.yaml` (fontes únicas travadas): `paths.yaml` (raízes/pastas), `naming.yaml` (nomes fontes/clipes/documentos), `campaigns.yaml` (apelidos `--campaign`). `Campaign.find` resolve por alias ou sufixo; erro se ambíguo; caminho absoluto e `..` dão `SystemExit`.

## Contratos/Schemas Envolvidos
- `settings/1` — configuração global (paths, naming, campaigns)

## Arquivos de Código
- `settings/paths.yaml`
- `settings/naming.yaml`
- `settings/campaigns.yaml`
- `app/core/settings.py`
- `app/core/paths.py`
- `app/core/naming.py`
- `app/core/campaign_cfg.py`
- `app/cli.py` (resolução `--campaign`)

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/paths-yaml-config | create/refactor | paths.yaml, campaigns.yaml, settings.py, paths.py, naming.py, campaign_cfg.py, cli.py (124 arquivos, 467 ins, 5986 del — HEAD mais novo que main) |
| feat/c2-naming-compliance-schemas | modify | naming.yaml, campaigns.yaml (10 arquivos, 24 ins, 1126 del) |
| feat/llm-prepare-batch-min | modify | paths.yaml, campaigns.yaml, settings.py, paths.py, naming.py, campaign_cfg.py, cli.py (139 arquivos) |

## Dependências
- **Depende de**: Nenhum (base)
- **Dependem deste**: TODOS — Paths, Naming, CampaignPolicy, Recipes, Swarm, Compliance, Motion, Adapters, CLI

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa
- [ ] schema validation passa (settings/1)