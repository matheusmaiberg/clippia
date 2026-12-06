# Mapeamento Motion/Interludes → remocn

> **Objetivo:** Substituir componentes próprios (HyperFrames/GSAP) por componentes remocn (Remotion/React) onde houver equivalente funcional e visual. Onde não houver, manter como `"engine": "internal"` ou compor de múltiplos remocn.

---

## Tabela Resumo

| Componente Próprio | Tipo/Função | Componente(s) remocn Equivalente | Seção remocn | Status | Props-chave a Mapear |
|---|---|---|---|---|---|
| **Elements (motion/elements.py)** | | | | | |
| `mesa_papel` | Fundo textura papel | `backdrop` + `paper-wobble` | Layout + Effects | ✅ Mapear | `ground`, `grain`, `theme` |
| `folha_rasgada` | Papel rasgado (shape) | `paper-tear` (transition) ou compor `torn-paper` | Transitions | ⚠️ Parcial | `direction`, `speed`, `color` |
| `letras_resgate` | Letras recorte jornal | `ransom-note` | Typography/Letter mechanics | ✅ Mapear | `text`, `style`, `color`, `fontFamily` |
| `etiqueta_texto` | Etieta com fita | `label` (compor: `badge` + `tape`) | UI Blocks | ⚠️ Compor | `text`, `color`, `rotation`, `tape` |
| `risco_marcador` | Risco/linha à mão | `ink-underline` ou `squiggle` | Typography + Motion Graphics | ✅ Mapear | `path`, `color`, `duration` |
| `carimbo` | Carimbo redondo | `stamp` | Logo Stings | ✅ Mapear | `text`, `ink_color`, `rotation`, `scale` |
| `ficha_capitulo` | Ficha capítulo (papel + label) | `card` + `badge` | UI Blocks | ⚠️ Compor | `title`, `subtitle`, `accent_color` |
| `fita_adesiva` | Fita adesiva zigzag | Compor: `tape` element | — | ❌ Gap | — |
| `cartao_anuncio` | Card anúncio borda dupla | `card` | UI Blocks | ✅ Mapear | `title`, `border`, `shadow` |
| `regua_vida` | Régua da vida (ticks + labels) | `ruler-scrub` | Numbers | ✅ Mapear | `from`, `to`, `marks[]`, `label` |
| `marcador_regua` | Marcador desliza na régua | `pitch-over` | Numbers | ✅ Mapear | `start`, `end`, `value`, `label` |
| `contador_rolo` | Contador rola números | `carry-count` ou `live-ticker` | Numbers | ✅ Mapear | `from`, `to`, `step`, `label` |
| `aliancas` | Anéis entrelaçados | Compor: `venn-merge` | Motion Graphics | ⚠️ Compor | `rings[]`, `colors[]` |
| `sol_meio_tom` | Sol meio-tom (pontos) | `halftone-shape` | Motion Graphics | ✅ Mapear | `shape`, `dots`, `color` |
| `mar_listras` | Mar listrado | Compor: `striped-background` | — | ❌ Gap | — |
| `skyline_rasgado` | Skyline rasgado | Compor: `torn-paper` + custom shape | Effects | ❌ Gap | — |
| `palmeira` | Palmeira silhueta | — | — | ❌ Gap | — |
| `notas_voando` | Notas $ voando | `gravity-pile` (com $ custom) | Camera | ⚠️ Compor | `items[]`, `gravity` |
| `aviao_jato` | Avião + rastro | `map-hop` (nosso) → `dot-map` + `path` | Numbers + Media | ⚠️ Compor | `from`, `to`, `path`, `plane` |
| `seta_marcador` | Seta curva apontando | `ink-arrow` | Effects | ✅ Mapear | `from`, `to`, `color`, `hand_drawn` |
| `recorte_meio_tom` | Foto meio-tom em moldura | `shards-to-grid` (1 item) ou `stage` | Media | ✅ Mapear | `image`, `frame`, `halftone` |
| `rasgo_transicao` | Transição rasgo papel | `paper-tear` | Transitions | ✅ Mapear | `direction`, `color`, `duration` |
| **Interludes v2** | | | | | |
| `stat-counter` | Contador {from,to,label,unit,stamp} | `counter` + `stat-reveal` | Numbers/Stat reveals | ✅ Mapear | `from`, `to`, `label`, `unit`, `stamp`, `duration` |
| `quote-torn` | Citação rasgada + quote_say | `quote-hero` + `paper-tear` | Typography + Transitions | ✅ Mapear | `quote`, `quote_say`, `speaker`, `accent`, `about` |
| `photo-collage` | Foto meio-tom + moldura + label | `shards-to-grid` (1 cell) ou `up-close` | Media | ✅ Mapear | `image`, `crop`, `label`, `sub`, `side` |
| `headline-stack` | 2-4 linhas empilhadas | `headline-stack` (exato!) | Typography/Headline reveals | ✅ Mapear EXATO | `lines[]`, `kicker`, `stagger`, `say[]` |
| `timeline-ruler` | Régua temporal + marks + carimbo | `ruler-scrub` + `pitch-over` | Numbers | ✅ Mapear | `from`, `to`, `start`, `end`, `marks[]`, `label`, `stamp` |
| **Interludes v1** | | | | | |
| `title-slam` | Nome + cargo + carimbo | `headline-reveal` + `stamp` | Typography + Logo Stings | ✅ Mapear | `name`, `sub`, `stamp`, `font`, `colors` |
| `map-hop` | Mapa Natural Earth + rota + avião | `dot-map` + `path` custom | Numbers | ⚠️ Compor | `places[]`, `route`, `counter` |
| `speech-bubbles` | Balões mão + quote literal | `speech-bubble` (não existe) → `quote-hero` + `handwrite` | Typography | ⚠️ Compor | `bubbles[]`, `tag`, `quote_say` |

