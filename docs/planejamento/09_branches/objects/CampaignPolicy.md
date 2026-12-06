# CampaignPolicy — System Map Object

## Descrição
Política centralizada da campanha (F2 PRD). Fonte única para: `falantes`, `speaker_aliases`, `hashtags_base`, `marcas_bloqueadas`, `checklist`, `marca_dagua`, `t_min`, `perfil`, `episodio_url`, `seo_foco`, `imagem_negativa_criterio`, `exige_apresentador`, `apresentador_min_share`, `peso_60s`, `sinais`, `swarm`, `cameras`. Remove hardcodes (Briggs/Zach).

## Contratos/Schemas Envolvidos
- `campaign/1` — política completa da campanha
- `blocked-brands/1` — marcas bloqueadas (globais + campanha)
- `style-targets/1` — metas de estilo por campanha

## Arquivos de Código
- `app/core/policy.py` (novo — classe CampaignPolicy)
- `app/core/campaign_cfg.py` (refatorado — casca compatibilidade)
- `app/factories/edit/scorecard.py`
- `app/factories/edit/compliance.py`
- `app/factories/agents/swarm/factory.json`
- `settings/campaigns.yaml`
- `docs/planejamento/03_estilo/metas.json`
- `docs/planejamento/03_estilo/marcas_bloqueadas.json`

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/paths-yaml-config | refactor | settings/campaigns.yaml (configuração paths YAML) |
| feat/c2-naming-compliance-schemas | create/refactor | Centralização C2 — CampaignPolicy, compliance, marcas_bloqueadas |
| feat/llm-prepare-batch-min | modify | Swarm config via campanha.json |
| feat/mining-coverage-variety | modify | Sinais de mining via campanha.json |

## Dependências
- **Depende de**: Paths (paths.yaml), Settings (campaigns.yaml), Naming (naming.yaml)
- **Dependem deste**: Compliance, Swarm, Recipes, Motion, Scorecard, Preflight

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa (C14 split-cards)
- [ ] schema validation passa (campaign/1)