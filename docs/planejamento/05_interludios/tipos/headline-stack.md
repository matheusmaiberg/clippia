# Headline-Stack — Interlúdio v2

## Contrato
Schema: `interludes/1` item type `headline-stack@1`

## Parâmetros
| Param | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `lines` | array[2-4] | Sim | Linhas do stack; cada item: `{ "text": "≤28", "say"?: "string" }` |
| `kicker` | string (≤20) | Não | Texto de kicker/topo (ex: "THE COMEBACK") |

## Exemplo Mínimo
```json
{ "type": "headline-stack@1", "start": {"say": "give it a shot, back in the gym, looking to fight"}, "end": {"dur_s": 2.2}, "params": { "lines": [ { "text": "give it a shot", "say": "give it a shot" }, { "text": "back in the gym", "say": "back in the gym" }, { "text": "looking to fight", "say": "looking to fight" } ], "kicker": "THE COMEBACK" } }
```

## Pré-voo (códigos ERRO/AVISO)
- ERRO: `interludio_sem_ancora` — `say` de alguma linha não achado na fala tocada
- ERRO: `texto_longo` — `text` de alguma linha > 28 chars, `kicker` > 20 chars
- ERRO: `rotulo_nao_ingles` — texto de tela contém não A-Z/0-9/pontuação
- ERRO: `marca_bloqueada` — texto contém marca da campanha (via `compliance.text_findings`)
- ERRO: `ia_gerada` — texto detectado como gerado por IA
- ERRO: `japones` — texto contém caracteres japoneses
- ERRO: `interludio_param` — `lines` < 2 ou > 4 itens
- AVISO: `interludio_linha_fora` — `say` de linha fora da janela do interlúdio (entra no ritmo padrão)
- AVISO: `interludio_colado` — 5 interlúdios em clipe < 25s deixam < 3s entre alguns