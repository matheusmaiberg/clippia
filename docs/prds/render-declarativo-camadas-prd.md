# PRD — Render declarativo por camadas (endurecer clip.json + recipe.json, sem motor novo)

**Arquivo:** `docs/prds/render-declarativo-camadas-prd.md`
**Status:** proposto — aguardando OK
**Objetivo:** Manter o motor atual (`clip.json` + `recipe.json` → `graph.py` → ffmpeg) e corrigir o que de fato falha nele: o volume de entrega não bate -14 LUFS porque o loudnorm de 2 passadas nunca rodou; a validação dos JSON confere só a etiqueta, e para `clip/1` e `recipe/1` nem isso; a ordem das camadas está fixa no código; o face tracking descarta `cameras[]`; e o `AGENTS.md` contradiz o `atempo` que as receitas usam. Substitui `timeline-remotion-prd.md` (rejeitado; ver `timeline-remotion-prd-validacao.md`).

Legenda: **[V]** verificado (arquivo:linha, comando ou medição feita para este PRD) · **[H]** hipótese a confirmar na implementação.

---

## 1. Problema

O usuário propôs Remotion + `timeline.json` para ter "controle de camadas" e "erro antes do render". A validação mostrou que a representação declarativa já existe e que o motor não é o problema. Mas encontrou falhas concretas no formato atual. Nesta revisão, cada uma foi conferida de novo no código e, quando deu, medida:

| # | Incidente | Evidência |
|---|---|---|
| I1 | **Volume de entrega fora do alvo.** Clipes medidos (ebur128, `peak=true`): C01 `simple-plus-c/d` **-14,6 LUFS / -1,5 dBTP**; C01 `standard-interludes` **-14,5 / -2,3**; C10 `interlude-s` **-14,8 / -1,5**. Já documentados: C14 -14,5, C23 -15,1. O alvo é -14 (`AGENTS.md` §5: "Todas as receitas normalizam para -14 LUFS"). | [V] medição feita para este PRD; `ARCHITECTURE.md:271,287` |
| I2 | **O loudnorm de 2 passadas nunca rodou** desde que entrou (commit `428fb15`, 2026-12-06). São **três defeitos independentes**, e qualquer um deles já basta para a análise falhar: (a) `plan.inputs` é `list[list[str]]` concatenado sem achatar (`render.py:49`), o que dá `TypeError: expected str, bytes or os.PathLike object, not list` (reproduzido), engolido pelo `except Exception` (`render.py:60`); (b) o filtro de análise não pede `print_format=json` (`render.py:47`): sem isso o loudnorm **não imprime JSON nenhum** (testado: 0 linhas com `{`); (c) com `print_format=json`, o JSON sai em **12 linhas** (`{`, 10 chaves, `}`), e o parser procura uma única linha que comece com `{` e termine com `}` (`render.py:67-71`), então nunca acha. Problemas adicionais: o grafo de análise carrega a cadeia de vídeo inteira; `-vn` antes dos `-i` só vale para a 1ª entrada; o filtro vai inline (estoura ~32 mil caracteres no Windows, o motivo de `render.py:729` usar `-/filter_complex`). | [V] `render.py:29-94`, testes com lavfi e Python 3.12 |
| I3 | **`--dry`/`--spec-only` chama a análise de loudnorm**: o bloco das linhas 696-721 vem **antes** do `if dry: return` (`render.py:738`). Hoje isso passa despercebido porque a análise morre no `TypeError` em milissegundos. Corrigida a análise, o dry-run passaria a decodificar áudio da fonte, e o golden (`test_editing.py:115-131`) mudaria (os valores `measured_*` entram em `standard.filter.txt`). | [V] `render.py:694-738` |
| I4 | **Nenhuma validação estrutural de `clip/1` e `recipe/1`.** `check_schema` (`core/schemas.py:24-30`) só é chamado para `units/1` e `moments/1` (`contracts.py:65,209`). A etiqueta `clip/1`/`recipe/1` só é checada no `audit` (`audit.py:67-71`). `recipe.load` faz `deep_merge` sem validar (`recipe.py:21-25`). Erro de digitação em `broll`, `music`, `tracking`, `cut_rules`, `hook` ou em `overrides` passa calado e vira "a receita ignorou meu campo". | [V] grep de `SCHEMA_CLIP`/`SCHEMA_RECIPE`/`check_schema` |
| I5 | **Campos mortos já existem nas receitas**: `steps[]` em 6 das 12 receitas sem **nenhum leitor** no código (grep `["steps"]`/`get("steps"`: só `swarm/make.py`, que usa outro `steps`); `framing.anchor_y_src` nas 2 receitas gaming, mas o código lê `layout.anchor_y_src` (`graph.py:206`, `preflight.py:160,448`, `edit/cli.py:92`). Mexer no campo morto não muda nada no clipe, e ninguém avisa. | [V] levantamento das 12 `recipe.json` (170 caminhos de chave) |
| I6 | **Ordem de camadas fixa no código** (`graph.py:3-4`, `build()` 195-309) e remendo semântico `trim_cards` (`render.py:388-402`) porque "o ASS vem depois do overlay". | [V] |
| I7 | **Face tracking descarta `cameras[]`**: `if track: cx = track_expr(track)` (`graph.py:207-208`) substitui o `x` inteiro; o comentário diz "cameras[] só vale onde não há trajetória". Pior: `compute_keys` recebe só `default_cx` (`track.py:170-171,297,316`), então os blocos `origem=camera` (multirosto) e `padrao` (sem rosto) ficam no `default_cx` fixo, contrariando o PRD de tracking (RF4/RF6/RF8: "usa o cx da janela de câmera"). O teste **codifica o bug**: `test_sem_rosto_cai_no_cx_da_camera_com_aviso` afirma `cx == 960` (o `default_cx`), não o da câmera (`test_track.py:76-80`). Impacto hoje: **latente**. Só 1 dos 166 `clip.json` reais tem `cameras` não vazio (Emiru C03, receita sem tracking), e o tracking só está ligado em `simple-plus`. | [V] código + varredura de `cortes/C*/_fontes/*clip*.json` |
| I8 | **"Sem atempo" × `atempo=1.15`**: `AGENTS.md:48` diz "Sem atempo"; `graph.py:283` usa `atempo={speed}`; 9 das 12 receitas têm `speed: 1.15`. | [V] |
| I9 | **Flash de outro plano no fim do corte**: o último bloco de tracking do C01 vai de 204,256 a 204,53 s (**0,274 s**), depois de um corte de cena dentro do trecho. Não gerou aviso, porque o limiar de `tracking_bloco_curto` é 0,2 s (`track.py:204`), e o pré-voo não olha planos. Que seja o host é [H] (vem do parecer); a duração e o corte são [V] (`C01/_fontes/simple-plus.track.json`). | [V]/[H] |
| I10 | **O golden cobre 1 de 12 receitas**, e só quando a campanha `shannon-briggs` está disponível (`test_editing.py:130-131` faz `skipTest`). `c14_split_cards.filter.txt` só é usado pelo teste de paridade das FFmpeg Skills. Nenhuma refatoração do grafo hoje tem rede de proteção para as outras 11 receitas. | [V] |

