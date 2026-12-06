---
role: Factory
schema: style-targets/1
version: 1
consumed_by: [scorecard.py, compliance.py, reference.py, clip-score]
source: docs/planejamento/03_estilo/metas.json
---
# Metas de Estilo (sidecar para metas.json)
Este arquivo documenta `metas.json` para indexação ICM.
O JSON é a fonte da verdade; este .md só roteia.

## Schema: style-targets/1
Campos:
- `first_word_s.max` (0.3, sev: erro) — primeira palavra ≤ 0.3s
- `lufs_i.alvo` (-14.0, tol: 1.0, sev: aviso) — loudness integrado
- `true_peak_db.max` (-1.0, sev: erro) — true peak
- `visual_gap_max_s.max` (4.5, sev: aviso) — gap visual máximo
- `wpm.min` (160, sev: aviso), `wpm.max` (330, sev: aviso) — palavras por minuto
- `pauses_ge_350ms.max` (3, sev: aviso) — pausas ≥ 350ms
- `dur_s.min` (20, sev: aviso), `dur_s.max` (45, sev: aviso) — duração do clipe
- `hook_features_min.min` (1, sev: aviso) — features de gancho mínimas

## Consumidores
- `scorecard.py` — valida metas no clip-score
- `compliance.py` — cross-check com marcas bloqueadas
- `reference.py` — guia-de-estilo.md consome medianas
- `clip-score` — CLI final de validação