# Estilo de edição — Matheus (editor)

> Doc pessoal do Matheus como editor. Só gosto, ritmo e execução no editor.
> Estratégia de retenção/engajamento mora em `retencao-brainrot.md`. Títulos em `../planejamento/03_estilo/titulos-cadeia-de-pensamento.md`.

## Eu sou o editor

- Matheus edita na mão no Concat. Primeira vez usando deu guacamole ~3K e aposentadoria ~1K — o padrão abaixo é o que funcionou, não teoria de especialista.
- **Sem respiro pra Short de corte.** Pausa longa = swipe. Densidade alta: informação nova o tempo todo em pouco tempo.
- Corte apertado por cima dos jump cuts, não janela longa do swarm. Cada segundo tem de entregar algo (fala nova, B-roll novo ou texto novo na tela).

## Padrão que funcionou (timelines de referência no `DC 002`)

- **Guacamole (2ª aba, `tl15`):** raw direto com scale 1,8; música Doja baixa (vol. ~0,20); vine-boom no início + cinematic boom no meio; Prism Shake no golpe, Motion Blur + Impact no pico; Old Film só junto do B-roll; B-roll full-bleed curto (Joshua 1,5s).
- **Aposentadoria (3ª aba, `tl186`):** merged clips 1080×1920; música polozhenie guitar baixa (~0,16); hook em caixa branca no topo; faceoff/jet em trechos curtos com Fade to Black nas bordas; legendas palavra-a-palavra; logo overlay o clipe todo.
- **Titanium Jaw (montado depois, editado pelo Matheus):** 14,67s picotados (Zoom/Blur Dissolve/Flash entre beats), B-roll `metal-jaw`/`tyson-in-hell` nos beats certos, boom-swoosh no início + cinematic boom no fim, Motion Blur no fecho. Hook o clipe todo. Revisão final dele (leitura via MCP, sem edição do agente): hook `Jake manifested his Titanium Jaw` (0–2,37s); manchetes viraram comentários do editor em caixa (`Editor: He wanted Iron Mike, he got Anthony Joshua instead` 2,37–7,1s; `Titanium Jake Paul` 7,1–9,7s; `Editor: You bet it didn't` 9,7–11,7s; `Editor: Manifested is a wild word for that` 11,7–14,67s); legendas word-by-word na lane `t637` (não-muda) com `t542` muda; coração (shape) no fim. Frames conferidos: `IRON` (5,0s, Prism Shake sobre Tyson) e `MANIFESTED` (13,0s, Motion Blur + boom).

## Manchete (texto de tela em caixa)

- Caixa branca no topo, texto preto, sólida — igual aos dois clipes acima. **Não** texto branco gigante sem placa (estoura sobre o rosto).
- 5 manchetes em sequência, cada uma abre uma pergunta que a próxima responde (ver `retencao-brainrot.md` § Manchetes).
- **Destaque:** 1–2 palavras por manchete em amarelo, resto preto. Na legenda embaixo: tudo branco, sem destaque.
- Frase final grande é a **6ª manchete**, parada nos últimos ~3s, sem palavra amarela (ou só o fecho, se quiser manter o padrão).

## Legendas

- Palavra-a-palavra, caixa-alta, peso 900, contorno preto fino (strokeWidth ~0,005), sombra ligada, pop 0,12s.
- Tamanho da aposentadoria: `fontSize 0,032`, `offsetY 0,15`. Pra brainrot: subir um pouco (0,04–0,05) sem cobrir o rosto.
- **Lane muda de propósito** quando os cortes já carregam o áudio do podcast: legenda é texto na tela, não segunda faixa de áudio. Não desmutar — a lane muda (`t542` nas referências) evita dobrar o som.
- O Concat tem gerador nativo (`placeCaptions` / lane de captions). Atenção: `placeCaptions` com `start` relativo jogou tudo ~+19s na timeline testada; `captions_add` com start/end absolutos na lane funcionou na hora. Sempre conferir 1 frame depois.

## Áudio e B-roll

- Música sempre baixa sob a fala; fade-out no fim. SFX só nos beats (boom no golpe, swoosh na virada) — 1 por pico, nunca parede de som.
- B-roll curto e no beat falado (nome citado na tela = imagem daquele nome). Não usar B-roll do oponente errado: quebra a informação e confunde quem não conhece a luta.
- Crédito na tela quando o material é de transmissão (ex.: `COURTESY OF NETFLIX/MVP` no guacamole) — é o que a própria imagem já traz; não apagar.
- Logo DC visível o clipe todo (overlay full-frame da aposentadoria), não só no fim.

## O que evitar (gosto documentado)

- Hook parado o clipe todo entregando o payoff no frame 0.
- Janela longa do swarm sem aperto (o `moments.md` é ponto de partida, não corte final).
- Palavra colorida na legenda inteira — só a manchete tem destaque; legenda é fundo branco.
- Respiro/silêncio longo entre beats em Short de corte.