---

## Detalhamento por Componente

### Elements (motion/elements.py)

#### `mesa_papel` → `backdrop` + `paper-wobble`
- **remocn `backdrop`**: Full-frame fill com background animado. Aceita `ground` (WebGL gradient) e `theme`.
- **remocn `paper-wobble`**: Stop-motion reshoot jitter (paper vibe). Adiciona `paper-wobble` wrapper no conteúdo.
- **Mapeamento**:
  - `PAPER_CSS` (SVG feTurbulence) → `backdrop` com `ground: "paper"` (se existir) ou `background: "var(--cor-papel)"`
  - Determinístico: `paper-wobble` usa seeded random (remocn usa `@remotion/random`)
  - Props: `theme`, `ground`, `grain`, `className`

#### `folha_rasgada` → `paper-tear` (transition) OU elemento custom
- **remocn `paper-tear`**: Transition que rasga o frame. Não é um elemento estático.
- **Opção A**: Usar `paper-tear` como transition de entrada/saída do elemento.
- **Opção B**: Criar elemento `torn-paper` custom (não existe no remocn).
- **Props**: `direction` (esq_dir, cima_baixo), `color` (kraft/acento), `speed`, `texture`

#### `letras_resgate` → `ransom-note`
- **remocn `ransom-note`** (Typography/Letter mechanics): Letras recortadas de jornal, estilo ransom note.
- **Mapeamento direto**: `text`, `style` (cutout/mixed), `color`, `fontFamily`, `size`, `stagger`
- **Diferença**: Nosso usa fontes variadas (ArialBlack, ImpactF, GeorgiaB, CourierB) + rotação aleatória por letra. remocn pode ter menos variação.

#### `etiqueta_texto` → Compor: `badge` + `tape` element
- **remocn não tem "label com fita" pronto**. UI Blocks tem `badge`, `tag`, `label`.
- **Composição**: `badge` (texto) + elemento `tape` custom (SVG zigzag) + `paper-wobble` wrapper.
- **Props**: `lines[]`, `color` (acento/kraft/papel), `rotation`, `tape: boolean`, `type_on: boolean`

