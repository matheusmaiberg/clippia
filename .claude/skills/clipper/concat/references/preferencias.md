# Preferências — estilos desacoplados

> **Único lugar dos valores de gosto.** Técnica mora nos outros `references/`; aqui, O QUE mostrar. Ajuste pedido = atualizar aqui na mesma tarefa + linha em `docs/clipper/historico-preferencias-concat.md`. Fontes maiores em conflito: `docs/clipper/estilo-edicao.md`, `retencao-brainrot.md`, `docs/planejamento/03_estilo/` (CONTEXT, titulos, guia-de-estilo).

## Como usar

1. Antes de legenda/título/efeito: ler este arquivo, aplicar o perfil ativo, dizer qual usou no relatório.
2. Default: **`matheus-brainrot`**. Outro perfil só sob pedido (“estilo X”, “sem highlight”, “split/B-roll embaixo” → `podcast-split`; “minimalist”, “editorial”, “minimalista”, “estilo Sahil Bloom/Open Residency” → `minimalist-podcast-editorial`).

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
| **Variante rolling vertical (confirmada)** | **grupos de 3 em coluna vertical ao lado da face** (sem rolagem: grupo some, vem o próximo), palavra falada **maior com pop**, leitura com **sombra em volta (nunca contorno pesado)** — técnica em `legendas.md` §Variante confirmada; valores de fonte/cor do perfil acima continuam |
| ↳ **Fonte/espaçamento da variante (C1 GaryVee Lutnick 001, 24/12/2026)** | **Baloo 2 ExtraBold** (`fontFamily:"Baloo 2 ExtraBold"`, peso **800** — usar o nome exato da instância pesada; `"Baloo 2"`+800 renderiza fino porque a variável não instancia o peso no renderer), `fontSize` **0,032** (acima do 0,026 geral), coluna apertada topo/meio/base **−0,30/−0,245/−0,19** (espaçamento **0,055**; antes 0,07 — grupo secundário −0,425/−0,37/−0,315), **sombra em volta com `strokeWidth` 0** (nunca contorno); falada branca maior (scale 1,35) + pop 0,12s mantidas; **caixa minúscula em todas as palavras** (`textCase:"lower"` + conteúdo já minúsculo — a caixa-alta deixava a letra quadrada e escondia o desenho redondo do Baloo; em minúscula os bowls redondos aparecem, confirmado em frame do MP4 em 24/12/2026) |

> Conflito resolvido: doc antiga “tudo branca” perde para a C7 — falada amarela + keyword vermelha é o valor vigente.

### Títulos / manchetes

- Caixa branca sólida no topo, texto preto (não branco gigante sem placa).
- 5 manchetes em sequência, cada uma abre pergunta que a próxima responde; 1–2 palavras em **amarelo**, resto preto.
- Manchete 3–6 pode virar comentário do Editor (`Editor: …`, prefixo vermelho): ≤12 palavras, inglês falado, sem hashtag/CTA.
- 6ª = frase final grande nos últimos ~3s, sem amarelo (ou só o fecho) — compartilhável, não CTA.
- Nunca sobre a punchline falada (conferir nas fases 7 e 9).

### Enquadramento / ritmo / áudio

- Crus: **scale 1,8 centralizado** (C1–C6 sem efeito/grade contínua). Reenquadra **1,9–2,13** só se o rosto sair do centro. Nunca `clip_frame fill` nem scale inventado.
- Cortes apertados (jump cuts); fim seco para o loop colar.
- Música baixa sob a fala, fade-out no fim; SFX só nos beats (1 por pico).
- B-roll curto no beat falado (nome citado = imagem daquele nome; nunca oponente errado).
- **B-roll de abertura (regra geral — ver `SKILL.md`):** pelo menos **1 inserção nos primeiros 0–4s** do clipe final, dentro de uma das **3 primeiras frases** faladas. Vale p/ o **brainrot** e o **podcast-split** (não p/ o `minimalist-podcast-editorial`, sem B-roll). Slot de abertura até **3s**; demais slots ≤2s e ≥15s entre si. Sem janela limpa na folha, declarar a ausência — nunca forçar B-roll ruim.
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
- **Quebra tela-cheia obrigatória:** entre **5s e 10s do clipe final**, ≥1 b-roll em tela cheia de **≥3s** ilustrando o falado na janela (ex.: falou de dinheiro → b-roll de dinheiro; não precisa ser a pessoa/evento citado) — sai do split 50/50, o cru some (o áudio continua) e volta ao normal até o fim. Fora essa quebra, o b-roll segue embaixo, nos slots curtos acima. Durante a quebra o cru está oculto: sem efeito de câmera naquele trecho (fase 5).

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

### Coração de like (engajamento)

- Mesmo elemento do brainrot: `heart` fill `#e22a2a`, últimos ~0,94s, scale 0,134, offsetX 0,397 / offsetY −0,023, entrada `zoom-in` 0,353s. No split, conferir por frame do MP4 (fase 9) colisão com a legenda da junção e com o b-roll inferior; colidiu, ajustar `offsetY` mantendo tamanho/timing antes de virar padrão.

### Cortes / efeitos / áudio

