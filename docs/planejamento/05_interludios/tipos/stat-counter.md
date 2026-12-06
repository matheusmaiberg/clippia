# Stat-Counter — Interlúdio v2

## Contrato
Schema: `interludes/1` item type `stat-counter@1`

## Parâmetros
| Param | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `from` | int (0-9999) | Sim | Valor inicial do contador |
| `to` | int (0-9999) | Sim | Valor final do contador (diferente de `from`) |
| `label` | string (≤24) | Sim | Rótulo do contador (ex: "age", "KOs", "years") |
| `unit` | string (≤14) | Não | Unidade (ex: "anos", "KOs") |
| `stamp` | string (≤14) | Não | Texto do carimbo final (ex: "at this age") |

## Exemplo Mínimo
```json
{ "type": "stat-counter@1", "start": {"say": "I'm 47 years old"}, "end": {"dur_s": 2.0}, "params": { "from": 47, "to": 54, "label": "age", "unit": "years", "stamp": "at this age" } }
```

## Pré-voo (códigos ERRO/AVISO)
- ERRO: `texto_longo` — `label` > 24 chars, `unit` > 14 chars, `stamp` > 14 chars
- ERRO: `rotulo_nao_ingles` — texto de tela contém não A-Z/0-9/pontuação
- ERRO: `marca_bloqueada` — texto contém marca da campanha (via `compliance.text_findings`)
- ERRO: `ia_gerada` — texto detectado como gerado por IA
- ERRO: `japones` — texto contém caracteres japoneses
- ERRO: `interludio_param` — `from` == `to`, ou fora de 0-9999
- AVISO: `interludio_colado` — 5 interlúdios em clipe < 25s deixam < 3s entre alguns