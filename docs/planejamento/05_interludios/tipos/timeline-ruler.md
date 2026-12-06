# Timeline-Ruler — Interlúdio v2

## Contrato
Schema: `interludes/1` item type `timeline-ruler@1`

## Parâmetros
| Param | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `from` | int | Sim | Ano/momento inicial |
| `to` | int | Sim | Ano/momento final (diferença 4-400 de `from`) |
| `start` | string | Sim | Label do marco inicial |
| `end` | string | Sim | Label do marco final |
| `marks` | array[≤4] | Não | Marcas intermediárias: `{ "at": int, "label": "≤12" }` |
| `label` | string (≤24) | Não | Rótulo da régua (ex: "career span") |
| `stamp` | string (≤12) | Não | Texto do carimbo final (ex: "do the math") |

## Exemplo Mínimo
```json
{ "type": "timeline-ruler@1", "start": {"say": "from 20 to 54, do the math"}, "end": {"dur_s": 2.3}, "params": { "from": 20, "to": 54, "start": "pro debut", "end": "today", "marks": [ { "at": 34, "label": "title" }, { "at": 42, "label": "retirement" } ], "label": "career span", "stamp": "do the math" } }
```

## Pré-voo (códigos ERRO/AVISO)
- ERRO: `interludio_param` — `to - from` < 4 ou > 400; `marks` > 4 itens; `label` > 24 chars; `stamp` > 12 chars; marca `at` fora de [`from`, `to`]
- ERRO: `texto_longo` — `label` > 24 chars, `stamp` > 12 chars, marca `label` > 12 chars
- ERRO: `rotulo_nao_ingles` — texto de tela contém não A-Z/0-9/pontuação
- ERRO: `marca_bloqueada` — texto contém marca da campanha (via `compliance.text_findings`)
- ERRO: `ia_gerada` — texto detectado como gerado por IA
- ERRO: `japones` — texto contém caracteres japoneses
- AVISO: `interludio_colado` — 5 interlúdios em clipe < 25s deixam < 3s entre alguns