#### `risco_marcador` → `ink-underline` OU `squiggle`
- **remocn `ink-underline`** (Typography): Brush stroke drags under handwritten text. Stop-motion.
- **remocn `squiggle`** (Motion Graphics): Flat line draws along straight course, wave swims forward.
- **Nosso**: Path SVG com `stroke-dashoffset` (forma "rabisco" ou linha reta).
- **Mapeamento**: `ink-underline` para estilo mão; `squiggle` para linha reta animada.
- **Props**: `path` (SVG), `color` (ink/acento), `duration`, `stroke_width`, `hand_drawn: boolean`

#### `carimbo` → `stamp`
- **remocn `stamp`** (Logo Stings): Carimbo redondo com texto, tinta, rotação.
- **Mapeamento direto**: `text`, `ink_color`, `rotation`, `scale`, `border_style` (double), `background` (rgba amarelo), `shake_on_land`, `flash_on_land`
- **Nosso**: `t_land` controla o momento do baque + tremor + flash (2 frames).

#### `ficha_capitulo` → `card` + `badge`
- **remocn `card`** (UI Blocks): Card com borda, sombra, conteúdo.
- **remocn `badge`** (UI Blocks): Pequeno label colorido.
- **Composição**: Card papel rasgado (`torn-paper` shape) + badge amarelo à esquerda (vertical) + texto duas linhas.
- **Props**: `title` (linha 1), `subtitle` (linha 2), `accent_color` (amarelo), `torn: boolean`, `rotation`

#### `fita_adesiva` → **GAP** (compor custom)
- **remocn não tem fita adesiva zigzag**. Criar elemento `tape` custom (SVG path zigzag).
- **Props**: `text` (opcional), `color` (acento/kraft), `rotation`, `zigzag: boolean`

#### `cartao_anuncio` → `card`
- **remocn `card`** (UI Blocks): Card com borda dupla, sombra, centralizado.
- **Mapeamento**: `title`, `border_color` (ink), `border_width` (8px), `background` (white), `shadow` (drop-shadow), `rotation`

#### `regua_vida` → `ruler-scrub`
- **remocn `ruler-scrub`** (Numbers): Régua scruba ticks até ano alvo.
- **Nosso**: Régua fixa 18-45 anos, ticks maiores a cada 10, labels "20s/30s/40s", ação `pinta_decada` pinta faixa amarela.
- **Mapeamento**: `from`, `to`, `major_step` (10), `minor_step` (1), `labels[]` (em ticks maiores), `highlight_range` (para `pinta_decada`), `scrub_animation: boolean`

#### `marcador_regua` → `pitch-over`
- **remocn `pitch-over`** (Numbers): Número conta acima de régua de ticks, marker desliza.
- **Nosso**: Seta + caixa amarela com valor, desliza de `de` até `ate` na régua.
- **Mapeamento**: `ruler_from`, `ruler_to`, `marker_start`, `marker_end`, `marker_label`, `count_up: boolean`, `duration`

#### `contador_rolo` → `carry-count` OU `live-ticker`
- **remocn `carry-count`** (Numbers): Contador grande alcança valor com carry visível entre colunas.
- **remocn `live-ticker`** (Numbers): Contador rola dígitos como live feed.
- **Nosso**: Rola de `de` até `ate` em passos de `passo_s` (default 0.07s), cada passo `set textContent`.
- **Mapeamento**: `from`, `to`, `step_duration`, `font_size`, `block_style` (yellow + double border ink), `rotation`, `sound_tick` (slot_tick), `sound_pop` (pop)

#### `aliancas` → Compor: `venn-merge`
- **remocn `venn-merge`** (Motion Graphics): Dois círculos Design/Code sobrepõem, lens preenche com logo.
- **Nosso**: Dois anéis entrelaçados (stroke duplo ink+yellow), drop_bounce entrance.
- **Composição**: Dois `ring` elements custom + animação `drop_bounce`.

#### `sol_meio_tom` → `halftone-shape`
- **remocn `halftone-shape`** (Motion Graphics): Forma meio-tom (pontos).
- **Nosso**: Círculo amarelo com radial-gradient pontos (16px) + mask linear-gradient fade bottom.
- **Mapeamento**: `shape` (circle), `dots_size`, `dots_color` (ink), `fade_direction` (bottom), `inner_shadow` (inset ring ink)

