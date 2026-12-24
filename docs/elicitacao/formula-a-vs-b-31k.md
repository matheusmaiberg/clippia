# Fórmula A vs B — o vídeo de 31k (elicitação 21/12/2026)

> Artefato: 9 Shorts lançados nas últimas 48h no Double Coverage Clips + export dos 22 anteriores (29/11–20/12).
> Objetivo: quebrar o clip que estourou em 1 ou 2 fórmulas testáveis nos próximos clips, uma vs outra.
> Base: YouTube Studio Advanced (Since published) + teardown completo das 9 timelines no Concat DC 002 (só leitura, save:false).
> Métodos: Red Team vs Blue Team, Identify Risks, Hindsight/Pre-mortem, Stakeholder Round Table (2 lentes independentes, consolidadas aqui).

## Os números

| Clip | views | dur | avg % viewed | likes | CTR | impressões |
|---|---|---|---|---|---|---|
| `oj45t1yWJNo` "Manifested Breaking His Own Jaw" (C4 no Concat, tl533) | **31.663** | 15s | **115,4%** | 110 | 4,6% | 1.028 |
| DA0 "Retires If He Loses to Cedric Doumbe" | 4.137 | 14s | 136,6% | 17 | 4,0% | 202 |
| aj73 "Frank Sanchez than Anthony Joshua" | 3.842 | 22s | 74,9% | 13 | 4,8% | 545 |
| i_5 "Went Woo Getting Punched by Joshua" | 3.682 | 14s | 106,8% | 12 | 1,0% | 195 |
| C8 `gD9AckuQ-dI` "David Benavidez Wants Jai Opetaia First" | 2.130 | 19s | 82,9% | 6 | 9,6% | 387 |
| C6 `VDz8dM4XcXA` "Titanium Cranium" | 1.606 | 21s | 120,4% | 10 | 6,6% | 91 |
| tSok "No cap retire?" | 1.334 | 14s | **177,2%** | 10 | 5,3% | 207 |
| IP08 "Manifested Breaking His Own Jaw" (irmã 18s) | 1.280 | 18s | 93,9% | 7 | 2,6% | 155 |
| C9 `Yg_b0qJlids` "I Want Jai Opetaia First" (~1h de leitura) | 522 | 20s | 70,4% | 4 | 22,2% | 27 |

Mediana dos 22 anteriores: 1.645 views · 80,7% · 13 likes.
Breakout: traffic **Shorts feed 96,6%**, search 1,8% · stayed **76,9%** (swiped 23,1%) · curva **162% (0s) → 146% (1s) → 136% (3s) → 121% (5s) → 101% (7s) → 68% (15s)**.

## Problemas (com evidência)

1. **Tema/título não explica o breakout — verificado.** Mesmo tema: 31.663 (15s) vs 1.280 (18s) = **24,7×**. Copiar o título é copiar a variável errada.
2. **Retenção alta não distribui sozinha — verificado.** Maior avg% dos 9 (tSok **177,2%**) fez só 1.334 views; aj73 fez 3.842 com **74,9%**. Retenção abre a porta, não escala.
3. **Highlight completo não é da campeã — verificado (edição).** A C4 usa legenda uma-palavra-por-vez **0,032/900 só `motion pop`** (sem amarelo/vermelho). Frase+words+looks completo é C7/C8/C9 — avg% 82,9% (C8) e 70,4% (C9) vs 115,4% da C4. O 2º maior avg% (C6 120,4%) também é one-word sem highlight.
4. **Campeã é a edição mais limpa — verificado.** **0 efeitos embutidos nos crus**, scale **1,8 + blur 0,5**, só **2 SFX**, sem flicker full-dur, sem keyframes. C6/C7/C8/C9 empilham flicker full + adjust embutido/layer pesada + 5 SFX — sem virar distribuição.
5. **CTR/impressões não ordenam views — verificado.** C8 CTR 9,6% → 2.130 views; campeã 4,6% → 31.663. C9 22,2% sobre 27 impressões = ruído. 96,6% veio do feed.
6. **Duração longa mata retenção — verificado.** Export 22: 51s→51,8%, 44s→50,4%, 41s→47,7%; >100% só ≤32s. Mas 14s varia de 1.334 a 4.137 views: curta é higiene, não fórmula.

## O que a edição do 31k tem (tl533 "C4 Titanium Jaw", 14,67s) — fato lido

