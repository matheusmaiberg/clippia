# Preferências — estilos desacoplados

> **Único lugar dos valores de gosto.** Técnica mora nos outros `references/`; aqui, O QUE mostrar. Ajuste pedido = atualizar aqui na mesma tarefa + linha em `docs/clipper/historico-preferencias-concat.md`. Fontes maiores em conflito: `docs/clipper/estilo-edicao.md`, `retencao-brainrot.md`, `docs/planejamento/03_estilo/` (CONTEXT, titulos, guia-de-estilo).

## Como usar

1. Antes de legenda/título/efeito: ler este arquivo, aplicar o perfil ativo, dizer qual usou no relatório.
2. Default: **`matheus-brainrot`**. Outro perfil só sob pedido (“estilo X”, “sem highlight”, “split/B-roll embaixo” → `podcast-split`).

## Perfil ativo: `matheus-brainrot` (default)

Densidade sem respiro: cada segundo entrega fala/imagem/texto novo. Padrões: guacamole, aposentadoria, Titanium Jaw (14,67s picotados, B-roll nos beats, boom início/fim).

### Legendas (aprovado C7)

| Campo | Valor |
|---|---|
| `fontSize` | **0,026** |
| `tracking` | **0** |
| `offsetY` | **0,10** (0,34 cobria UI do Shorts) |
| `strokeWidth` | 0,004 |
| Peso/caixa | 800–900, `textCase:"upper"`, `shadow:true` |
| Falada / keyword | amarelo `#ffd60a` 900 pop 0,12s / vermelho `#ff2a2a` 900 |
| Já dita / a vir | opacidade 0,55 / 0,92 |
| Bloco / lane | 1–3 palavras, keyword abre bloco novo (frase cortada fecha com reticências); lane muda quando os cortes já carregam o áudio |

> Conflito resolvido: doc antiga “tudo branca” perde para a C7 — falada amarela + keyword vermelha é o valor vigente.

### Títulos / manchetes

- Caixa branca sólida no topo, texto preto (não branco gigante sem placa).
- 5 manchetes em sequência, cada uma abre pergunta que a próxima responde; 1–2 palavras em **amarelo**, resto preto.
- Manchete 3–6 pode virar comentário do Editor (`Editor: …`, prefixo vermelho): ≤12 palavras, inglês falado, sem hashtag/CTA.
- 6ª = frase final grande nos últimos ~3s, sem amarelo (ou só o fecho) — compartilhável, não CTA.
- Nunca sobre a punchline falada (conferir na fase 4).

### Enquadramento / ritmo / áudio

- Crus: **scale 1,8 centralizado** (C1–C6 sem efeito/grade contínua). Reenquadra **1,9–2,13** só se o rosto sair do centro. Nunca `clip_frame fill` nem scale inventado.
- Cortes apertados (jump cuts); fim seco para o loop colar.
- Música baixa sob a fala, fade-out no fim; SFX só nos beats (1 por pico).
- B-roll curto no beat falado (nome citado = imagem daquele nome; nunca oponente errado).
- Logo DC visível o clipe todo; crédito de transmissão na tela quando a imagem já traz — não apagar.
- Coração de like (C7): `heart` fill `#e22a2a`, últimos ~0,94s, scale 0,134, offsetX 0,397 / offsetY −0,023, entrada `zoom-in` 0,353s.
- Look escurecido: `concat.adjust` Saturation −20, Blacks −20, Contrast +10 embutido **só no original** (nunca no B-roll — B-roll vivo é a quebra visual).

### Evitar

Hook parado entregando o payoff no frame 0; janela longa do swarm sem aperto; manchete inteira colorida; pedir share/like **no vídeo** (CTA só no comentário).

## Perfil: `podcast-split` (podcast dividido)

Quando: “podcast dividido/split”, “B-roll embaixo” ou réplica Double Coverage (DC 002, C13+). Fora isso, brainrot vence.

### Layout 50/50 (1080×1920)