**Conclusão:** nada disso pede motor novo. São quatro bugs (I1-I3, I7, I9), um buraco de validação (I4-I5), uma rigidez de projeto (I6), uma contradição de documentação (I8) e uma rede de testes rala (I10).

---

## 2. Objetivos e não-objetivos

### 2.1 Objetivos (mensuráveis)
1. **O1, volume:** todo clipe renderizado sai entre **-14,3 e -13,7 LUFS integrados**, com **TP ≤ -1,0 dBTP** (ebur128 sobre o MP4).
2. **O2, validação:** campo desconhecido, tipo errado ou obrigatório ausente em `clip.json`, `recipe.json` ou `overrides` é apontado **antes do render**, com o caminho exato (`$.broll[2].end`, `$.overrides.tracking.enable`). Começa como AVISO e vira ERRO na fase F4.
3. **O3, camadas:** a ordem visual sai de `recipe.layers` (com `z` explícito; empate é erro). Sem `layers`, o filtro gerado é **byte-idêntico** ao de hoje para as 12 receitas.
4. **O4, câmera × tracking:** blocos `origem=rosto` seguem a trajetória; blocos `camera`/`padrao` usam o `cx` da janela de câmera e, na falta dela, o `default_cx`.
5. **O5, coerência:** `AGENTS.md`, o código e os testes dizem a mesma coisa sobre `atempo`, loudnorm e `cameras`.

### 2.2 Não-objetivos (YAGNI explícito)
- **Remotion, `timeline.json` em frames, novo motor de render, editor visual/preview interativo.** Motivos verificados na validação: ~10-20x mais lento numa CPU de 4 núcleos sem GPU (HyperFrames já mede 7x o tempo real só no overlay), perda de âncoras por fala (`say`), de `speed`, de crop animado, do pré-voo e do snap de áudio sub-frame. Se um efeito visual concreto não couber em ASS nem em HyperFrames, ele entra como **camada de overlay** pela porta que já existe (`graph.py:248-252`), num PRD próprio.
- **Referencial único de tempo** (tudo em tempo final). Os três referenciais (origem, pré-speed, final) ficam como estão, mas passam a ser **documentados por campo** no schema (`x-tempo`). Unificar exigiria reescrever `Timeline`/`resolve` sem bug que justifique.
- **Separar legenda, hook e cartões em camadas diferentes** (vários `ass=`). Muda o filtro de todas as receitas e não há caso que peça isso. Fica uma camada `text`.
- **Catálogo de assets por ID**, `--preview` barato, comando de dump interativo: o ganho é pequeno, ficam para depois (§7, "fora").
- **Pydantic ou outra dependência nova.** Detalhes em §4.1.

---

## 3. Estado atual (evidência)

| Área | Hoje | Evidência | Lacuna |
|---|---|---|---|
| Contratos | `recipe/1`, `clip/1` são só constantes | `core/schemas.py:13-14` | Nenhum validador chama essas constantes no caminho do render |
| Carga da receita | `deep_merge(read_json(path), overrides)` | `recipe.py:14-25` | Nem o resultado nem os `overrides` são validados |
| Receitas | **12** (`podcasts/*` 10, `gaming/*` 2), 170 caminhos de chave distintos | levantamento [V] | `steps[]` (6) e `framing.anchor_y_src` (2) sem leitor |
| `clip.json` reais | 166 arquivos em `cortes/C*/_fontes/`, todos `clip/1`; **0** usam `overrides`; `triggers` sempre `[]`; `cameras` não vazio em 1 | varredura [V] | Baixo risco de quebrar ao endurecer |
| Dependências | `pyproject.toml`: PyYAML, markdown-it-py, jinja2. `jsonschema 4.26` está instalado no Python local, mas **não é dependência declarada**; pydantic ausente | [V] | Validador próprio (stdlib) |
| Ordem visual | base → B-roll → overlay HF → marca d'água → pops → barra → ASS (legenda+hook+cartões) → `setpts` (speed) | `graph.py:238-287` | Fixa no código |
| Ordem de áudio | concat (com `afade` nas bordas) → `atempo` → sfx (`amix`) → música (sidechain) → loudnorm | `graph.py:216-308` | Correta, e **não deve** ser reordenável |
| Índices de entrada | Alocados na ordem dos `inputs.append` (trechos, marca, fotos/vídeos, B-roll, overlay, pops, sfx, música) | `graph.py:212-304` | Acoplados à ordem das camadas |
| Loudnorm | 1 passada de fato; a de 2 passadas falha calada | I2, I3 | — |
| Tracking | Chaves `[t_pre, cx]` substituem `cameras` | `graph.py:207-208`, `track.py:170-214` | I7 |
| Pré-voo | `findings` + `camera_findings` (`sem_janela_camera`, AVISO) + ~45 códigos | `helpers.py:19-105`, `preflight.py:384-402` | Não valida schema, não vê planos curtos, `sem_janela_camera` ignora o tracking |
| Golden | `tyson_standard.filter.txt` (pula sem a campanha) | `test_editing.py:112-131` | 11 receitas sem snapshot |

---

## 4. Requisitos por item

### 4.1 Item 1: schema estrutural de `clip/1` e `recipe/1`

