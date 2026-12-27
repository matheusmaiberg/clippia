# Case C4 — "replica Tom Cruise": swipe rate de 20%

> Análise estrutural da timeline `tl653` (projeto Concat `Guillaume Dulude 001`, 26,689s, 79 clips), feita em 26/12/2026 a partir dos dados do projeto (inventário + `project_get`). Os frames de `preview_frame` voltaram pretos (cache conhecido) — toda afirmação abaixo vem de timings/keyframes registrados na timeline, não de leitura visual.
>
> **Métrica:** o dashboard mostrava ~80%. Lido certo, 80% é **quem ficou assistindo** (viewed/kept watching) → **swipe rate ≈ 20%** (quem saiu). Primeira lição do case: conferir a definição da métrica antes de diagnosticar o hook.

## 1. Começo: a frase do hook

A fala abre com uma pergunta fechada de 1,5s inteira:

| Tempo | Evento |
|---|---|
| 0,00 | Entrevista já na tela (split, dois ângulos) + música sobe |
| 0,03–1,53 | Legenda: **"you ever seen a video of Tom Cruise?"** |
| 1,03–1,53 | O nome (**Tom Cruise?**) fecha a pergunta — curiosidade nomeada em ~1s |

Não há intro, logo, título ou contexto antes: a primeira frase já é a promessa, e a palavra mais valiosa (o nome famoso) cai a um terço dela.

## 2. Os 5 primeiros segundos, segundo a segundo

| Tempo | O que acontece | Função |
|---|---|---|
| 0,00–1,53 | Hook falado sobre a entrevista (split, push de scale já na 1ª frase: 2,813→3,15) | Promessa + movimento desde o frame 1 |
| 1,53–2,20 | **Respiro 1:** 0,9s sem legenda após a pergunta | Suspense — a pergunta fica aberta |
| 2,20–2,44 | Flash visual (0,24s) | Aviso do interrupt |
| **2,282** | **Plim (ding) começa — no mesmo frame** em que a risada do Tom Cruise entra em overlay (`c803`, 2,28–4,38s) | **Interrupt triplo sincronizado** na janela de decisão do swipe (~2s) |
| 2,44–4,10 | "Just having an interview." sobre a risada em movimento (scale keyframed 2,1→3,15 + pan offX) | Prova visual imediata da promessa |
| 4,204 | Camera-flash SFX + flash visual | Marcador de saída do overlay |
| 4,375 | Troca de ângulo da entrevista (outra pessoa, `offX 0,81`) | Novidade visual sem custo de fala |
| 4,70–9,18 | "He laughs wildly at very weird things and weird times, and it's…" (push de novo na keyword) | Desenvolvimento curto até o payoff |

Em 5 segundos: **3 eventos visuais novos** (overlay, troca de ângulo, flash de saída) + 1 evento sonoro marcado. Nada dura mais que ~2s sem que algo mude na tela.

## 3. Os respiros (e o que cada um faz)

| Respiro | Onde | Duração | Por que não vira swipe |
|---|---|---|---|
| **R1 — pós-pergunta** | 1,53–2,44 | 0,9s sem legenda | É suspense desenhado: o plim+flash do fim do respiro o preenchem; quem ia sair, fica pro interrupt |
| **R2 — entre frases** | 4,10–4,70 | 0,6s | Mascara a troca de ângulo (4,375) e a saída do overlay: o corte "respira" junto com a frase |
| **R3 — respiro-espetáculo** | 9,18–16,15 | ~7s sem fala nem legenda | É o payoff: a risada que o hook prometeu. Anunciado antes (boom swoosh 8,88 + fade-to-white 8,98–9,40), split aos 9,18 e **fullscreen aos 10,6s**, com pan/punch keyframed — sem legenda de propósito. Saída também marcada (flash SFX+visual 15,81–16,42) |
| **R4 — fecho denso** | 16,15–26,69 | 10,5s só de entrevista | Sem SFX novos; ancorado por um único punch de scale (~22s, em "increase, increase") e termina aberto em reticências: *"…facial expression at the wrong timing…"* |

Regra que emerge: **respiro sem legenda só é seguro no payoff** (R3) — e só porque foi anunciado (boom+fade) e prometido no hook. Respiro de frase (R1/R2) é curto (<1s) e termina num evento.

## 4. Padrões extraídos (processo)

### P1 — Hook-pergunta com nome ≤ ~1,25s
Frase única, fechada, ≤2s, com a palavra-valor (nome próprio/conceito) no primeiro terço. Nada antes dela além do rosto falando.