#### `mar_listras` → **GAP** (compor custom)
- **remocn não tem "mar listrado"**. repeating-linear-gradient animado.
- **Composição**: `backdrop` com `background: repeating-linear-gradient(...)` + `paper-wobble`.

#### `skyline_rasgado` → **GAP** (compor custom)
- **remocn não tem skyline rasgado**. Nosso: buildings aleatórios (seed por id) + clip-path polygon rasgado.
- **Composição**: `torn-paper` shape custom com building silhouettes.

#### `palmeira` → **GAP** (compor custom)
- **remocn não tem palmeira**. Silhueta SVG com folhas rotacionadas.

#### `notas_voando` → `gravity-pile` (com $ custom)
- **remocn `gravity-pile`** (Camera): Círculos/quadrados/triângulos caem, batem, se empilham.
- **Nosso**: Notas $ (papel branco + borda ink + texto $) caem com stagger, rotation aleatória.
- **Composição**: `gravity-pile` com `custom_content: "$"` + `paper-wobble` + stagger entrance.

#### `aviao_jato` → `dot-map` + path custom OU manter internal
- **remocn `dot-map`** (Numbers): Mapa pontilhado acende cidades + counter.
- **Nosso**: Avião SVG voa de `de_x` até `ate_x` com rastro tracejado opcional.
- **Mapeação**: Não há equivalente direto. Manter `"engine": "internal"` ou compor `stage` + `simulated-cursor` (como avião) + path SVG.

#### `seta_marcador` → `ink-arrow`
- **remocn `ink-arrow`** (Effects): Seta mão desenha de A para B em stop-motion poses.
- **Nosso**: Bézier curve SVG `stroke-dashoffset` + ponta da seta (path separado) aparece no final.
- **Mapeamento**: `from`, `to`, `color` (acento), `stroke_width`, `hand_drawn: true`, `arrowhead: boolean`

#### `recorte_meio_tom` → `shards-to-grid` (1 cell) OU `stage`
- **remocn `shards-to-grid`** (Media): Shards 3D snap into 5-cell grid + headline.
- **remocn `stage`** (Layout): Screenshot em plano perspectiva + camera moves.
- **Nosso**: Foto meio-tom (halftone) em moldura papel + fita adesiva, slide_overshoot entrance.
- **Mapeamento**: `image` (sprite_file), `halftone: true`, `frame` (paper border), `tapes[]` (2 fitas), `entrance` (slide_overshoot_esq/dir), `rotation`

#### `rasgo_transicao` → `paper-tear`
- **remocn `paper-tear`** (Transitions): Rip frame down middle, fling halves apart, fibrous edges.
- **Nosso**: Full screen ou half screen, cor kraft/acento, direção esq_dir ou cima_baixo, duração 0.2s.
- **Mapeamento**: `direction` (horizontal/vertical), `color` (kraft/acento), `duration`, `full_screen: boolean`, `track_index` (z-order)

---

### Interludes v2

#### `stat-counter` → `counter` + `stat-reveal`
- **remocn `counter`** (Numbers/Stat reveals): Número grande rola de from até to.
- **remocn `stat-reveal`** (Numbers/Stat reveals): Número grande revelado com label/unit.
- **Nosso**: Bloco amarelo borda dupla ink, label cima, unit embaixo, fromchip papel riscado quando rola começa, carimbo opcional no fim com baque+tremor+flash.
- **Mapeamento completo**:
  - `from`, `to` → `counter.from`, `counter.to`
  - `label` → `stat.label` (acima, amarelo)
  - `unit` → `stat.unit` (abaixo)
  - `stamp` → `stat.stamp` (carimbo final) → usar `stamp` component
  - `fromchip` (papel com valor inicial riscado) → custom: `paper-tear` + `ink-underline` (riscado)
  - `slot_tick` sound a cada passo → `counter.sound: "tick"`
  - `pop` sound no pouso → `counter.sound: "pop"`
  - `thud` + `shake` + `flash` no carimbo → `stamp` props