**Decisão de ferramenta:** um validador próprio, mínimo e só com stdlib, em `app/core/jsonschema_lite.py`, que lê arquivos **JSON Schema (subconjunto do draft 2020-12)**. O subconjunto: `type` (inclusive lista), `properties`, `required`, `additionalProperties` (bool ou schema), `items`, `prefixItems`, `minItems`/`maxItems`, `enum`, `const`, `minimum`/`maximum`/`exclusiveMinimum`, `pattern`, `$ref` local (`#/$defs/...`), além das anotações próprias `deprecated` (gera AVISO `campo_obsoleto`) e `x-tempo` (`origem|pre|final`, só documentação). São ~150 linhas [H]. Motivo: o núcleo é quase só stdlib; `jsonschema` não está declarado e seria a 1ª dependência de runtime do `edit`. Como os arquivos são JSON Schema válidos, um teste usa o `jsonschema` **se estiver instalado** para conferir que os dois validadores concordam (e pula se não estiver).

**Onde ficam os arquivos:**
- `app/factories/edit/schemas/recipe-1.schema.json` e `app/factories/edit/schemas/clip-1.schema.json` (os contratos são da factory `edit`; `core` não importa `factories`, regra de `test_arquitetura.py`).
- O validador fica em `core`, recebe o schema como dict e devolve achados no formato do pré-voo: `{"nivel", "codigo", "caminho", "msg"}`.
- Os códigos são `schema_campo_desconhecido`, `schema_tipo`, `schema_obrigatorio`, `schema_valor`, `campo_obsoleto`, `schema_etiqueta`.

**Contrato do `recipe-1.schema.json`** (nasce completo; toda chave abaixo existe hoje em pelo menos uma receita ou é lida pelo código):

| Bloco | Chaves | Quem lê | Obrigatório |
|---|---|---|---|
| raiz | `schema` (const `recipe/1`), `name` (= caminho da pasta; confere nas 12 [V]), `version`, `descricao`, `speed` (>0) | `render`, `post`, `timeline` | `schema`, `name`, `speed`, `canvas`, `audio`, `encode`, `framing`, `zoom`, `captions`, `hook`, `pop`, `progress_bar`, `watermark`, `cut_rules`, `sfx`, `post`, `layout` |
| `canvas` | `w`, `h`, `fps`, `source_w` | `graph`, `captions`, `track` | todos |
| `audio` | `edge_fade_s`, `loudnorm{I,TP,LRA}` | `graph:216,305` | `edge_fade_s` |
| `encode` | `preset`, `crf`, `audio_bitrate` | `render:731` | todos |
| `framing` | `default_cx`, `face_detect`, `face_offset_x`, `face_offset_y`, `src_h`, `track_y`, `webcam_roi[4]`; **`anchor_y_src` → `deprecated`** (lido de `layout`) | `graph:206`, `edit/cli.py:84-92`, `creator.py:61-69`, `track.py:297` | `default_cx` |
| `zoom` | `amount`, `duration` | `graph:205,112-121` | todos |
| `layout` | `type` (enum `standard|split|split-video|split-cards|split-stage`), `video_h`, `scale`, `src_h`, `anchor_y_src`, `bg`, `photo_bg`, `photo_zoom`, `cutout_h`, `cutout_bottom`, `work_fps`, `lead_s`, `min_hold_s`, `max_hold_s`, `auto_photos`, `fallback_q[]`, `aspect_tol`, `max_upscale`, `min_clip_s`, `max_clip_s`, `max_clips`, `bottom_crop[4]`, `card_top`, `card_h`, `min_card_s`, `max_card_s`, `max_cards` | `graph`, `preflight`, `render.resolve_*`, `cards` | `type`; demais condicionais ao `type` (`if/then` não entra no subconjunto: a regra vai no código como `schema_valor`) |
| `captions` | `enabled`, `font`, `size`, `highlight`, `outline`, `shadow`, `align`, `margin_v`, `margin_r`, `words_per_group`, `max_chars`, `min_event_s`, `hold_after_s` | `captions.py` | todos, menos `enabled`, `align` e `margin_r` |
| `hook` | `enabled`, `start_s`, `duration_s`, `size`, `bottom_y`, `fade_in_ms`, `fade_out_ms` | `captions.py`, `helpers` | todos, menos `fade_*` |
| `pop` | `enabled`, `auto_people`, `duration_s`, `height`, `lead_s`, `margin`, `side` (enum), `slide_s`, `y` | `graph:263-274`, `render:127-145,595` | `enabled` |
| `progress_bar` | `enabled`, `height`, `y` | `graph:275-279` | `enabled` |
| `watermark` | `file` | `render:582` | `file` (pode ser `null`) |
| `cut_rules` | `min_total_s`, `max_total_s`, `pad_start_s`, `pad_end_s`, `neighbor_gap_s`, `filler_max_words`, `filler_regex[]`, `lead_trim_max_words`, `lead_trim_regex[]`, `lead_trim_words[]` | `render:577`, `audit`, `creator` | todos |
| `sfx[]` | `{role, file, at_s, volume, skip_s}` | `render:589`, `graph:288-294` | `file`, `at_s` |
| `post` | `base_tags[]`, `title_max` | `post.py`, `audit` | todos |
| `broll` | `enabled`, `in_s`, `swoosh`, `swoosh_lead_s`, `swoosh_volume` | `graph:188`, `render:521-539` | `enabled` |
| `music` | `enabled`, `fade_s`, `start_s`, `volume` | `render:545-551`, `graph:295-304` | `enabled` |
| `tracking` | `enabled`, `detector`, `alvo`, `amostra_fps`, `corte_scene`, `max_buraco_s`, `min_score`, `multirosto` (enum), `outlier{janela,n}`, `rdp_eps_px`, `suavizacao{tipo,sigma_s}`, `vmax_px_s`, `zona_morta_px`, `salto_frac` (de `track.DEFAULTS`) | `track.params_of` | `enabled` |
| `overlay` | `engine` (enum `hyperframes|hyperframes-title`), `pack`, `fallback`, `timeout_s`, `workers`, `sprites{<id>:{crop[4], t_src}}` (mapa livre de ids) | `render:657-669`, `advanced` | `engine` |
| `overlay_cards` | `enabled`, `card_top`, `card_h`, `lead_s`, `min_card_s`, `max_card_s`, `max_cards` | `render.cards_cfg`, `creator` | `enabled` |
| `interludes` | `engine`, `cards_motion`, `hook_protect_s`, `max_each_s`, `max_share`, `min_gap_s`, `podcast_visible_min`, `timeout_s`, `workers` | `render:405-468`, `motion/interludes` | — |
| `steps[]` | `deprecated`: AVISO `campo_obsoleto` (6 receitas, sem leitor) | — | — |
| `layers[]` | novo (§4.2) | `graph` | — |

