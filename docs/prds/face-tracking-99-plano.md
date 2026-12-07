# Face tracking: de ~97 % para 99 %, onde está o erro e o plano

**Status:** proposta do revisor (só leitura: nada em `app/` foi alterado). Base: `docs/prds/face-tracking-prd.md`.
**Dados:** `david-benavidez/bruto/raw.mp4` (1920×1080, 23,976 fps, 1 484 s), `cortes/C01/_fontes/simple-plus-n.track.json` e `cortes/C01/simple-plus-n.mp4`.
**Medições:** scripts descartáveis no scratchpad da sessão (`m1_detect.py` … `m5_compare.py`), todos só leitura.
**Legenda:** **[V]** = medido nesta revisão. **[H]** = hipótese.

---

## 1. De onde vem o "97 %"

O código não tem métrica de acerto. Ele só tem `metricas.deteccao`, a fração de frames com `score ≥ min_score` (`track.py::metrics`), e a mesma conta por bloco em `blocos[].deteccao`. Os dois números que dão ~97 % são estes:

| Onde | Valor | O que realmente é |
|---|---|---|
| C01, bloco 173,43–177,20 s (`simple-plus-n.track.json`) | `deteccao 0.967` | 3 frames com a luva cobrindo o rosto (scores 0,41 / 0,50 / 0,45). O quadro ficou certo, porque o Hampel e a interpolação cobriram. **[V]** |
| Episódio inteiro, 2 fps, BlazeFace 640×360 (2 968 amostras) | **97,27 %** com score ≥ 0,5 | Dos 2,73 % que faltam, **2,4 pp são cartelas de anúncio da DraftKings (37–40 s, 630–665 s, 1 479–1 484 s), onde não há rosto nenhum**. Fora dos anúncios, a detecção é **99,90 %** (2 877/2 880): só 3 amostras ficam abaixo de 0,5 (1 067,5 s com a mão no rosto, 1 241,5 s com a mão na cabeça, 1 374 s de frente com óculos escuros). **[V]** |

**Conclusão:** `deteccao` mede o detector, não o enquadramento, e conta como erro os frames em que não existe rosto. Ele não serve como KPI dos 99 %.

### 1.1 Métrica proposta: enquadramento correto (EC)
Um frame conta como acerto quando:
1. o rosto-alvo de referência tem ≥ 90 % da caixa dentro da janela 9:16, **e**
2. o centro da caixa está a até ±J/4 do centro do quadro (J = 607,5 px na fonte), **e**
3. a pessoa é a certa (a identidade do bloco).

O denominador são os frames do clipe **com rosto**. Os frames sem rosto (cartela, B-roll da fonte) entram num contador à parte, `fallback_ok`, que é verdadeiro quando o quadro ficou parado na câmera ou no padrão.

- **Referência automática (todo render):** a caixa da união BlazeFace ∪ YuNet (§3, P4). É barata, mas é circular nos erros que os dois detectores compartilham.
- **Referência ouro (uma vez por fonte nova):** cerca de 300 frames rotulados à mão, com amostra estratificada: ±2 frames de cada corte, `score < 0,6`, |yaw| > 30°, oclusão, plano aberto e frames aleatórios. O rótulo sai de uma contact sheet com caixa e quadro desenhados (sim/não). Ela calibra a referência automática.
- **Contadores por causa** no `track.json`: `erro_corte`, `erro_identidade`, `erro_borda`, `sem_rosto_preenchido`, `falso_positivo`. Esses contadores dizem o que atacar.

**C01 hoje pela EC automática [V]:** caixa inteira na janela em **99,85 %** (653/654), nariz no terço central em 99,69 %, centro da caixa em ±J/4 em 99,85 %. Os frames que reprovam:
- 173,429 s: frame de corte (ver P1);
- 201,670 s: primeiro frame do trecho 4 (costura entre trechos; a caixa ficou dentro);
- 174,81–174,93 s: luva sobre o rosto, mas o quadro está correto.

Em resumo: **o C01 já passa de 99 % por frame.** Para levar o resto do catálogo a 99 %, o caminho está nos casos que o C01 não tem: cortes, plano aberto e falsos positivos.

---

## 2. Evidência por modo de falha