- 3 crus `raw.mp4`, scale 1,8, `background:{blur:0.5}` nos 3, **sem `concat.adjust`** (única completa sem adjust; C6/C7/C8 têm −20/+10/−20 em todos os crus; C9 tem Adjustment full blacks −62 + vignette 65), speed **1,13** no segmento final.
- Legenda: **57 clips de 1 palavra** (2 lanes alternadas), 0,032/900, stroke 0,005, offsetY 0,15, `word_looks` só `{motion pop 0,12}` — **sem spoken/keyword/said/upcoming**, sem `words[]`.
- Manchete-plate desde o frame 0: **"Jake manifested his Titanium Jaw"** (0,04/600) + 4 manchetes costuradas sem gap (total 5, offY −0,285).
- B-roll nomeado cedo: `metal-jaw` aos **1,067s** (sobre "titanium jaw manifested"), `tyson-in-hell`, `metal-jaw` de novo, `broll-joshua`.
- Transições: **zoom_transition ×5** (0,214s) + blur-dissolve ×2 + flash ×1; layers pontuais prism-shake + motion-blur. **Sem flicker full, sem keyframes** (nada de scale/volume animado).
- Áudio enxuto: `polozhenie guitar.mp3` **0,1585** + 2 SFX (swoosh 0,3208 aos 0,175s; boom speed 1,17 no fim).
- Payoff: fala "I manifested my getting my jaw broken" (11,3–13,0s) com **Heart `#e22a2a` estourando em 12,436s**; fecha colando no início (loop textual).

Prova de contraste: a C7 **reusa os mesmos crus da C4** (sourceStart 126,812/139,900) a partir de 6,563s — mas com legenda frase+highlight, adjust ×7, 17,7s — e fez **1.280 views** (irmã IP08).

## Fórmulas rivais

### Fórmula A — Loop limpo de 15s (execução)
12–16s · manchete-plate com o claim no frame 0 · legenda **uma palavra por vez 0,032/900 só pop** (sem highlight) · **sem `concat.adjust`, sem flicker, sem fx embutido nos crus** (1,8 + blur 0,5) · b-roll da palavra falada ≤1,5s · ≤2 SFX · zoom-transitions · payoff em 0–1s com fim colando no início (loop fechado).
- *Prediz:* avg% ≥110%, stayed ≥70%, **≥3 de 5 clips > 2× mediana (3.290 views) às 24h**.
- *Falsifica se:* ≤1 de 5 passar de 2× mediana (precedente: tSok 177,2% → 1.334 views).

### Fórmula B — Loteria entidade + paradoxo (tema)
Template neutro + título com nome famoso + afirmação contraintuitiva ("manifested breaking his own jaw", "would need a titanium cranium").
- *Prediz:* mediana intacta (~1.645), **≥1 de 5 > 10k**, pares do mesmo tema divergindo >5× (padrão 31.663 vs 1.280).
- *Falsifica se:* os de paradoxo tiverem mediana alta e consistente, sem outlier.

## Plano de teste (80/20)

1. **Próximos 6 clips, janela fixa de 24h:** 3 na Fórmula A (template C4 limpo) × 3 na Fórmula B (template neutro, título paradoxo). Mesmo tema quente nos dois braços.
2. Medir por clip: views, avg % viewed, stayed %, feed % (traffic source). Comparar contra a mediana antiga (1.645 / 80,7%).
3. **Decisão:** A vence se ganhar por **mediana**; B vence se ganhar só por **outlier**. CTR com denominador 27–387 e idade mista (~1h vs ~2 dias) foram descartados como critérios (YAGNI/Red Team).
4. Não lançar título duplicado na mesma janela (a de 31k faminto a irmã de 18s) e não replicar a C9 pesada (Adjustment full + slow-mo + impact×9) enquanto A não for testada — hipótese, pois a C9 tinha só ~1h de leitura.

## O que ficou de fora (e por quê)

- Julgar C6/C8/C9 com leitura de ~1–5h: idade mista invalida a comparação — reler às 24–48h.
- Otimizar CTR/título como alavanca principal: o gate medido é stay+loop no feed (96,6%); CTR explica a fatia de busca (1,8%).
- Atribuir o breakout à curva isolada: só existe curva do vencedor (sobrevivência/causalidade reversa são hipóteses — lane de riscos).

Métodos: Red Team vs Blue Team + Identify Risks (lente 1) · Hindsight/Pre-mortem + Stakeholder Round Table (lente 2). Conflito/sinergia central das duas: o editor otimiza CTR/título; o gate é stay+loop no feed — e copiar o título do 31k é copiar a variável errada (a irmã já fez isso: 1.280).