**Contrato do `clip-1.schema.json`:**

| Grupo | Chaves | `x-tempo` | Observação |
|---|---|---|---|
| Identidade | `schema` (const), `id` (`^C\d+$`), `nome`, `campaign`, `episode`, `recipe`, `source`, `offset_s` | — | obrigatórios: `schema`, `recipe`, `segments` |
| Corte | `segments[[a,b]]` (a<b), `segments_origem`, `phases[{role,start,end}]` | origem | `phases` já validado no pré-voo (`fases_invalidas`) |
| Câmera | `cameras[[de,ate,cx(,cy)]]` (3-4 números) | origem | — |
| Texto de tela | `hook[]` (strings), `cta_question`, `title`, `titles_alt[]`, `caption_short`, `description_yt`, `hashtags[]`, `keywords[]`, `tags[]` | — | — |
| Elementos | `pops[{file,at,duration?,side?,height?,y?}]`, `triggers[{say,file,lead_s?,duration?,side?,height?,y?}]`, `people_pops[]`, `auto_people`, `sfx[]` (mesmo item da receita) | pops `at` = final; triggers por fala | — |
| Layouts | `split_images[]`, `split_auto`, `split_videos{source{file,credit,rights,logo_boxes},items[{src_start,crop[4],evidence,r9,subject}]}`, `split_cards{schema,items[{kind,eyebrow,title,say,...}]}` | final/fala | — |
| Extras | `broll[{file,start,end,src_start}]`, `music{file,start_s,volume?,fade_s?}` | final | — |
| Motion | `interludes{schema,pack,items,limits}`, `visual_plan` (opaco aqui: já tem `advanced.validate`) | fala | — |
| Overrides | `overrides`: **validado contra `recipe-1`** sem `required`; erro com caminho `$.overrides...` | — | 0 clipes usam hoje [V] |
| Metadados do sistema | `ai_draft`, `snap_report`, `people_warnings`, `split_auto_warnings` | — | `additionalProperties: true` **só dentro deles**; o nível de cima é fechado |

**Comportamento:**
- R1.1 `recipe.load(name, overrides)` valida (a) os `overrides` sozinhos (`$.overrides.*`) e (b) a receita mesclada. Os achados voltam junto com a receita, em `recipe["_schema_findings"]`, que **não vai** para `<rn>.recipe.json`, ou numa função irmã `load_checked`. Assim não muda a assinatura usada por `creator`, `audit` e `validate_interludes` [H: escolher na implementação, mas o filtro gerado não pode mudar].
- R1.2 `render.render()` valida o `clip.json` na entrada, antes de qualquer I/O. `ERRO` vira `SystemExit` com a lista de caminhos; `AVISO` entra em `info["warnings"]`.
- R1.3 `helpers._preflight` roda a mesma validação **primeiro** e escreve os achados em `preflight.md`, numa seção "Contrato (schema)". `--preflight-only` continua saindo com código 0 (sem `--strict`), conforme o `AGENTS.md` §5.
- R1.4 Modo de transição: uma constante `UNKNOWN_KEY_LEVEL = "AVISO"` em `core/jsonschema_lite.py` (ou `settings/*.yaml`, se o usuário preferir) vale para campo desconhecido e `campo_obsoleto`. Tipo errado, obrigatório ausente e etiqueta errada são **ERRO desde o dia 1**: hoje já acabariam em `KeyError`/`TypeError` no meio do render, então a única mudança é a mensagem sair melhor e mais cedo.
- R1.5 Novo `clippia validate [--recipe X | --spec <clip.json> | --all]` na factory `edit`: valida as 12 receitas e/ou um `clip.json`, com saída `--compact`/`--json`. Também é o comando do teste de CI.
- R1.6 `audit.py:67-71` passa a usar o mesmo validador (remove a checagem duplicada da etiqueta).

**Arquivos:** `app/core/jsonschema_lite.py` (novo), `app/factories/edit/schemas/{recipe-1,clip-1}.schema.json` (novos), `app/factories/edit/recipe.py`, `app/factories/edit/render.py` (início de `render`), `app/factories/edit/helpers.py` (`_preflight`), `app/factories/edit/cli.py` (subcomando `validate`), `app/factories/audit/audit.py`, `app/tests/test_schema.py` (novo), `app/ARCHITECTURE.md` (seção de contratos).

### 4.2 Item 2: ordem de camadas declarada em dados

**Contrato** (`recipe.layers`, opcional; sem ele vale `DEFAULT_LAYERS`, que reproduz a ordem atual):
```json
"layers": [
  {"id": "base",      "z": 0},
  {"id": "broll",     "z": 10},
  {"id": "overlay",   "z": 20},
  {"id": "watermark", "z": 30},
  {"id": "pops",      "z": 40},
  {"id": "progress",  "z": 50},
  {"id": "text",      "z": 60}
]
```
- `overlay` = HyperFrames (interlúdios, `advanced`, título). `pops` = pops, triggers e people_pops. `text` = o `ass=` único (legenda, hook e cartões ASS). As fotos e trechos do split fazem parte de `base` (layout), não são camada solta.
- **Fora de `layers`, fixos:** `speed` (`setpts`) vem sempre depois da camada de maior `z`. A cadeia de áudio (concat → atempo → sfx → música → loudnorm) não tem `z`: a ordem dela é semântica (sfx em tempo final depois do `atempo`; sidechain sobre voz+sfx; loudnorm por último). Fica documentada e fixa.

**Regras** (validadas em `recipe.load`, todas ERRO):

| Código | Regra | Por quê |
|---|---|---|
| `layers_id` | `id` fora do catálogo, repetido, ou lista incompleta (os 7 ids precisam aparecer) | Lista parcial deixaria a ordem implícita de volta |
| `layers_z_empate` | Dois `z` iguais; `z` não inteiro | Determinismo |
| `layers_base` | `base` não é o menor `z` | Tudo é composto sobre o layout |
| `layers_marca` | `watermark` abaixo de `broll` ou de `overlay` | Campanha reprova clipe sem marca visível (`render.py:583-588`; `plano-interludios-motion-c14.md:82`: "Marca d'água: sempre por cima") |
| `layers_texto_broll` | `text` abaixo de `broll` | Legenda nunca some sob B-roll |

