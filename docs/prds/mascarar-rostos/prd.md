# PRD — Mascarar rostos: o que dá pra fazer e se a estratégia está certa

**Status:** proposta para decisão (2026-12-15). Nenhuma implementação aprovada além do experimento barato descrito na Fase 1.

## 1. Problema — "mascarar" são duas coisas diferentes

1. **Privacidade (blur)**: esconder o rosto de alguém que aparece no vídeo — terceiros em B-roll baixado, menores, pessoas sem autorização.
2. **Oclusão estética**: a legenda (ou texto) passa **atrás** da pessoa — a silhueta cobre parte do texto, criando profundidade. O pedido concreto em discussão: ~5% da legenda atrás do personagem.

Confundir as duas leva à estratégia errada: a técnica, o custo e o risco são completamente diferentes.

## 2. Estado atual verificado [V]

- Detector de rosto MediaPipe BlazeFace (Tasks API, modelo local versionado `models/blaze_face_full_range.tflite`, CPU, sem rede) em `factories/vision/`.
- O track persistido (`<rn>.track.json`) guarda só **[t, cx]** (177 chaves num clipe de 27 s) — **sem cy, sem largura/altura da caixa**. O detector enxerga a caixa; o pipeline descarta o resto.
- **Não há segmentação de pessoa** no projeto: selfie-segmentation exigiria modelo novo (`selfie_segmenter.tflite` via Tasks `ImageSegmenter` — a API legada `mp.solutions` sumiu no mediapipe 1.3). Nada de rembg/matting hoje.
- O grafo (ffmpeg) já sabe: crop que segue `cx` por expressões, camadas com `overlay`, legenda ASS aplicada no fim. `cameras.json` (caixas fixas por janela) existe no fluxo, mas **esta campanha (guillaume) não tem um**.
- `face_anchor` v1 (legenda ao lado do rosto via `cx` + Y fixo da receita) já está implementado e desligado por padrão — é o gancho natural para a oclusão.

## 3. Alternativas

### A. Blur dinâmico guiado pelo detector (privacidade)
Estender o detector para persistir a caixa completa `[t, x, y, w, h]` por rosto e gerar blur por expressão no grafo (crop+boxblur+overlay seguindo a caixa).
- ✅ Segue o rosto em movimento; ✅ reusa o detector atual.
- ❌ Exige retrack de tudo (formato novo de chave); ❌ blur com lag vaza a borda do rosto (identificável em frame parado); ❌ custo de grafo por rosto mascarado.

### B. Blur/tarja estática via `cameras.json`
Caixas fixas por janela de câmera, blur ou tarja preta onde a janela manda.
- ✅ Zero ML novo; serve para mesa fixa de podcast.
- ❌ Quebra com qualquer movimento de cabeça; tarja é feia e grita "conteúdo censurado".

### C. Oclusão real por segmentação (estética — texto atrás da pessoa)
Passada offline de selfie-segmentation por frame → vídeo de máscara → compõe fundo + legenda + pessoa mascarada por cima.
- ✅ Efeito fiel (cabelo, ombro, mão); **a percentagem atrás é natural** — o texto é coberto onde a silhueta está.
- ❌ Modelo novo para versionar/baixar; ❌ custo de CPU por frame (minutos por clipe em 1080p); ❌ flicker temporal nas bordas; ❌ o microfone/braço do mic **não** é "pessoa" — o texto cobriria o mic ou vazaria por ele, decisão estética a tomar; ❌ pipeline nova (faults, cache de máscaras) para um enfeite.