#### `quote-torn` → `quote-hero` + `paper-tear` transition
- **remocn `quote-hero`** (Typography): Big pull quote com frase italic sublinhada + atribuição founder.
- **remocn `paper-tear`** (Transitions): Entrada/saída rasgando papel.
- **Nosso**: Folha papel rasgada (slap) + 2 fitas (kraft/acento) + aspas amarelas grandes + palavras aparecem no ritmo (stagger) + accent (marca-texto amarelo em palavras) + ficha `who` entra pela direita + `about` opcional topo.
- **Mapeamento**:
  - `quote` + `quote_say` (validação literal) → `quote-hero.quote` + validação pré-voo
  - `who` → `quote-hero.attribution` (name, role)
  - `about` → `quote-hero.eyebrow` (label topo)
  - `accent` → `quote-hero.highlight` (palavras sublinhadas/amarelas)
  - Entrada: `paper-tear` transition IN + `paper-tear` transition OUT
  - Fitas: custom `tape` elements (2)
  - Aspas grandes: custom `quote-mark` element
  - Palavras stagger: `quote-hero.stagger_words: true`
  - Saída: slide esq (transition)

#### `photo-collage` → `shards-to-grid` (1 cell) OU `up-close`
- **remocn `shards-to-grid`** (Media): Shards 3D snap into 5-cell grid + headline + captions.
- **remocn `up-close`** (Media): Image zoomed in detail → pulls back to framed shot + caption.
- **Nosso**: Sprite meio-tom (halftone) do próprio episódio em moldura papel + 2 fitas + etiqueta label|sub embaixo da legenda. Foto só desliza e assenta (rotação ≤6°). `photo_say` ou `t_src` define frame.
- **Mapeamento**:
  - `sprite_file` (halftone) → `shards-to-grid.images[0]` + `halftone_filter: true`
  - `crop` / `ref` → `shards-to-grid.crops[0]` + `face_detection: true`
  - `label` + `sub` → `shards-to-grid.captions[0]` (duas linhas)
  - `side` (esq/dir) → `shards-to-grid.entrance_direction` + `slide_overshoot`
  - `rot` (-6 a 6) → `shards-to-grid.rotation`
  - **Restrição pessoa real**: `shards-to-grid` permite `animation: "slide_only"` (sem zoom/spin/stamp)

#### `headline-stack` → `headline-stack` (EXATO!)
- **remocn `headline-stack`** (Typography/Headline reveals): 2-4 linhas empilhadas, entram uma a uma, stagger.
- **Nosso**: 2-4 tiras papel rasgado (amarelo/branco alternado, tortas), entram no ritmo da fala (`say` ancora), última com baque+tremor. Kicker opcional topo.
- **Mapeamento 1:1**:
  - `lines[]` {text, say?} → `headline-stack.lines[]` {text, anchor_time?}
  - `kicker` → `headline-stack.kicker`
  - `stagger` (step) → `headline-stack.stagger`
  - `say` (frase literal) → `headline-stack.anchor` (timestamp)
  - Última linha baque: `headline-stack.last_line_impact: true`
  - Cores alternadas amarelo/branco: `headline-stack.alternate_colors: [yellow, white]`
  - Rotações fixas: `headline-stack.rotations: [-2.5, 1.8, -1.4, 2.4]`
  - Paper texture: `headline-stack.paper_texture: true`

#### `timeline-ruler` → `ruler-scrub` + `pitch-over`
- **remocn `ruler-scrub`** (Numbers): Régua scruba ticks até ano alvo.
- **remocn `pitch-over`** (Numbers): Marker desliza sobre régua contando valor.
- **Nosso**: Régua papel rasgada (tira branca) escala automática (nice_step), major/minor ticks, labels redondos, marcas (bandeirinhas) até 4, marcador amarelo (seta+caixa) desliza `start`→`end` contando (roll_values), faixa amarela marca trecho, carimbo no ponto final, zona baixo spanchip "INÍCIO → FIM".
- **Mapeamento**:
  - `from`, `to` → `ruler-scrub.from`, `ruler-scrub.to`
  - `start`, `end` → `pitch-over.marker_start`, `pitch-over.marker_end`
  - `marks[]` {at, label} → `ruler-scrub.marks[]` + `pitch-over.flags[]`
  - `label` → `ruler-scrub.title`
  - `stamp` → `stamp` component no `marker_end`
  - `nice_step` automático → `ruler-scrub.auto_step: true`
  - `spanchip` zona baixo → custom `span-chip` element

