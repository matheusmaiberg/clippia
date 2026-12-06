# Quote-Torn — Interlúdio v2

## Contrato
Schema: `interludes/1` item type `quote-torn@1`

## Parâmetros
| Param | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `quote` | string (≤60) | Sim | Texto da citação a ser exibida |
| `quote_say` | string | Sim | Fala literal do áudio (obrigatória para ancoragem) |
| `speaker` | string (≤24) | Não | Nome do falante |
| `accent` | string | Não | Trecho da citação para destaque visual |

## Exemplo Mínimo
```json
{ "type": "quote-torn@1", "start": {"say": "yo champ, you know, it's not fair"}, "end": {"dur_s": 2.0}, "params": { "quote": "it's not fair", "quote_say": "yo champ, you know, it's not fair", "speaker": "Briggs", "accent": "not fair" } }
```

## Pré-voo (códigos ERRO/AVISO)
- ERRO: `quote_sem_fala` — `quote_say` ausente
- ERRO: `quote_nao_literal` — `quote_say` fora da fala tocada, ou diferente de `quote`
- ERRO: `texto_longo` — `quote` > 60 chars, `speaker` > 24 chars
- ERRO: `rotulo_nao_ingles` — texto de tela contém não A-Z/0-9/pontuação
- ERRO: `marca_bloqueada` — texto contém marca da campanha (via `compliance.text_findings`)
- ERRO: `ia_gerada` — texto detectado como gerado por IA
- ERRO: `japones` — texto contém caracteres japoneses
- AVISO: `interludio_colado` — 5 interlúdios em clipe < 25s deixam < 3s entre alguns