E no pré-voo, AVISO:
- `legenda_sob_overlay`: `text` abaixo de `overlay` com interlúdios ou `advanced` ativos. A legenda some durante o interlúdio; isso só é legítimo se for intencional.
- `trim_cards` **continua existindo**, mas muda de justificativa: um cartão ASS não convive com interlúdio, qualquer que seja o z (cartão por cima tapa o interlúdio; por baixo, fica invisível). Só a docstring muda (`render.py:389`).

**Implementação (determinística):**
- R2.1 Separar **alocação de entradas** de **encadeamento**. A ordem de `inputs` (e portanto os índices `[k:v]`) continua igual à de hoje, qualquer que seja o `z`. Cada camada vira uma função pura `(fg, last) -> (fg, last)` (`_layer_broll`, `_layer_overlay`, `_layer_watermark`, `_layer_pops`, `_layer_progress`, `_layer_text`), e o `build` as chama em ordem crescente de `z`. Os rótulos (`[bo0]`, `[bgo]`, `[o1]`, `[op0]`, `[o2]`) ficam como estão.
- R2.2 A conversão `fps=30/speed` do overlay vai junto com a camada `overlay`, onde quer que ela caia.
- R2.3 `B-roll só no layout standard` (`graph.py:243-244`) sai do grafo e vira regra do schema/pré-voo (`schema_valor`), com a mesma mensagem.
- R2.4 O `preflight.md` ganha uma seção **"Pilha de camadas"**: tabela `z | camada | ativa? | janelas de tempo (final)`, feita do plano. É o "prever sem renderizar" do PRD rejeitado, sem comando novo.

**Arquivos:** `app/factories/edit/graph.py` (refatoração de `build`, `DEFAULT_LAYERS`), `app/factories/edit/render.py` (docstring de `trim_cards`), `app/factories/edit/preflight.py` (avisos + seção), schema (`layers`), `app/ARCHITECTURE.md`, `app/tests/test_layers.py` (novo), `app/tests/golden/recipes/*.filter.txt` (novos).

### 4.3 Item 3: conserto do loudnorm de 2 passadas

**Medição de viabilidade (C01, só leitura de `bruto/raw.mp4`, cadeia de voz dos 4 trechos):** a análise só de áudio levou **1,2 s de relógio**. Com 1 passada: **-14,4 LUFS / -2,7 dBTP**. Com 2 passadas (`linear=true`): **-14,1 LUFS / -2,9 dBTP**, `normalization_type: linear` [V]. Medidas de entrada: I -19,74, TP -8,63, LRA 3,4, offset +0,40.

**Contrato:**
- R3.1 `graph.build` passa a expor a cadeia de áudio numa função pura e reutilizável, `_audio_chain(recipe, tl, sfx, music, idx_map) -> (linhas, rótulo)`, usada pelo `build` (sem mudar o texto; golden byte-idêntico) e por uma nova `graph.audio_plan(recipe, tl, src, sfx, music) -> Plan`. A `audio_plan` gera o **grafo só de áudio**: entradas `-vn -ss s0 -t L -i src` por trecho (`-vn` **antes de cada `-i`**), mais sfx e música; `concat=n=N:v=0:a=1`; mesma cadeia `atempo → sfx → música`; e no fim `loudnorm=I:TP:LRA:print_format=json` mapeado para `-f null -`. A cadeia de vídeo, a marca, as fotos e o overlay nem entram.
- R3.2 Entradas achatadas (`for a in plan.inputs: cmd += a`, como em `render.py:727-728`) e filtro **por arquivo**: `<rn>.loudnorm-analise.filter.txt` em `_fontes`, passado com `-/filter_complex` e `cwd=fonts`.
- R3.3 Parse: pegar o bloco entre a última linha `{` e a `}` seguinte no stderr e fazer `json.loads` do bloco inteiro (multilinha). Chaves obrigatórias: `input_i`, `input_tp`, `input_lra`, `input_thresh`, `target_offset`. Valor `-inf` (silêncio) conta como falha.
- R3.4 Segunda passada **sem regex sobre o filtro**: `graph.build(..., loudnorm_measured=m)` emite diretamente `loudnorm=I:TP:LRA:measured_I:measured_TP:measured_LRA:measured_thresh:offset:linear=true,aresample=48000[aln]`. Com `loudnorm_measured=None`, o texto fica idêntico ao de hoje. O `re.sub` de `render.py:705-719` sai.
- R3.5 Arquivos: `<rn>.filter.txt` continua sendo o plano de **1 passada** (determinístico, é o que o golden compara). O ffmpeg recebe `<rn>.filter.final.txt` (com `measured_*`). Os valores medidos vão para `<rn>.loudnorm.json` (escrita atômica).
- R3.6 **Dry-run não mede**: a análise só roda depois do `if dry` (corrige I3).
- R3.7 **Fallback com log, nunca calado:** qualquer falha (timeout de 120 s, exit≠0, JSON ausente, chave ausente, `-inf`) gera `logevt.warn(codigo="ln_fallback", motivo=...)` **e** um aviso em `info["warnings"]` (aparece no terminal e no `post`). O render segue com 1 passada. Exceção genérica não é mais engolida: só se capturam `subprocess.TimeoutExpired`, `OSError`, `json.JSONDecodeError` e `KeyError`.
- R3.8 **Verificação pós-render:** `ebur128=peak=true` no MP4 (só áudio, ~1-2 s [H]) grava `lufs_i`/`tp` em `<rn>.loudnorm.json`. Se |I − alvo| > 0,3 ou TP > -1,0, sai AVISO `lufs_fora_do_alvo`. Quando o loudnorm não consegue o linear (TP), ele volta sozinho para o modo dinâmico; esta checagem é o que pega esse caso.

**Impacto:** o volume final de **todas** as receitas sobe ~0,4-1,1 dB (de -14,5/-15,1 para ~-14,0). Isso muda o som de clipes que o usuário já aprovou. Precisa de **OK explícito** (§8, P1) e de nota no `app/ARCHITECTURE.md:262` ("loudnorm de 2 passadas") e no changelog do commit.