---

### Interludes v1

#### `title-slam` → `headline-reveal` + `stamp`
- **remocn `headline-reveal`** (Typography/Headline reveals): Headline revela palavra por palavra.
- **remocn `stamp`** (Logo Stings): Carimbo cai com baque.
- **Nosso**: Nome grande com franja prisma (vermelho/azul), etiqueta cargo (chip), carimbo cai (scale 2.2→1, rotation -14→-6, power4.in), tremor+flash no palco no pouso do carimbo.
- **Mapeamento**:
  - `name` (palavras) → `headline-reveal.text` (split words) + `headline-reveal.prism_fringe: true` (custom: red/blue offset layers)
  - `sub` → `headline-reveal.subhead` (chip style)
  - `stamp` → `stamp` component com `t_land` sincronizado
  - Tremor/flash no carimbo: `stamp.shake_on_land: true`, `stamp.flash_on_land: true`
  - Entrada: `headline-reveal.enter: "back.out(1.6)"`, `stamp.enter: "power4.in"`
  - Saída: `headline-reveal.exit: "slide_left"`, `stamp.exit: "slide_left"`

#### `map-hop` → `dot-map` + path custom
- **remocn `dot-map`** (Numbers): Mapa pontilhado acende cidades + counter.
- **Nosso**: Mapa Natural Earth 110m (GeoJSON offline) vetorial, arco tracejado (great circle), avião SVG voa no arco, pousa com anel expansivo, counter opcional TRIPS. Janela `view` automática da rota (qualquer par PLACES, inclusive cruza Pacífico).
- **Mapeamento**:
  - `from`, `to` (PLACES keys) → `dot-map.from`, `dot-map.to` + `dot-map.places: PLACES`
  - Arco great circle → custom `great-circle-path` (SVG path calculado)
  - Avião SVG → custom `plane-sprite` anima no path
  - Anel pouso → `dot-map.landing_ring: true`
  - `counter` {label, to} → `dot-map.counter` {label, to}
  - Pan camera `pan0`→`pan1` → `dot-map.camera_pan: true`
  - **Gap**: Great circle path + plane sprite não existem no remocn. Compor ou manter internal.

#### `speech-bubbles` → `quote-hero` + `handwrite` (compor)
- **remocn `quote-hero`** (Typography): Pull quote com atribuição.
- **remocn `handwrite`** (Typography): Pen-written text, letter by letter, stop-motion.
- **Nosso**: 3 balões nuvem mão (contorno desenha, texto digita, tremido 'boil'), 1º balão = fala literal (`quote_say`), 2º "!!", 3º "?!", tag opcional. Sem figuras humanas. Cloud JS determinístico (hash seed).
- **Mapeamento**:
  - `bubbles[0]` {text, quote_say} → `quote-hero.quote` + validação `quote_say` + `handwrite` style
  - `bubbles[1]` "!!" → `quote-hero.punctuation[0]`
  - `bubbles[2]` "?!" → `quote-hero.punctuation[1]`
  - `tag` → `quote-hero.tag`
  - Balão nuvem shape: custom `speech-cloud` (SVG path determinístico)
  - Contorno desenha: `handwrite` + `ink-underline` (para contorno)
  - Texto digita: `handwrite` stagger per char
  - Tremido 'boil': `paper-wobble` no balão
  - **Gap**: Balão nuvem com rabinho + boil não existe pronto. Compor 3 componentes.

---

## Gaps (sem equivalente direto no remocn)