| Modo de falha | Medido | Peso real |
|---|---|---|
| **Frame errado no corte** | No `simple-plus-n.mp4`, logo depois da troca Zach→David (173,42 s na fonte, cerca de 7,83–7,87 s no clipe), **1 frame da fonte (2 frames de saída a 30 fps) mostra o David com o `cx` do Zach (1 135)**. Ele aparece deslocado e cortado e só no frame seguinte é recentralizado. Visto no frame extraído do MP4. O outro corte (204,25 s) e as duas costuras saíram limpos. **[V]** | Acontece em qualquer clipe com troca de plano: em média 1 frame por corte e com 50 % de chance. É o erro **mais visível** (pisca). |
| Chaves com `t` voltando no tempo | `chaves` tem `[11.6548, …]` seguido de `[11.63, …]` e `[27.1129, …]` seguido de `[27.095, …]`. O `detect_segment` devolve frames com t > s1 (seg2 termina em 177,2248 com s1 = 177,2; seg4 em 204,5479 com s1 = 204,53): **197 frames contra 195,4 nominais**. Os tempos são `s0 + k/fps` nominais, não o PTS real. **[V]** | `track_expr` descarta os pares invertidos e por isso funcionou. Mas o tempo da detecção e o tempo do crop (`concat` de durações reais × `tl.offsets` nominais) podem divergir em 1–2 frames por costura. **[H: causa provável do frame errado no corte]** |
| **Plano aberto (2 pessoas)** | 5,3 % do episódio (157 amostras, 13 trechos de 2 a 14,5 s: 964 s, 1 165 s, 476 s, 803 s…). Rostos em x ≈ 300–340 e ≈ 1 520–1 600: a distância (~1 220 px) é **o dobro da janela**. A política atual (`multirosto: camera`) cai no `default_cx` 960 **e mostra o cinturão, sem ninguém**. **[V]** | É o maior bloco de erro do episódio. Pesa em qualquer clipe que pegue um plano aberto; o C01 não pega. |
| Oclusão (mão, luva) | Por frame a 24 fps nas janelas difíceis, BlazeFace ≥ 0,5: luva 13/16, mão no rosto 58/61, mão na cabeça 59/61. **YuNet ≥ 0,6: 16/16, 61/61, 61/61.** **[V]** | São buracos curtos que hoje viram interpolação de ≤ 0,5 s: o quadro sai certo, mas com "chute". Viram erro quando a oclusão dura mais de 0,5 s (passa a segurar o vizinho). |
| Óculos escuros (David) | De frente com óculos, 1 372,5–1 375,5 s: BlazeFace 71/73, **YuNet 73/73**. No C01 (3/4 com óculos) o score mediano é 0,82 e o mínimo fora da luva é 0,67. **[V]** | Pequeno. Os óculos **não** são a causa dos 3 %. |
| Perfil e virada de cabeça | Na amostra do episódio, \|yaw\| > 0,6 (proxy: nariz − meio dos olhos / distância dos olhos) em 11,9 % das amostras, quase todas em plano aberto, e **todas detectadas**. No C01 a mediana de \|yaw\| é 0,37 (David em 3/4). O nariz fica **42 px** (mediana; p95 54) fora do centro da caixa: com alvo = nariz, o rosto fica sempre ~7 % da janela fora do centro. Na virada de 188,77 s o nariz salta 79 px num frame (a caixa salta 66) e o preset `agil` (σ 0,08 s) segue o salto. **[V]** | Não é falta de detecção. É **escolha de alvo**, e é provavelmente o que o usuário sente como "ângulo errado". |
| Microfone | Nenhuma falha atribuível ao microfone no C01 nem nas janelas medidas. **[V]** | Desprezível nesta fonte. |
| Rosto na borda | `borda` em 0,2 % das amostras, só em plano aberto. **[V]** | Desprezível; o clamp já resolve. |
| **Falso positivo** | No logo da DraftKings, BlazeFace dá score **0,51 a 0,98** (10 amostras ≥ 0,5 nas cartelas) e 0,41 no cinturão. **[V]** | Hoje é raro (o `trim_ad_edges` tira o anúncio do clipe), mas se uma cartela entrar o quadro **persegue a coroa**. |
| Bug de métrica | `vel_max_px_fonte 272.61` no C01 é o **degrau do corte Zach→David** (1 135→863). O filtro `v < janela/2` (303 px) não o exclui. **[V]** | Mascara o jitter real e engana quem lê o `track.json`. |