### D. Oclusão fake por fatia do próprio frame (estética — caminho barato)
Depois da legenda, o grafo sobrepõe um recorte do **mesmo frame** (região do rosto/ombro, via `cx` do track + caixa fixa da receita) por cima da borda da legenda. Knob `overlap_px`/`overlap_frac` controla quanto do texto "some" atrás da fatia (5% de uma legenda de ~600 px ≈ 30 px).
- ✅ Zero ML novo, zero passada extra — é só grafo; ✅ alinhamento perfeito (mesmo frame); ✅ desligável por receita.
- ❌ Aresta reta da fatia (a silhueta é retangular, não orgânica) — em 5% de sobreposição quase não se nota; em 30%+ vira gambiarra visível. Alternativa de acabamento: feather na borda da fatia (alfa com blur leve) — ainda fake, mas suaviza.

### E. Não mascarar
Cortar o trecho, trocar o B-roll, ou não usar o material com terceiros identificáveis.
- ✅ Zero risco técnico/jurídico novo; muitas vezes é a resposta certa (a regra de ouro do pré-voo: cortar é mais barato que tratar).

## 4. Estratégia recomendada (faseada)

| Fase | O quê | Quando |
|---|---|---|
| **1 — experimento** | **D** atrás de knob (`captions.face_anchor.occlude_overlap_px`, default 0 = desligado), só com `face_anchor` ligado. Validar no olho em 1 clipe. | Agora, se o efeito agradar |
| **2 — privacidade sob demanda** | **A** (estender o track para caixa completa) **só se** aparecer caso real de blur (B-roll com terceiros/menores). Antes disso, **E** (cortar/trocar trecho) resolve sem código. | Sob demanda concreta |
| **3 — oclusão fiel** | **C** só se o D provar valor e a aresta reta incomodar. Exige modelo novo versionado + passada de máscara com cache. | Raro; não antecipar |

**O que NÃO fazer:** mascarar (blur/tarja) o rosto do convidado ou do host nos clipes de campanha. Conflita com a regra das campanhas ("o convidado em todo clipe", on camera) e destrói o valor do ativo — nesse caso a estratégia certa é não publicar o trecho, não mascarar a pessoa.

### Por que o D para os 5% (e não o C direto)

O pedido é sutil (5%): a diferença entre aresta reta e silhueta orgânica quase não aparece em 30 px. O C custa modelo novo + passada de segmentação + cache + QA de flicker para entregar o mesmo percebido. Se um dia o efeito virar assinatura (texto grande atrás do corpo inteiro, estilo capas de revista), aí o C se paga.

## 5. Requisitos (se a Fase 1 for aprovada)

- RF1: knob na receita (`face_anchor.occlude_overlap_px`, default 0) — sem knob, grafo byte-idêntico ao atual.
- RF2: a fatia usa o **mesmo frame** já composto (crop da janela final na caixa do rosto estimada por `cx` + tamanho fixo da receita), nunca uma segunda decodificação da fonte.
- RF3: a fatia só existe quando há track com rosto naquele instante (`face_anchor` já cai no fallback sem track).
- RF4: golden/teste de grafo cobrindo o ramo com fatia (inputs novos só com o knob ligado).
- Gate visual: frame em 3 instantes (rosto parado, virando, mão na frente) conferido antes de ligar em receita de campanha.

## 6. Riscos

- **Fatia fake com aresta visível** em sobreposições maiores — mitigação: teto no knob (ex.: 15% da largura do grupo) e feather opcional.
- **Blur vazando identidade** (Fase 2): lag do track em movimento rápido expõe testa/queixo — blur precisa de margem (caixa expandida) e QA em frame parado.
- **Microfone**: em qualquer oclusão, o braço do mic fica "atrás" do texto na fatia fake e "na frente ou atrás" conforme a máscara na real — decidir por receita, não por código.
- **Custo invisível**: o C (segmentação) parece "só mais um filtro", mas é uma passada nova com cache próprio — orçar antes de aprovar.

## 7. Decisões pendentes do usuário

1. Fase 1 (D, fatia fake a 5%) entra como experimento na `janela-elegante`, ou fica no papel?
2. Existe caso real hoje pedindo blur (B-roll com terceiros/menores)? Se não, a Fase 2 não se justifica.
3. Oclusão real (C) é ambição de assinatura visual ou o fake basta?