| Componente Próprio | Por que não tem equivalente | Solução |
|---|---|---|
| `fita_adesiva` (zigzag tape) | remocn não tem fita adesiva decorativa | Criar `tape` custom (SVG zigzag) + registrar como remocn-local |
| `mar_listras` (repeating gradient animado) | remocn não tem background "mar listrado" | Compor: `backdrop` + CSS `repeating-linear-gradient` + `paper-wobble` |
| `skyline_rasgado` (silhueta buildings + clip-path rasgado) | remocn não tem skyline custom | Compor: `torn-paper` shape + building silhouettes custom |
| `palmeira` (silhueta palmeira) | Específico demais | Manter internal ou criar `palm-silhouette` custom |
| `aviao_jato` (avião + rastro em cena) | remocn `dot-map` é mapa pontilhado, não vetorial com avião | Compor: `stage` + `simulated-cursor` (como avião) + SVG path custom OU manter internal |
| `aliancas` (anéis entrelaçados stroke duplo) | `venn-merge` é círculos preenchidos, não strokes entrelaçados | Compor: 2 `ring` elements custom + animação |
| `speech-bubbles` (balão nuvem + rabinho + boil) | remocn não tem speech bubble mão | Compor: `quote-hero` + `handwrite` + `speech-cloud` custom + `paper-wobble` |
| `map-hop` (great circle + avião sprite) | remocn `dot-map` não suporta great circle path + sprite | Compor ou manter internal |
| `fromchip` + `spanchip` (papelzinho com valor riscado / span) | Elementos específicos do stat-counter/timeline-ruler | Compor: `paper-tear` + `ink-underline` (riscado) + `badge` |
| `torn-paper` shape estático | `paper-tear` é transition, não shape | Criar `torn-paper` element custom |

---

## Componentes remocn que precisam verificação de docs (.md)

Os seguintes componentes remocn foram identificados como candidatos mas **precisam ter seus docs `.md` lidos para confirmar props exatas**:

| Componente | Docs URL | Status |
|---|---|---|
| `ransom-note` | https://remocn.dev/docs/typography/ransom-note.md | ⚠️ Precisa verificação |
| `stamp` | https://remocn.dev/docs/logo-stings/stamp.md | ⚠️ Precisa verificação |
| `paper-tear` | https://remocn.dev/docs/transitions/paper-tear.md | ⚠️ Precisa verificação |
| `ink-underline` | https://remocn.dev/docs/typography/ink-underline.md | ⚠️ Precisa verificação |
| `squiggle` | https://remocn.dev/docs/motion-graphics/squiggle.md | ⚠️ Precisa verificação |
| `ink-arrow` | https://remocn.dev/docs/effects/ink-arrow.md | ⚠️ Precisa verificação |
| `halftone-shape` | https://remocn.dev/docs/motion-graphics/halftone-shape.md | ⚠️ Precisa verificação |
| `gravity-pile` | https://remocn.dev/docs/camera/gravity-pile.md | ⚠️ Precisa verificação |
| `counter` | https://remocn.dev/docs/numbers/counter.md | ⚠️ Precisa verificação |
| `stat-reveal` | https://remocn.dev/docs/numbers/stat-reveal.md | ⚠️ Precisa verificação |
| `quote-hero` | https://remocn.dev/docs/typography/quote-hero.md | ⚠️ Precisa verificação |
| `shards-to-grid` | https://remocn.dev/docs/media/shards-to-grid.md | ⚠️ Precisa verificação |
| `up-close` | https://remocn.dev/docs/media/up-close.md | ⚠️ Precisa verificação |
| `headline-stack` | https://remocn.dev/docs/typography/headline-stack.md | ⚠️ Precisa verificação |
| `ruler-scrub` | https://remocn.dev/docs/numbers/ruler-scrub.md | ⚠️ Precisa verificação |
| `pitch-over` | https://remocn.dev/docs/numbers/pitch-over.md | ⚠️ Precisa verificação |
| `headline-reveal` | https://remocn.dev/docs/typography/headline-reveal.md | ⚠️ Precisa verificação |
| `dot-map` | https://remocn.dev/docs/numbers/dot-map.md | ⚠️ Precisa verificação |
| `handwrite` | https://remocn.dev/docs/typography/handwrite.md | ⚠️ Precisa verificação |
| `paper-wobble` | https://remocn.dev/docs/effects/paper-wobble.md | ⚠️ Precisa verificação |
| `backdrop` | https://remocn.dev/docs/layout/backdrop.md | ⚠️ Precisa verificação |
| `carry-count` | https://remocn.dev/docs/numbers/carry-count.md | ⚠️ Precisa verificação |
| `live-ticker` | https://remocn.dev/docs/numbers/live-ticker.md | ⚠️ Precisa verificação |
| `venn-merge` | https://remocn.dev/docs/motion-graphics/venn-merge.md | ⚠️ Precisa verificação |
| `card` | https://remocn.dev/docs/ui-blocks/card.md | ⚠️ Precisa verificação |
| `badge` | https://remocn.dev/docs/ui-blocks/badge.md | ⚠️ Precisa verificação |