**Arquivos:** `app/factories/edit/graph.py` (`_audio_chain`, `audio_plan`, parâmetro `loudnorm_measured`), `app/factories/edit/render.py` (reescrita de `_loudnorm_two_pass`, ordem dry/análise, verificação pós-render), `app/ARCHITECTURE.md`, `app/tests/test_loudnorm.py` (novo).

### 4.4 Item 4: `cameras[]` descartado com tracking

**Regra correta** (a do `face-tracking-prd.md`, RF4/RF6/RF8):

| Bloco (`track.blocos[].origem`) | `cx` usado |
|---|---|
| `rosto` | trajetória suavizada (como hoje) |
| `camera` (multirosto) ou `padrao` (sem rosto) | `cx` da janela de `cameras[]` que cobre o instante; sem janela, `framing.default_cx` |
| buraco > `max_buraco_s` dentro de bloco `rosto` | idem `camera`/`padrao` (RF4) [H: hoje `fill_gaps` + `smooth_block` seguram o vizinho; confirmar se vale mudar] |

**Contrato:**
- R4.1 `compute_keys(..., default_cx, p, cuts, cameras=None)`: `cameras` chegam **convertidas para a linha concatenada pré-speed** (o mesmo referencial das chaves), por uma função pura `cameras_to_pre(cameras, tl) -> list[(t0, t1, cx)]` que reaproveita o recorte trecho a trecho de `camera_exprs` (`graph.py:76-82`). Nos blocos `camera`/`padrao`, a trajetória é o degrau constante do `cx` da janela (com troca seca dentro do bloco se houver mais de uma janela). Os avisos passam a dizer de onde veio o `cx` (`cx=1155 da câmera` ou `cx=960 padrão`).
- R4.2 `track_for_clip` passa `spec.get("cameras", [])` e **inclui `cameras` na `chave`** (`track.py:298`); senão um `track.json` velho seria reaproveitado depois de editar as câmeras.
- R4.3 `graph.py:207` mantém `if track: cx = track_expr(track)`, porque a trajetória já embute as câmeras. O **comentário** é corrigido para "a trajetória já usa cameras[] nos blocos sem rosto; ver track.compute_keys". `cy` continua vindo de `camera_exprs` (tracking v1 é só x) [V `graph.py:206`].
- R4.4 Pré-voo: com `tracking.enabled` e um `<rn>.track.json` de `chave` válida, `sem_janela_camera` só avisa sobre trechos que tenham bloco `camera`/`padrao`. Sem track.json, continua como hoje, com o sufixo "(tracking ligado: só afeta blocos sem rosto)".
- R4.5 O teste `test_sem_rosto_cai_no_cx_da_camera_com_aviso` é **corrigido**: passa a dar `cameras=[[10,12,1300]]` e espera `cx≈1300`. Entra um teste novo para o caso sem câmera (espera `default_cx`).

**Arquivos:** `app/factories/vision/track.py`, `app/factories/edit/graph.py` (comentário + `cameras_to_pre` exportável), `app/factories/edit/helpers.py`/`preflight.py` (R4.4), `app/tests/test_track.py`, `app/tests/test_graph_track.py`.

### 4.5 Item 5: `atempo` × "Sem atempo"

**Investigação:**
- `docs/planejamento/01_extracao/01-extracao-cuts.md:19-20`: "Áudio em 1,3x (atempo) → **Removido**: economiza ~23% mas degrada texto de fala rápida e nomes próprios, que é o insumo da busca" e "Uma passada a 1,0x com `word_timestamps=True`" [V]. A decisão é **sobre a transcrição**.
- `AGENTS.md:48` põe "Sem atempo" na mesma frase de "uma passada de transcrição com palavras" [V]: é o resumo daquela decisão.
- `docs/planejamento/00_contexto/elicitacao-fluxo-video.md:226` já registrou a dúvida ("o AGENTS.md diz 'sem áudio acelerado (atempo)' no contexto da transcrição; as receitas usam 1,15x no render… vale o usuário confirmar") e que a `standard` a 1,15x **foi aprovada** [V].
- O `atempo` do render está no código desde o release limpo (`022e05a`, 2026-12-01), junto com o texto do AGENTS [V `git log -S atempo`]. As duas coisas coexistem desde o início, então isso não é regressão.

**Decisão:** manter a prática e **corrigir o texto do `AGENTS.md`**. Trocar "Sem atempo;" por: "Sem atempo **na transcrição** (uma passada a 1,0x com palavras); no render, acelerar é escolha da receita (`speed`, aplicado por `setpts`+`atempo` no fim do grafo)". Justificativa: a evidência mostra que a regra nasceu para proteger o ASR; a 1,15x no render foi aprovada pelo usuário; mudar a prática mexeria no ritmo de 9 receitas sem queixa nenhuma. A edição do `AGENTS.md` **não** está no escopo deste PRD: precisa do OK do usuário (§8, P3).

### 4.6 Item 6: achados do parecer que entram (80/20)

| ID | Requisito | Entra? | Motivo |
|---|---|---|---|
| R6.1 | **Plano relâmpago na borda do trecho** (I9): em `track.compute_keys`, um bloco < `min_bloco_s` (padrão 0,5 s) colado no início ou no fim de um trecho gera AVISO `plano_relampago` com o intervalo. O pré-voo, se a receita tem tracking ou layout com vídeo em cima, roda `camera.scene_cuts` **só nos 0,6 s das bordas** de cada trecho (decodifica ~1,2 s por trecho [H barato]) e emite o mesmo AVISO, sugerindo recuar o fim do trecho para antes do corte. | **Sim** | Bug visível no C01, já pago (`scene_cuts` existe) |
| R6.2 | `sem_janela_camera` × tracking | **Sim**, em R4.4 | — |
| R6.3 | `check_schema` aplicado a `clip/1`/`recipe/1` | **Sim**, coberto por R1 | — |
| R6.4 | Limiar `tracking_bloco_curto` de 0,2 s → absorvido por R6.1 (0,5 s, configurável em `tracking.min_bloco_s`) | **Sim** | Um número a menos solto no código |
| R6.5 | Snapshots de filtro para as 12 receitas (I10) | **Sim**, é pré-requisito de R2/R3 | Sem isso, "byte-idêntico" não é verificável |
| R6.6 | Remover `steps[]` e `framing.anchor_y_src` das receitas | **Sim, na F4**, depois de 1 ciclo em AVISO | Campo morto engana quem edita |
| — | `--preview` barato (540x960, ultrafast) | Não | Ninguém pediu; o render leva ~20 s |
| — | Catálogo de assets por ID / probe declarado × real | Não | Ganho pequeno; `probe_video` + `check_asset` cobrem os casos reais |
| — | Referencial único de tempo | Não | Ver §2.2; vira só a anotação `x-tempo` |
| — | Adapter `ffmpeg_skill.py`, geradores RemoCN sem uso | Não (limpeza separada) | Fora do caminho de produção |
| — | Remotion / `timeline.json` / novo motor / editor visual | **Não** | §2.2 |

