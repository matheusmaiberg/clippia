---
role: Factory
schema: blocked-brands/1
version: 1
consumed_by: [compliance.py, reference.py, clip-score, preflight]
source: docs/planejamento/03_estilo/marcas_bloqueadas.json
---
# Marcas Bloqueadas (sidecar para marcas_bloqueadas.json)
Este arquivo documenta `marcas_bloqueadas.json` para indexação ICM.
O JSON é a fonte da verdade; este .md só roteia.

## Schema: blocked-brands/1
Campo `marcas`: array de strings — marcas que NÃO podem ser ESCRITAS na tela (texto de tela, cartões, overlay). O nome pode ser FALADO.

## Marcas Globais (16)
FanDuel, BetMGM, HBO, Budweiser, UFC, WWE, Fathead, Nike, Adidas, Reebok, Spartan, Team'our, Showtime, ESPN, DAZN, Top Rank, K-1

## Campanha-específicas
Adicionadas via `.clippia/campanha.json` → `marcas_bloqueadas` (merge com globais no `CampaignPolicy`)

## Consumidores
- `compliance.py` — `text_findings` detecta `marca_bloqueada`, `rotulo_nao_ingles`, `ia_gerada`, `japones`
- `reference.py` — guia-de-estilo.md referencia para qualitative check
- `clip-score` — valida compliance no clipe final
- `preflight` — 7 perguntas espectador frio inclui "sem marca/IA/japonês no texto"