Alternativas testadas e **descartadas [V]**:
- **Re-detecção BlazeFace em crop ampliado** (2,2× o rosto, 256 px): **pior** (luva 11/16, mão no rosto 26/61). O modelo full-range é feito para rosto pequeno; o short-range não foi testado **[H]**.
- **FaceLandmarker como detector:** **pior** sob oclusão (28/61 com a mão) e em plano aberto (22/58). Serve para pose e boca, não para cobertura.
- **Custo por frame** (640×360, CPU): BlazeFace 8,7 ms, YuNet 17,5 ms, FaceLandmarker 15,3 ms, crop 12 ms.
- **Calibração YuNet × BlazeFace** (303 frames do C01): o nariz da YuNet fica −11 px (mediana) do da BlazeFace, com p95 de |Δ| = 32 px; o centro da caixa fica +45 px. **Trocar de detector sem calibrar cria degrau.**

---

## 3. Plano ranqueado por impacto ÷ esforço

| # | Mudança | Impacto | Esforço | Risco |
|---|---|---|---|---|
| **P1** | **Alinhamento de frame no corte e na costura.** (a) Tempos da detecção pelo PTS real: `showinfo` ou contagem real de frames por trecho; descartar frames com t ≥ s1. (b) Offsets dos blocos pela duração real que o `concat` usa, não `tl.offsets` nominal. (c) Degrau em `t_corte − 0,5/fps` (meio do intervalo entre frames), não no tempo exato do frame arredondado a 4 casas. (d) `chaves` estritamente não decrescentes (assert). | Alto: elimina o pisca em **todo** corte | **P** | Baixo. Mexe só no tempo das chaves. |
| **P2** | **Métrica EC e contadores por causa** (§1.1) no `track.json` e no `clippia track`. Corrigir `vel_max` (excluir os índices de degrau de bloco, não usar limiar de px). Contact sheet em ±2 frames de cada corte. | Alto: sem isso, "99 %" não é verificável | **P** | Nenhum. |
| **P3** | **Plano aberto: seguir alguém em vez do centro vazio.** Ordem: (1) bloco `WIDE` (já classificado por `swarm/agentes/speakers.py` / `camera.classify`): escolher o rosto do **falante ativo**, medido pela abertura da boca no FaceLandmarker (variância de lábios em janela de 0,5 s) com histerese de 1 s. Corte seco na troca, nunca deslize entre as pessoas. (2) Sem sinal de boca: **o convidado** (identidade da campanha). (3) Opção de receita `multirosto: "split"`: os dois rostos empilhados. | **Muito alto** em clipes com plano aberto (5 % do episódio) | **M** | Médio: trocas de alvo podem parecer ping-pong. Mitigar com histerese, bloco mínimo de 1,5 s e AVISO. |
| **P4** | **YuNet como 2º detector em cascata** pela porta `FaceDetector` (`"detector": "blaze+yunet"` em `track.DETECTORS`). Roda só nos frames em que a BlazeFace dá vazio ou score < 0,5. O deslocamento é **calibrado por bloco** (mediana de Δnariz nos frames em que os dois detectam) antes de misturar. Modelo de 232 KB versionado em `vision/models/` (licença MIT do opencv_zoo, a conferir). Campo `fonte_det` por frame no cache. | Médio: fecha as oclusões e os óculos (100 % nas 7 janelas difíceis) | **P–M** | Baixo. Exige cache novo (a chave já inclui o `detector`). |
| **P5** | **Filtro de falso positivo:** rejeitar uma caixa com largura fora de 0,5–2× a mediana do bloco, ou que não persiste por 3+ frames com a mesma posição (±0,15·J). Bloco com câmera `AD` não é rastreado. | Médio (segurança: hoje persegue logo com score 0,98) | **P** | Baixo. |
| **P6** | **Alvo "cabeça" em vez de nariz puro:** `alvo: "cabeca"` = centro da caixa + k·yaw (ou o ponto médio entre olhos e nariz), que tira os ~42 px de viés em 3/4 e o salto de 79 px na virada. Validar com o **ouro de EC**, não com "erro até o nariz" (o PRD §3.1 mediu contra o nariz, o que é circular). A/B com o usuário: `agil`-nariz × `agil`-cabeça. | Médio: é o "ângulo" que o usuário vê | **P** | Médio: é preferência estética. Decisão do usuário. |
| P7 | `min_score` 0,5 → 0,4 **só** com consistência temporal (|Δx| ≤ 0,15·J do vizinho válido). No C01, os 3 frames entre 0,4 e 0,5 eram rosto real. | Baixo (P4 já cobre) | P | Abre a porta a falso positivo se vier sem o P5. |
| — | **Não fazer:** re-detecção em crop ampliado (medido pior); FaceLandmarker como detector (pior); Kalman, One-Euro ou "tracking bidirecional" (o Gauss offline de fase zero já é bidirecional e sem atraso, e os buracos de ≤ 0,5 s já são interpolados dos dois lados); fallback pelo centro do corpo ou ombros (sem caso medido em que o rosto some e o corpo fica: as oclusões são curtas e a YuNet as cobre). | — | — | — |

