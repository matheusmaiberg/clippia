# Photo-Collage — Interlúdio v2

## Contrato
Schema: `interludes/1` item type `photo-collage@1`

## Parâmetros
| Param | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `photo_say` | string | Sim* | Frase literal; o quadro sai dela (ou `t_src`) |
| `t_src` | float | Sim* | Timestamp de origem do frame (se não usar `photo_say`) |
| `ref` | string | Não | `face_box` de `cameras.json` para recorte automático |
| `crop` | object | Não | Crop manual `{x, y, w, h}` (se não usar `ref`) |
| `label` | string (≤24) | Não | Rótulo da pessoa (ex: "Shannon Briggs") |
| `sub` | string (≤30) | Não | Subtítulo (ex: "Boxing Legend") |
| `side` | enum (esq/dir) | Não | Lado da placa (padrão: esq) |
| `rot` | float (≤6) | Não | Rotação em graus (padrão: 0, máx 6°) |

* Um de `photo_say` ou `t_src` é obrigatório.

## Exemplo Mínimo
```json
{ "type": "photo-collage@1", "start": {"say": "I hold my own"}, "end": {"dur_s": 2.0}, "params": { "photo_say": "I hold my own", "ref": "face_box_briggs", "label": "Shannon Briggs", "sub": "Boxing Legend", "side": "esq", "rot": 2 } }
```

## Pré-voo (códigos ERRO/AVISO)
- ERRO: `pessoa_real_animada` — `enter` diferente de slide, zoom/spin/stamp, ou rotação > 6°
- ERRO: `foto_logo_no_crop` — crop encostando nos cantos de selo/patrocinador (`limits.logo_boxes`)
- ERRO: `texto_longo` — `label` > 24 chars, `sub` > 30 chars
- ERRO: `rotulo_nao_ingles` — texto de tela contém não A-Z/0-9/pontuação
- ERRO: `marca_bloqueada` — texto contém marca da campanha (via `compliance.text_findings`)
- ERRO: `ia_gerada` — texto detectado como gerado por IA
- ERRO: `japones` — texto contém caracteres japoneses
- ERRO: `interludio_param` — nem `photo_say` nem `t_src` fornecido; `rot` > 6
- AVISO: `interludio_colado` — 5 interlúdios em clipe < 25s deixam < 3s entre alguns