---

## 5. Testes e critérios de aceite

### 5.1 Testes (em `app/tests/`, rodados por `clippia test`)

| Arquivo | Teste | Tipo |
|---|---|---|
| `test_render_snapshots.py` (novo, **feito antes de mexer no grafo**) | Para cada uma das 12 receitas, monta um `graph.build` com fixture sintética e sem I/O: 2 trechos, marca, 1 pop; fotos se `split`; `vclips` se `split-video`; `broll`+`music` se ligados; caminho de overlay se `overlay`/`interludes`; chaves de track se `tracking`. Compara com `golden/recipes/<receita>.filter.txt` **byte a byte** e `plan.inputs` com `golden/recipes/<receita>.inputs.json`. Não depende de campanha. | unitário |
| idem | Golden Tyson existente (`test_editing.py:115`) continua passando | integração (pula sem campanha) |
| `test_schema.py` | As 12 receitas validam com **0 ERRO**; as únicas AVISO permitidas são `campo_obsoleto` de `steps`/`framing.anchor_y_src` (lista fechada no teste) | unitário |
| idem | Os 3 `clip.json` de `golden/` validam com 0 ERRO | unitário |
| idem | 8 erros plantados, cada um com código **e caminho** esperados: `$.brol` (desconhecido), `$.overrides.tracking.enable` (desconhecido em override), `$.broll[0].end` string (tipo), `$.segments` ausente (obrigatório), `$.schema = "clip/2"` (etiqueta), `$.layout.type = "splitt"` (valor), `$.cameras[0]` com 2 números (tamanho), `$.steps` (obsoleto → AVISO) | unitário |
| idem | Se `jsonschema` estiver instalado: os dois validadores concordam nos 8 casos e nas 12 receitas (senão `skipTest`) | unitário |
| `test_layers.py` | Sem `layers` = `DEFAULT_LAYERS` = snapshot. Com `pops` acima de `text`, a linha `ass=` vem antes do overlay dos pops e os índices `[k:v]` não mudam. Empate, id desconhecido, lista incompleta, `watermark` < `overlay` e `text` < `broll` geram cada um o seu ERRO | unitário |
| `test_loudnorm.py` | Parse do stderr real de 12 linhas (fixture capturada) → dict; stderr sem JSON → `None` + aviso; `-inf` → fallback | unitário |
| idem | `graph.audio_plan` não contém `[cv]`, `scale`, `overlay`, `ass=`; contém `concat=n=N:v=0:a=1` e a **mesma** sequência atempo/sfx/música do `build` (comparação das linhas de áudio) | unitário |
| idem | `build(..., loudnorm_measured=m)` difere do snapshot **só na linha do loudnorm** | unitário |
| idem, marcado `@lento` | lavfi: `sine` + `anoisesrc` de 20 s gravados em arquivo temporário; 2 passadas; ebur128 do resultado entre -14,3 e -13,7 LUFS e TP ≤ -1,0 | integração (ffmpeg) |
| `test_track.py` | Bloco multirosto/sem rosto dentro de uma janela de câmera recebe o `cx` da câmera; sem janela, recebe `default_cx`; `chave` muda quando `cameras` muda; bloco de 0,27 s na borda gera `plano_relampago` | unitário |
| `test_graph_track.py` | Com track e `cameras`, o `cx` do filtro é só `track_expr` (sem `between` de câmera) e o `cy` continua com `camera_exprs` | unitário |
| `test_editing.py` | `render(..., dry=True)` **não chama** `subprocess` para a análise de loudnorm (mock) | unitário |

### 5.2 Critérios de aceite (gates)

| # | Critério | Como medir |
|---|---|---|
| A1 | 100% dos snapshots das 12 receitas byte-idênticos depois de F1, F2 e F3 (exceção: em F1, a linha do loudnorm **só** no `filter.final.txt`) | `clippia test` |
| A2 | Re-render de C01 (`simple-plus`), C14 (`standard-cards`, `split-cards`) e C23 (`advanced-papel`): **-14,3 ≤ I ≤ -13,7 LUFS e TP ≤ -1,0 dBTP**; log com `loudnorm 2 passadas` e `normalization_type=linear` em ≥ 3 dos 4 | `ffmpeg -af ebur128=peak=true` + `clip-score` |
| A3 | Custo da análise ≤ 10% do tempo do render do clipe (medido: 1,2 s contra ~20 s) | `wall_s` no log |
| A4 | Fallback provocado (fonte sem áudio no fixture) gera aviso visível no terminal e em `info["warnings"]`; o render termina | teste + execução manual |
| A5 | `clippia validate --all`: 12 receitas com 0 ERRO; 166 `clip.json` reais com 0 ERRO (os AVISOs listados num relatório, sem gravar nada em `cortes/`) | comando |
| A6 | Os 8 erros plantados são pegos pelo `--preflight-only` (seção "Contrato" do `preflight.md`), não no meio do ffmpeg | teste |
| A7 | C01 com `cameras` sintética: blocos não-rosto no `cx` da câmera; `track.json` recalculado ao mudar `cameras` | teste + `track.png` |
| A8 | C01 atual: o pré-voo emite `plano_relampago` no trecho 201,67-204,53 (corte em 204,256) | `--preflight-only` |
| A9 | `AGENTS.md`, `ARCHITECTURE.md` e docstrings sem contradição sobre atempo, loudnorm (2 passadas) e cameras×tracking | revisão |

---

## 6. Riscos (pre-mortem: "três meses depois, o que quebrou?")

