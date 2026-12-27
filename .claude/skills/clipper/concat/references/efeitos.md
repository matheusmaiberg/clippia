# Efeitos eficientes

## Princípio

Efeito **contínuo, de beat ou de zoom** mora **no próprio clipe** (`videoEffects`) ou em **keyframe** — não em `layer`/`transition` separado. No clipe, dura junto e acompanha qualquer trim; layer solta custa criar/posicionar/durar e desalinhar ao mover/cortar. **Layer só vale** quando o efeito precisa cobrir **vários cortes num pedacinho só** (ex.: Light Leak Flash sobrepondo dois clipes por 0,18s).

## Mapa de decisão

| Pra quê | Forma eficiente (id + campo) | Evitar |
|---|---|---|
| Zoom-in de abertura / punch em palavra | `keyframe_set` em `scale` (ex.: 1,9→2,05 em 0,6s) | transição Zoom duplicada na mão |
| Pulso no beat / flash rápido | `concat.beat-pulse` / `concat.flash` embutidos (`videoEffects`) | — |
| Tremida de punchline | `concat.impact` / `concat.beat-shake` embutidos | layer Prism/Shake solta |
| Grade antiga (film/VHS) contínua | `concat.film`/`concat.super-8`/`concat.vhs` embutidos ou no bin | layer Old Film por trecho |
| **Look escurecido** (perfil ativo manda — `preferencias.md`) | `concat.adjust` embutido, **só no original**: brainrot Saturation −20, Blacks −20, Contrast +10; podcast-split grade discreta Saturation −10, Sharpen 30 + film-grain 8 | grade no B-roll/bin (mata a quebra visual) |
| Glow na keyword | `concat.glow`/`concat.halation` embutidos, curtos | — |
| Flash único sobre vários cortes | `effect_layer_add` curto (`concat.flash`) | — (layer é certa aqui) |
| Transição entre cenas | transição real na junção (`transitionIn`) | Fade to Black duplicado com imagem no meio |

Confirme sempre com `effects_list` (kind `effect`/`filter`/`transition`) antes de prometer — nome parecido não é garantia de existência.

## Campo × canal (não confundir)

| O que é | Campo no `clip_update` |
|---|---|
| Efeito/filter de **imagem** no clipe (effect **e** filter) | **`videoEffects`** |
| Filtro de **áudio** no clipe | `filters` |
| Transição na junção | `transitionIn` |
| Efeito cobrindo vários cortes | `effect_layer_add` (layer) |

> **`filters` é ÁUDIO.** `concat.adjust` em `filters` volta “ok” e é **no-op silencioso** para imagem (só o readback revelou).
>
> **Colisão de nomes:** `concat.flash` (effect) ≠ `concat.flash-transition`; `concat.zoom-blur` ≠ `concat.zoom-blur-transition`; `concat.light-leak` ≠ `concat.light-leak-transition`; `concat.glitch` ≠ `concat.glitch-transition`. Use sempre id completo + campo.

## Zoom / punches (keyframes)

- Propriedades animáveis: `scale`, `offsetX/Y`, `rotation`, `stretchX/Y`, `opacity`, `volume` (via `keyframe_set`/`keyframe_clear`, posição como **fração do clipe** 0–1, com `ease`).
- Abertura: dois keyframes de `scale` no 1º clipe de fala (início → +0,6s) puxam o olho pro rosto antes da 1ª palavra.
- Punch em keyword: pico curto de `scale` (sobe/volta em ~0,2s) centrado na palavra. Um punch por punchline; dois punches seguidos + shake = mareio.

## Favoritos verificados (runtime manda — reconfirme com effects_list)

> Subconjunto já provado, **não** o catálogo: o vivo mora no `effects_list` da sessão — consulte antes de prometer qualquer id.

- **effect:** `concat.beat-pulse` (bpm, amount, length), `concat.beat-shake` (bpm, amount, length, punch, blur), `concat.impact` (amount, length, punch, direction, blur), `concat.zoom-pulse` (bpm, amount, blur), `concat.shake`, `concat.prism-shake`, `concat.flicker` (amount, speed), `concat.flash`, `concat.glow`, `concat.halation`, `concat.chromatic-aberration` (shift), `concat.strobe` (speed, amount, colour), `concat.old-film` (age, scratches, grain), `concat.film-grain`, `concat.vhs-tracking`, `concat.motion-blur` (length, angle).
- **filter:** `concat.adjust` (saturation, blacks, contrast, shadows, exposure…), `concat.film` (grain, warmth), `concat.super-8` (preset fechado), `concat.vhs` (bleed, lines), além dos looks (`Teal & Orange`, `Noir`, `Vibrance`…).
- **transition:** `concat.zoom-transition`, `concat.zoom-blur-transition`, `concat.flash-transition`, `concat.light-leak-flash`, `concat.blur-dissolve`, `concat.fade-black`, `concat.glitch-transition`, `concat.film-burn`.

## Mesclar a cadeia (nunca substituir às cegas)

`videoEffects`/`filters` são **a lista inteira**: enviar `[adjust]` **substitui** o que havia (apaga shake/punch). Antes:

1. Ler a cadeia atual (`timeline_read`/`project_get`).
2. Remover só o id trocado; manter o resto.
3. Enviar mesclado e **reler** para confirmar (`armadilhas.md`).

## Lane única de normalização (adjustment layer full-span)

Grade sobre **tudo** (B-roll incluso) sem repetir em cada clipe: **um clipe `layer` só, lane própria, início→fim**, efeito em `videoEffects` (cobre o quadro inteiro). Evidência: C9 `t2141` Adjustment 0→19,25s `[adjust, vignette]`; C8 `t2113` Flicker 0→18,71s `[flicker]`. Criar com `effect_layer_add`, aparar na timeline inteira, conferir span no readback. Embutido = grade só no cru/original; layer única = global — não misturar sem critério (adjust duplicado = grade 2×). Params no clipe layer: ler a cadeia antes de mexer.

## Quando NÃO adicionar efeito

- **Cru podcast sem pedido:** padrão C1–C6 = **sem efeito nenhum** nos crus. Efeito contínuo/grade só com pedido explícito ou caso documentado (ex.: C7). Copiar grade de referência sem pedido foi o erro da C8.
- Sobre punchline já marcada (zoom + legenda destacada do perfil + card): mais shake só suja. Um destaque por vez.
- Shake + pulse juntos sem respiro: testar um de cada vez (1 variável por versão).
- Efeito contínuo em todo o vídeo por hábito: só se for grade intencional; senão, tire.
- Sem evidência de retenção (curva por segundo), não redesenhe timestamps “pra compensar” — preserve o provado, mude uma variável.