- Frame 0 na 1ª sílaba; pausas >0,15s removidas (`armadilhas.md` §Ripple); fim ~0,10s após a última palavra, **sem fade-out**. `speed` 1,15 nos crus quando pedido o ritmo da referência (C13).
- Push-in lento por frase (não por palavra): rampa contínua de `scale` nos crus (+8–10%/frase, keyframes casados). **Rejeitados:** `zoom-pulse`, `zoom-blur` animado. Zoom só nos crus, nunca no B-roll. “Sob b-roll” = cru oculto (quebra tela-cheia 5–10s): sem câmera ali; no split 50/50 o cru do topo está visível e pode receber push-in.
- Grade discreta (teste C13, conferir por frame antes de virar padrão): `concat.adjust` {saturation −10, sharpen 30} + `concat.film-grain` {amount 8} **só nos crus**.
- Bright sutil na 1ª frase: `concat.bright` {gain:2} só nos crus da abertura (gain 3 deixou pico em −0,5 dB).
- Voz: **só `concat.loudness` {target:-14}** nos crus (sem `enhance-voice`). Música: cama ≈ **−28 LUFS**, do começo da faixa — método em `musica.md`.
- **Gate MP4 final: LUFS ≈ −14 E TP ≤ −1 dBTP** (medir no MP4; TP passou = dip no pico/música + reexporte). Conferir os primeiros 0,5s (buraco de offset).

### Evitar

Barras pretas / 2 lanes de B-roll / gaps; logo grande ou central; legenda longe da junção; música sem medir loudnorm ou sem aparar; fade-out no fim; sem a quebra tela-cheia ≥3s entre 5–10s.

## Perfil: `minimalist-podcast-editorial`

Quando: pedido explícito de “minimalist”, “editorial”, “minimalista” ou “estilo Sahil Bloom/Open Residency”; canais de negócio/autoridade; fala contínua do convidado como único motor de retenção. Raio-X da referência: “Open Residency – Sahil Bloom” (Short ~33s). Fora esse pedido, brainrot vence.

### Legendas

| Campo | Valor |
|---|---|
| Fonte / peso | sans-serif limpa (Montserrat/Inter se disponível), peso **500–600** |
| `fontSize` / `tracking` / `offsetY` | **0,03** / **0** / **0,24** (zona inferior, sobre o degradê) |
| Falada / keyword | **branca `#FFFFFF` nas duas** — fora do hook, palavra falada **não** ganha cor extra |
| Caixa / stroke / sombra | **sem caixa de fundo**, sem stroke pesado (`strokeWidth` 0); só sombra suave p/ legibilidade (`shadow:true` leve) |
| `textCase` | frase normal (**não tudo maiúsculo**) |
| Bloco / entrada | **2–4 palavras** sincronizadas à fala; entrada rápida (fade/cut por palavra, pop curto ~0,08s) |
| Já dita / a vir | opacidade 0,55 / 0,92 |

### Destaque do hook (regra de ouro do perfil)

- **Uma única** quebra visual nos primeiros **2–3s**: 1–2 palavras-chave da frase de efeito (na referência, “8 hours”) em **vermelho vibrante `#E50914`**, fonte maior, **bold itálico**, em linha própria logo abaixo/acima da legenda branca (via `wordLooks`/camada de texto separada, conforme `references/legendas.md`).
- Fora do hook, **nenhuma** palavra falada ganha cor extra — a legenda fica toda branca.

### Lower thirds

- Barra vertical vermelha fina à esquerda do falante + texto em 2 linhas: linha 1 = nome em caixa alta; linha 2 = subtítulo menor (cargo ou “Full Conversation on YouTube”).
- Entrada nos **0–3s** com fade ~0,2s; o CTA pode voltar nos últimos ~4s.
- Lane de elementos reutilizável entre vídeos — só troca o texto do gancho/nome.

### Visual

- **9:16**, falante centralizado em plano médio-curto (peito para cima, mic visível), **scale 1,8 centralizado** (regra geral da skill).
- Grading **moody no cru**: alto contraste, fundo dessaturado, sombra/vinheta pesada na metade inferior. **Sem zoom brusco/pulse.**
- **Gradiente inferior:** overlay PNG transparente 1080×1920 com degradê preto na metade inferior (0% → ~85% de opacidade), em lane acima do cru e abaixo das legendas, p/ leitura limpa da legenda branca.

### Ritmo

- Plano contínuo (one-take) de ~30–35s; **sem B-roll**.
- Cortes só de respiro/filler (pausas >0,15s removidas, regra geral da skill); fim seco p/ loop.
- O ritmo vem da fala e da entrada das palavras, não de jump cuts densos.

### Áudio

- Voz de estúdio limpa na frente; música instrumental atmosférica em lane própria.
- Cama ≈ **−28 LUFS** do início até ~75% do vídeo, crescendo nos últimos ~5s (keyframe de volume até ≈ −12 dB relativos à voz) p/ clímax, fade-out no outro.
- Gate do MP4 final continua: **LUFS ≈ −14 e TP ≤ −1 dBTP** (medir no MP4).

### Outro

- Flash/light-leak branco rápido (~0,3s) → tela preta minimalista de 1–2s.

> **Override obrigatório:** as regras da **campanha** mandam — onde a campanha proíbe logo/marca na tela (ex.: brief sem watermarks), **não** entra logo DC nem logo no outro; onde proíbe texto, lower third sai; texto de tela sempre em inglês; nada de IA.

### Contrato de lanes (resumo)

Cru contínuo (lane principal) / degradê inferior / lower thirds+hook (elementos) / legenda (1 lane) / música (1 lane) — conforme o template de lanes das fases.

### Evitar

Cortes frenéticos/jump cuts densos; B-roll; zoom-pulse; caixa de legenda; stroke pesado; avalanche de manchetes coloridas; música abafando a voz; mais de um destaque vermelho.

## Novo perfil

Nova seção no mesmo formato (nome, quando usar, legendas, títulos, ritmo, áudio/B-roll, evitar) + linha do “Como usar” dizendo quando vence. Não edite o brainrot para acomodar outro estilo. Template mínimo: `## Perfil: <nome>` + tabela `fontSize/tracking/offsetY/falada-keyword/bloco` + seções Títulos/Ritmo/Áudio/Evitar.