> **Nota**: Antes de implementar adapters (ADPT-2B), ler cada `.md` acima para confirmar props, defaults e exemplos. Não inventar props.

---

## Próximos Passos (ADPT-2B)

1. **Ler docs `.md`** dos componentes marcados "Precisa verificação" acima.
2. **Criar adapters remocn** em `app/factories/edit/adapters/remocn/` que geram `.tsx` (Remotion components).
3. **Mapear props** 1:1 nas adapters (ex: `stat-counter` → `Counter.tsx` + `StatReveal.tsx` + `Stamp.tsx`).
4. **Componentes "Gap"**: Decidir se (a) mantêm `"engine": "internal"` (HyperFrames), (b) compõem múltiplos remocn, ou (c) criam componente remocn custom local (fora de escopo agora).
5. **Testar** cada adapter com `PROOF` fixtures dos interludes.

---

## Convenções de Nomenclatura para Adapters

```
app/factories/edit/adapters/remocn/
├── elements/
│   ├── TornPaper.tsx          # folha_rasgada
│   ├── RansomNote.tsx         # letras_resgate
│   ├── LabelTape.tsx          # etiqueta_texto
│   ├── InkUnderline.tsx       # risco_marcador
│   ├── Stamp.tsx              # carimbo
│   ├── ChapterCard.tsx        # ficha_capitulo
│   ├── Tape.tsx               # fita_adesiva (custom)
│   ├── AnnouncementCard.tsx   # cartao_anuncio
│   ├── LifeRuler.tsx          # regua_vida
│   ├── RulerMarker.tsx        # marcador_regua
│   ├── RollingCounter.tsx     # contador_rolo
│   ├── Rings.tsx              # alianças
│   ├── HalftoneSun.tsx        # sol_meio_tom
│   ├── StripedSea.tsx         # mar_listras (custom)
│   ├── TornSkyline.tsx        # skyline_rasgado (custom)
│   ├── PalmTree.tsx           # palmeira (custom)
│   ├── FlyingNotes.tsx        # notas_voando
│   ├── JetPlane.tsx           # aviao_jato (internal)
│   ├── InkArrow.tsx           # seta_marcador
│   ├── HalftonePhoto.tsx      # recorte_meio_tom
│   └── PaperTearTransition.tsx # rasgo_transicao
├── interludes/v2/
│   ├── StatCounter.tsx        # stat-counter
│   ├── QuoteTorn.tsx          # quote-torn
│   ├── PhotoCollage.tsx       # photo-collage
│   ├── HeadlineStack.tsx      # headline-stack
│   └── TimelineRuler.tsx      # timeline-ruler
└── interludes/v1/
    ├── TitleSlam.tsx          # title-slam
    ├── MapHop.tsx             # map-hop (internal)
    └── SpeechBubbles.tsx      # speech-bubbles (composto)
```

---

## Referências

- **Catálogo remocn**: https://remocn.dev/llms-components.txt
- **Nossos componentes**: `app/factories/motion/elements.py`, `app/factories/motion/catalog/*.py`
- **Planejamento interludes**: `docs/planejamento/05_interludios/tipos/*.md` (criados no ICM-1C)
- **Arquitetura**: `app/ARCHITECTURE.md` (contratos e receitas)