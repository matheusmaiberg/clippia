# Efeitos eficientes

## Índice
- Princípio: no clipe vs layer solta
- Mapa de decisão (o que vai onde)
- Zoom de abertura e punches (keyframes)
- Catálogo: ids que existem (verifique antes)
- Quando NÃO adicionar efeito

## Princípio

Efeito **contínuo, de beat ou de zoom** mora **no próprio clipe** (efeito embutido) ou em **keyframe** — não em clip `layer`/`transition` separado. Layer solta custa: criar clip, posicionar, acertar duração, e fica mais um item para desalinhar ao mover/cortar. No clipe, o efeito dura junto com ele e acompanha qualquer trim.

**Layer só vale** quando o efeito precisa cobrir **vários cortes num pedacinho só** (ex.: Light Leak Flash sobrepondo dois clipes por 0,18s) — aí a camada curta é a forma certa.

## Mapa de decisão

| Pra quê | Forma eficiente (id + campo) | Evitar |
|---|---|---|
| Zoom-in de abertura / punch em palavra | `keyframe_set` em `scale` no vídeo (ex.: 1,9→2,05 em 0,6s) | transição Zoom duplicada na mão |
| Pulso no beat / flash rítmico | `concat.beat-pulse` embutido (`videoEffects`) | layer Flash repetida |
| Tremida de punchline | `concat.impact` / `concat.beat-shake` embutidos (`videoEffects`) | layer Prism/Shake solta |
| Grade antiga (film/VHS) contínua | `concat.film`/`concat.super-8`/`concat.vhs` embutidos (`videoEffects`) ou no bin | layer Old Film por trecho |
| **Look escurecido de podcast** | `concat.adjust` (Saturation −20, Blacks −20, Contrast +10) embutido (`videoEffects`), **só no clipe original** (fala/raw); ver `preferencias.md` | grade no B-roll ou no bin (mata a quebra visual) |
| Glow na keyword “titanium” | `concat.glow`/`concat.halation` embutidos, curtos | — |
| Flash único sobre vários cortes | `effect_layer_add` curto (`concat.flash`) | — (layer é certa aqui) |
| Transição entre cenas | transição real na junção (`transitionIn` do clipe) | Fade to Black duplicado com imagem no meio |

Confirme sempre com `effects_list` (kind `effect`/`filter`/`transition`) antes de prometer um efeito — nome parecido não é garantia de existência.

## Campo × canal (onde cada coisa mora — não confundir)

| O que é | Campo no `clip_update` |
|---|---|
| Efeito/filter de **imagem** no clipe (effect **e** filter do catálogo) | **`videoEffects`** |
| Filtro de **áudio** no clipe | `filters` |
| Transição na junção | `transitionIn` |
| Efeito cobrindo vários cortes | `effect_layer_add` (layer) |

> **`filters` é ÁUDIO.** Aplicar `concat.adjust` em `filters` volta “ok” e é **no-op silencioso** para imagem (foi o erro nº2 de 20/12/2026 — PNG byte-idêntico; só o readback revelou).
>
> **Colisão de nomes (mesma palavra, outro canal):** `concat.flash` (effect) ≠ `concat.flash-transition`; `concat.zoom-blur` ≠ `concat.zoom-blur-transition`; `concat.light-leak` ≠ `concat.light-leak-transition`; `concat.glitch` ≠ `concat.glitch-transition`. No mapa, use sempre id completo + campo.

## Zoom de abertura e punches (keyframes)

- Propriedades animáveis: `scale`, `offsetX/Y`, `rotation`, `stretchX/Y`, `opacity`, `volume` (via `keyframe_set`/`keyframe_clear`, posição como **fração do clipe** 0–1, com `ease`).
- Abertura: dois keyframes de `scale` no primeiro clipe de fala (início → +0,6s) puxam o olho pro rosto antes da primeira palavra — gancho visual sem trilha nova.
- Punch em keyword: pico curto de `scale` (sobe e volta em ~0,2s) centrado no instante da palavra. Um punch por punchline; dois punches seguidos + shake = mareio (ver “quando NÃO”).

## Favoritos verificados (runtime manda — reconfirme com effects_list)

> Isto **não** é o catálogo: é só o subconjunto já provado em uso. O catálogo vivo (47 effects, 57 filters, 28 transitions, 25 audio em 20/12/2026) mora no `effects_list` da sessão — consulte lá antes de prometer qualquer id.

- **effect:** `concat.beat-pulse` (bpm, amount, length), `concat.beat-shake` (bpm, amount, length, punch, blur), `concat.impact` (amount, length, punch, direction, blur), `concat.zoom-pulse` (bpm, amount, blur), `concat.shake`, `concat.prism-shake`, `concat.flicker` (amount, speed), `concat.flash`, `concat.glow`, `concat.halation`, `concat.chromatic-aberration` (shift), `concat.strobe` (speed, amount, colour), `concat.old-film` (age, scratches, grain), `concat.film-grain`, `concat.vhs-tracking`, `concat.motion-blur` (length, angle).
- **filter:** `concat.adjust` (saturation, blacks, contrast, shadows, exposure… — o look escurecido), `concat.film` (grain, warmth), `concat.super-8` (preset fechado, sem knobs), `concat.vhs` (bleed, lines), além dos looks (`Teal & Orange`, `Noir`, `Vibrance`…).
- **transition:** `concat.zoom-transition` (Zoom), `concat.zoom-blur-transition` (Zoom Blur), `concat.flash-transition` (Flash), `concat.light-leak-flash` (Light Leak Flash), `concat.blur-dissolve` (Blur Dissolve), `concat.fade-black` (Fade to Black), `concat.glitch-transition` (Glitch), `concat.film-burn` (Film Burn)…

## Mesclar a cadeia (nunca substituir às cegas)

`videoEffects` e `filters` são **a lista inteira** da cadeia: enviar `[adjust]` **substitui** o que já havia (pode apagar shake/punch aplicados). Antes de qualquer `clip_update` com esses campos:

1. Leia a cadeia atual (`timeline_read`/`project_get`).
2. Remova só o id que você vai trocar; mantenha o resto.
3. Envie a lista mesclada e **releia** para confirmar (ver `armadilhas.md`).

## Quando NÃO adicionar efeito

- **Cru podcast sem pedido:** o padrão das timelines do projeto (C1–C6) é **sem efeito nenhum** nos crus. Efeito contínuo/grade só entra com pedido explícito do usuário ou caso a caso documentado (ex.: look da C7). Copiar grade de uma timeline de referência para outra sem o usuário pedir foi o erro da C8 (20/12/2026).
- **Sobre a punchline já marcada:** se a palavra já tem zoom + caption amarela + card, mais shake só suja. Um destaque por vez.
- **Shake + pulse juntos no mesmo instante** sem respiro: testar um de cada vez (1 variável por versão, como no resto da edição).
- **Efeito contínuo em todo o vídeo** por hábito (Flicker full-duration): só se for grade intencional do projeto; senão, tire.
- **Sem evidência de retenção:** sem curva por segundo, não redesenhe timestamps “pra compensar” — preserve o que já foi provado e mude uma variável.