- Crus em cima (y0 h960), B-roll embaixo (y960 h960), tela cheia dos dois lados, zero barra preta/gap.
- **Uma lane só de B-roll**, contígua (consolidar strays — `armadilhas.md`).
- B-roll troca a cada **1,0–2,2s** no substantivo/ação falada; **arquivo distinto por slot** (reuso só com janela diversa; slot sem cobertura fecha com mesmo universo, nunca pessoa errada no nome).
- B-roll em **tela cheia no meio da frase** no substantivo (ex.: jaw em “my jaw broke”) é recurso aprovado. Reação do host no meio (1,0–1,5s) só se couber na metade inferior sem barra/corpo cortado.

### Enquadramento

- Crus topo: scale **1,8**, `offsetY` **−0,23**. Plano aberto com rosto na borda: scale **2,4**, `offsetX` **+0,64**, `offsetY` **−0,13** (conferir por frame do MP4, nunca preview).
- B-roll vertical: `crop{top:0.15,bottom:0.35,left:0,right:0}` + scale 1 + `offsetY` **0,25**. Horizontal: mesmo crop + `scale = aspectoCrop/1,125` (720×900 → crop 720×450=1,6 → **1,422**). Máscara não (anda com o transform — `armadilhas.md`).

### Legendas (junção central y=960) — desvio consciente do brainrot

| Campo | Valor |
|---|---|
| Fonte | **Montserrat Black 900** (`fontFamily:"Montserrat"`, `fontWeight:900`) |
| `fontSize` / `offsetY` | **0,03** / **0** (junção 540,960) |
| Preenchimento | **branco puro `#FFFFFF`** em falada/keyword/já-dita/a-vir; já dita 0,55 / a vir 0,92 |
| `strokeWidth` / sombra | preto fino **0,0035** / `shadow:true` leve |
| Movimento / bloco | pop 0,12s / 1–3 palavras |

> Fontes conferidas 22/12/2026: Montserrat-Alt1 Black instalada; Rubik só Regular/Bold; **Poppins e Druk/Monument ausentes** (família ausente = fallback silencioso — instalar antes; testar 1 bloco e reler `font_family` antes do lote, `legendas.md`).

### Logo DC (canto superior direito)

- **240px** de largura, margens direita 36px / topo 64px. Gerar overlay 1080×1920 transparente do `logo-alpha.png`: crop bbox → resize LANCZOS 240px → colar em (1080−240−36, 64) → salvar em `media/` do projeto com nome novo; importar, trocar o clipe, `removeMedia` na antiga e apagar o arquivo antigo.

### Cortes / efeitos / áudio

- Frame 0 na 1ª sílaba; pausas >0,15s removidas (`armadilhas.md` §Ripple); fim ~0,10s após a última palavra, **sem fade-out**. `speed` 1,15 nos crus quando pedido o ritmo da referência (C13).
- Push-in lento por frase (não por palavra): rampa contínua de `scale` nos crus (+8–10%/frase, keyframes casados). **Rejeitados:** `zoom-pulse`, `zoom-blur` animado. Zoom só nos crus, nunca no B-roll.
- Grade discreta (teste C13, conferir por frame antes de virar padrão): `concat.adjust` {saturation −10, sharpen 30} + `concat.film-grain` {amount 8} **só nos crus**.
- Bright sutil na 1ª frase: `concat.bright` {gain:2} só nos crus da abertura (gain 3 deixou pico em −0,5 dB).
- Voz: **só `concat.loudness` {target:-14}** nos crus (sem `enhance-voice`). Música: cama ≈ **−28 LUFS**, do começo da faixa — método em `musica.md`.
- **Gate MP4 final: LUFS ≈ −14 E TP ≤ −1 dBTP** (medir no MP4; TP passou = dip no pico/música + reexporte). Conferir os primeiros 0,5s (buraco de offset).

### Evitar

Barras pretas / 2 lanes de B-roll / gaps; logo grande ou central; legenda longe da junção; música sem medir loudnorm ou sem aparar; fade-out no fim.

## Novo perfil

Nova seção no mesmo formato (nome, quando usar, legendas, títulos, ritmo, áudio/B-roll, evitar) + linha do “Como usar” dizendo quando vence. Não edite o brainrot para acomodar outro estilo. Template mínimo: `## Perfil: <nome>` + tabela `fontSize/tracking/offsetY/falada-keyword/bloco` + seções Títulos/Ritmo/Áudio/Evitar.