| # | O que quebrou | Prob. | Mitigação |
|---|---|---|---|
| K1 | **Uma receita antiga mudou de filtro sem ninguém perceber** na refatoração das camadas | média sem snapshot, baixa com | Snapshots das 12 receitas **antes** de tocar no `graph.py` (F0); qualquer diff falha o teste |
| K2 | **O volume novo soa diferente** em clipes que o usuário já aprovou e re-renderiza (+0,4 a +1,1 dB) | alta (é o efeito desejado) | OK explícito (P1); nota no changelog; `<rn>.loudnorm.json` registra o que foi medido; quem quiser re-render idêntico tem a 1 passada como fallback documentado [H: flag não prevista; decidir em P1] |
| K3 | **O linear não fecha** em fala com picos altos (o loudnorm volta sozinho ao dinâmico) e o alvo não é atingido | média [H] | R3.8 detecta e avisa; se > 25% dos clipes caírem, avaliar `alimiter` antes do loudnorm (fase própria, porque muda o som) |
| K4 | **Schema em ERRO bloqueia clipe legítimo** num campo que o levantamento não viu (gerado pelo swarm, por exemplo) | média | F2 em AVISO por pelo menos 1 ciclo de produção; `clippia validate --all` sobre os 166 clips reais antes da F4; o schema nasce do levantamento das 12 receitas + 166 clips + greps de leitura |
| K5 | **Schema e código divergem** (alguém adiciona um campo na receita e esquece o schema) | alta com o tempo | O campo novo dá AVISO na hora (é o objetivo); teste "toda chave das 12 receitas está no schema"; nota em `ARCHITECTURE.md` ("campo novo = schema + leitor + teste") |
| K6 | **O `layers` vira a desculpa para camadas ilegais** (marca escondida) | baixa | Regras L de §4.2 em ERRO; `cobre_marca_dagua`/`elemento_cobre_rosto` do pré-voo continuam |
| K7 | **A refatoração do áudio quebra a sincronia** sfx/música | baixa | `_audio_chain` única para `build` e `audio_plan`; teste de igualdade das linhas de áudio; snapshot |
| K8 | **O `track.json` em cache ignora a câmera nova** | média sem R4.2 | `cameras` na `chave` |
| K9 | **Swarm/`creator` quebram** por usar `recipe.load` e receber achados | baixa | `load` mantém a assinatura e o tipo de retorno; os achados vão por função irmã/chave interna que não é serializada (R1.1) |
| K10 | **`scene_cuts` nas bordas deixa o pré-voo lento** | baixa [H] | Só 0,6 s por borda; mede-se na F3; se passar de 3 s por clipe, roda só no render |

---

## 7. Fases (80/20) com gates

| Fase | Entrega | Esforço | Gate para seguir |
|---|---|---|---|
| **F0, rede de proteção** | `test_render_snapshots.py` + `golden/recipes/*` das 12 receitas, gerados do código **atual** | P (½ dia) | 12 snapshots commitados; `clippia test` verde |
| **F1, bugs** | (a) loudnorm de 2 passadas (R3.1-R3.8) e dry-run sem análise (I3); (b) cameras × tracking (R4.1-R4.5); (c) `plano_relampago` (R6.1, R6.4) | M (2 dias) | A1, A2, A3, A4, A7, A8. **Exige o OK P1 antes do merge de (a)** |
| **F1.5, texto** | Ajuste do `AGENTS.md` (atempo) e do `ARCHITECTURE.md` (loudnorm, cameras) | P | A9; OK P3 |
| **F2, schema em AVISO** | `jsonschema_lite`, os 2 schemas, integração em `recipe.load`/`render`/`_preflight`/`audit`, `clippia validate` | M (2 dias) | A5, A6; 1 ciclo de produção (≥ 5 clipes renderizados) sem AVISO inesperado |
| **F3, camadas declarativas** | `layers` + `DEFAULT_LAYERS` + funções por camada + regras L + seção "Pilha de camadas" no `preflight.md` | M (1,5 dia) | A1 (byte-idêntico sem `layers`); `test_layers.py` verde |
| **F4, schema em ERRO** | `UNKNOWN_KEY_LEVEL = "ERRO"`; remover `steps[]` e `framing.anchor_y_src` das receitas (em `app/`, sem tocar `cortes/`) | P (½ dia) | `validate --all` com 0 ERRO nas receitas; clips antigos com AVISO só nos metadados; OK P4 |

Total estimado: **~6-7 dias** [H]. A F3 é a de menor valor imediato. Se o usuário não tiver um caso concreto de camada (P5), ela pode esperar sem bloquear F4.

Nada aqui muda caminhos: as saídas continuam em `cortes/C##/<receita>.mp4`, os metadados em `_fontes/` e o cache em `.clippia/`. Não se escreve em `bruto/` nem em `content/`.

---

## 8. Perguntas em aberto (decisões do usuário)

1. **P1. Volume:** você aceita que **todas** as receitas passem a sair a -14,0 LUFS (±0,3), cerca de 0,4 a 1,1 dB mais alto do que os clipes já aprovados (-14,5 a -15,1)? Re-renders de clipes antigos também vão mudar de volume.
2. **P2. Se o linear não fechar** (pico alto demais), prefere aceitar o resultado do modo dinâmico com AVISO (~-14,4) ou adicionar um limitador antes do loudnorm (muda o som e vira fase própria)?
3. **P3. `AGENTS.md`:** posso trocar "Sem atempo" por "Sem atempo na transcrição; no render, `speed` da receita decide"? A alternativa, tirar o 1,15x das receitas, muda o ritmo de 9 receitas aprovadas, e eu não recomendo.
4. **P4. Campos mortos:** posso remover `steps[]` (6 receitas) e `framing.anchor_y_src` (2 gaming) na F4, ou algum deles é documentação que você lê?
5. **P5. Camadas:** existe hoje um caso concreto de ordem que você quer e não consegue (o que por cima de quê, em qual clipe)? Sem caso, a F3 entra só como refatoração com `DEFAULT_LAYERS` e pode ir para depois da F4.
6. **P6. Modo AVISO → ERRO:** a chave de transição fica como constante no código (decisão de desenvolvedor) ou em `settings/*.yaml` (decisão sua, sem mexer em código)?