### P2 — Interrupt triplo sincronizado na janela 2–3s
SFX seco + flash visual + elemento visual novo começando **no mesmo frame** (offsets ≤0,1s; no C4, ding e overlay em 2,282 exatos, flash 0,08s antes). É o antídoto do swipe: o cérebro registra "mudou" antes de decidir sair.

### P3 — Cadência de novidade visual ≤2s nos primeiros 10s
Overlay entra/sai, troca de ângulo, push, transição — pelo menos 5 eventos em 10s. No C4: 2,28 overlay · 4,38 ângulo · 8,88 boom/fade · 9,18 risada entra · 10,6 fullscreen.

### P4 — Punch keyframed na keyword, nunca zoom contínuo
Elevação curta de scale (ex.: base 2,813 → 3,15) ancorada na palavra que importa — no hook (1ª frase), em "laughs wildly", na repetição "increase, increase", e dentro dos b-rolls (overlay 2,1→3,15). Zoom contínuo não aparece.

### P5 — Payoff anunciado e entregue em tela cheia
Anúncio de 0,3–0,5s (boom + fade) → payoff fullscreen sem legenda (o "espetáculo" prometido). Duração do bloco sem legenda ≤ ~7s e só aqui.

### P6 — Saídas também marcadas
Toda troca grande tem marcador na saída (flash SFX+visual no fim do overlay em 4,204 e no fim do bloco da risada em 15,81). Corte sem marcador lê como erro; com marcador, lê como ritmo.

### P7 — Mix limpo com SFX isolados
Fala normalizada (≈ −14 LUFS via `concat.loudness` nas takes), cama musical baixa e constante (vol 0,14), 1 SFX seco por evento (ding, camera-flash ×2, boom) — nenhum SFX compete com a palavra do hook.

### P8 — Legenda de leitura rápida
Palavra a palavra com pop de 0,08s, tudo branco bold (Georgia), upcoming a 55% de opacidade: o olho lê sem voltar atrás, e o nome do hook aparece grande no seu segundo.

## 5. Checklist de QA (antes de publicar)

- [ ] Métrica lida com a definição certa (viewed × swiped away) — nunca diagnosticar pelo número cru
- [ ] Hook: frase única ≤2s; palavra-valor ≤1,25s
- [ ] Interrupt triplo agendado entre 2–3s, com os 3 começos alinhados (≤0,1s)
- [ ] ≥3 eventos visuais novos nos primeiros 5s; ≥5 nos primeiros 10s
- [ ] Payoff ≤10s, anunciado 0,3–0,5s antes; bloco sem legenda só no payoff (≤7s)
- [ ] Punch keyframed só nas keywords; respiros de frase <1s terminando num evento
- [ ] Saídas do overlay/bloco marcadas com flash/SFX
- [ ] Mix conferido no MP4 final: fala ≈ −14 LUFS **e** TP ≤ −1 dBTP (o render anterior do C4 media +0,17 dBTP — repost exige re-masterizar)

## 6. Aplicação ao C5a (30,36s, em montagem)

| Padrão | C4 (referência) | C5a (estado atual → ajuste) |
|---|---|---|
| P1 Hook | Nome aos 1,03s | "So love is a **projection**" — conceito aos 1,92–2,56s; mais lento, mas é a frase-título do clipe. Aceitável se P2 calçar |
| P2 Interrupt | Ding+flash+overlay em 2,282 | B-roll do Tony entra em 1,90 **mudo** → adicionar plim+flash no mesmo frame |
| P3 Cadência | Evento a cada ~2s | B-rolls em 1,9 / 7,9 / 11,6 / 14,95 / 21,8 / 27,2 — ok, mas sem marcadores sonoros nas entradas |
| P4 Punch | Scale 2,813→3,15 nas keywords | Cru com scale fixo 3,16 → punches em projection/story/human/data/voice |
| P5 Payoff | Risada fullscreen anunciada | Não se aplica R3 longo; os b-rolls curtos já são o payoff fatiado |
| P6 Saídas | Flash na saída | Adicionar flash/SFX nas saídas dos b-rolls longos (Tony 4,6; BR 29,2) |

## Caveats

- **n = 1, correlação ≠ causalidade.** O swipe de 20% foi reportado pelo usuário em 26/12/2026; os padrões acima são leitura do desenho do corte (a sincronia em milésimos entre ding/overlay/flash indica intenção, não acidente), mas só se provam repetindo o kit em outros clipes e comparando.
- A leitura de "80% = ficou" é a interpretação corrente de viewed/swipe nas plataformas de Shorts; se o painel for outro (ex.: % de retenção média), os números mudam de sentido — conferir na fonte antes de reusar o case como benchmark.
- Frames de preview do C4 voltaram pretos (bug de cache já conhecido) — por isso o case é estrutural (timings, keyframes, lanes), não visual.