**Ordem recomendada:** P2 → P1 → P4 → P5 → P3 → P6.

O P2 vem primeiro para medir. O P1 e o P4 são baratos e corrigem os erros já vistos. O P3 é o maior ganho fora do C01, mas é o mais caro e precisa de decisão do usuário. O P6 também depende do usuário.

---

## 4. Critérios de aceite

1. **Métrica (P2):** `clippia track` grava `metricas.ec` (EC automática), `ec_por_causa` e uma contact sheet dos cortes. Existe um teste unitário de `metrics` em que o degrau de bloco **não** entra em `vel_max`.
2. **Corte (P1):**
   - teste sintético com vídeo `lavfi`, um corte conhecido e 2 trechos com costura: **0 frames** com o `cx` do bloco errado no MP4 renderizado;
   - no C01, os frames de saída 7,80–7,95 s mostram o David centrado desde o 1º frame;
   - `chaves` são monotônicas (assert em `compute_keys`).
3. **Cobertura (P4):** no C01, `deteccao` = 1,000 em todos os blocos. Nas janelas 174,6–175,2 / 1 066,5–1 069 / 1 240,5–1 243 / 1 372,5–1 375,5 s, a cobertura é 100 %. Fora dos frames de fallback, a trajetória fica idêntica à de hoje (diferença máx. ≤ 1 px). O custo total de `track` sobe ≤ 10 %.
4. **Falso positivo (P5):** numa cartela de anúncio (630–632 s) o quadro fica no `default_cx`/câmera, com `origem ≠ rosto`.
5. **Plano aberto (P3):** num clipe de teste em 964–978 s, o quadro mostra **um rosto inteiro em ≥ 99 % dos frames** (hoje ≈ 0 %), sem trocar de pessoa em menos de 1,5 s.
6. **Meta global:** **EC ≥ 99 %** em 3 clipes da campanha que incluam pelo menos 1 corte de plano, 1 oclusão e 1 plano aberto, conferida contra o **ouro de ~300 frames** (a discordância entre a EC automática e o ouro deve ficar ≤ 1 pp). `clippia test` verde. `track=None` não muda nenhum filtro.
7. **Decisão do usuário:** A/B no celular para o P3 (falante ativo × convidado × split) e para o P6 (nariz × cabeça).

## 5. Riscos e pendências
- A causa exata do frame errado no corte é **[H]**: tempos nominais × PTS real no `concat`. O teste sintético do P1 confirma ou derruba antes de mexer no render.
- A YuNet exige um modelo novo no repositório e um download único. É o mesmo regime do `.tflite` da BlazeFace. Conferir a licença antes de versionar.
- O "falante ativo" por boca não foi medido nesta fonte (planos abertos são de longe: a boca tem ~20 px a 640×360). Talvez exija detectar em 1 280×720 só nesses blocos.
- O scan a 2 fps tem resolução de ±0,5 s nas fronteiras de plano. Os números por frame vieram das janelas a 24 fps.
