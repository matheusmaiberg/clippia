# Compliance — System Map Object

## Descrição
Validação centralizada via `core.compliance` + `marcas_bloqueadas.json` (schema `blocked-brands/1`) + `checklist` por campanha. Regras: sem vídeo/imagem/voz gerados por IA, sem imagem negativa do convidado, texto de tela em inglês, sem marcas bloqueadas, sem japonês.

## Contratos/Schemas Envolvidos
- `blocked-brands/1` — 16 marcas globais + campanha
- `compliance/1` — regras de compliance (texto, imagem, áudio)

## Arquivos de Código
- `app/core/compliance.py`
- `app/factories/edit/compliance.py`
- `app/factories/edit/preflight.py` (integração pré-voo)
- `docs/planejamento/03_estilo/marcas_bloqueadas.json`
- `docs/planejamento/03_estilo/marcas_bloqueadas.md`
- `.clippia/campanha.json` → `marcas_bloqueadas`, `checklist`, `imagem_negativa_criterio`

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/c2-naming-compliance-schemas | create/refactor | core.compliance, compliance.py, preflight.py, marcas_bloqueadas.json, checklist campanha (10 arquivos) |
| feat/paths-yaml-config | modify | marcas_bloqueadas.json (configuração paths YAML) |

## Dependências
- **Depende de**: CampaignPolicy (marcas_bloqueadas, checklist, imagem_negativa_criterio), Naming, Settings
- **Dependem deste**: Preflight, Scorecard, Swarm (visual_check), Recipes, Clip rendering

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa (C14 split-cards — 0 ERRO compliance)
- [ ] schema validation passa (blocked-brands/1, compliance/1)