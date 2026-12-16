# Padrões que retêm (Shorts 9:16)

Documento vivo. Cada padrão tem: o que é, de onde veio, **nível de confiança** e como testar. Só vira regra do pipeline depois de testado em clipes reais. "Hipótese" = ideia do usuário ou observação sem medição.

## Referências do canal (dados reais, coletados via yt-dlp em 2026-11-29)
| Short | Título | Canal | Duração | Views | Likes |
|---|---|---|---|---|---|
| [GqgDi9Z0aW0](https://www.youtube.com/shorts/GqgDi9Z0aW0) | "Hardest Shannon Briggs has been hit 😳 #doublecoverage #boxing #georgeforeman" | Double Coverage Clips | 14 s | 17.286 | 457 |
| [M-r_DNnvZUY](https://www.youtube.com/shorts/M-r_DNnvZUY) | "Did Shannon Briggs Get PUNCHED Back To LIFE?! 😭🥊 #doublecoverage" | Double Coverage Cuts | 14 s | 40.358 | 702 |

Ambos com 1080x1920 e do **mesmo momento** do episódio (capítulo "Getting Hit by George Foreman", ~928 s), com títulos diferentes. O de 40k usa pergunta + emoji dramático; o de 17k usa afirmação + hashtags de tema. Com 2 amostras isso é anedota, não prova.

### Observado nos frames (0–4 s, 1 frame por segundo)
- Layout dividido: câmera do podcast em cima (~metade da tela), imagens de arquivo da luta embaixo.
- Legenda palavra por palavra, 2–3 palavras por vez, fonte bold maiúscula, na junção das duas metades. No short de 17k as primeiras palavras vêm em amarelo; no de 40k são brancas.
- Logo do Double Coverage no canto superior direito.
- Primeiro corte de câmera já em ~1–2 s (apresentador → Briggs). As imagens de arquivo entram no primeiro segundo.
- **Não consegui confirmar o zoom-out** de 3 s com 1 frame por segundo: o enquadramento parece parecido entre os frames 0–2. Para medir, é preciso extrair 15–30 fps dos 3 primeiros segundos (ver "Como medir").

## Padrão 1 — Abertura com zoom-out
- **O que é:** o clipe abre mais fechado (ampliado) e vai se afastando até o enquadramento 9:16 original.
- **Padrão atual do pipeline (escolha do usuário, 2026-11-30):** ampliação inicial de **30%** (1,30x → 1,00x) em **2,5 s**. Ainda é hipótese: escolhido por preferência visual, sem dado de retenção. `make_clip.py --zoom 0` desliga. A proposta original era 3 s e 15–20%.
- **Por quê (hipótese):** movimento nos primeiros segundos reduz o scroll embora; o enquadramento fechado dá impacto de rosto/emoção.
- **Confiança:** baixa. Não há medição própria nem dado de retenção ainda.
- **Como implementar (a testar):** ampliar e recortar de volta para 1080x1920 com a ampliação caindo ao longo de 3 s, com easing suave (ease-out), de modo que o último frame seja exatamente o enquadramento original. Esboço de filtro ffmpeg, com `z(t)` indo de 1,18 a 1,00:
  `scale=w='trunc(1080*(1+0.18*(1-min(t/3,1))^2)/2)*2':h='trunc(1920*(1+0.18*(1-min(t/3,1))^2)/2)*2':eval=frame,crop=1080:1920`
  Esse filtro precisa ser validado no teste (suavidade, ausência de tremor por arredondamento, custo de CPU). `zoompan` costuma tremer; preferir `scale eval=frame` + `crop`.
- **Cuidados:** não cortar o rosto nem a legenda ao ampliar (manter legenda e logo numa camada acima, que não zoma); o zoom só vale para a camada de vídeo.
- **Teste A/B:** 3 variantes do mesmo clipe — sem zoom, 15% e 20% — publicadas em horários e contas comparáveis, comparando retenção aos 3 s e média de visualização. Com poucas views a diferença será ruído; só decidir com amostra razoável.

## Padrões a investigar (ainda não validados)
- Gancho nos 1–2 primeiros segundos (frase de impacto no início; cortar a introdução).
- Legenda palavra por palavra com destaque (cor nas primeiras palavras).
- Camada dupla: cara no topo + imagens de arquivo embaixo, logo fixo.
- Título em pergunta com emoji vs afirmação com hashtags.
- Duração curta (os dois de referência têm 14 s): testar 14 s vs 30–45 s.
- Reuso de momentos: o mesmo trecho (Foreman) já virou 2 shorts no canal. Antes de cortar outro clipe, conferir o que já foi publicado para não repetir.

## Como medir (para este e os próximos padrões)
1. Baixar a referência em baixa resolução para a pasta temporária (não em `raw/`) e extrair os 3 primeiros segundos a 15–30 fps.
2. Medir a largura aparente do rosto ou da cabeça por frame; a razão entre o primeiro e o último frame dá o zoom real.
3. Registrar aqui o valor medido e o vídeo de origem. Só então ajustar os parâmetros acima.
4. Retenção real só vem do YouTube Studio (retenção de audiência por segundo) de cada short publicado.

## Padrões de montagem já fixados no `make_clip.py` (preferência do usuário, não medidos)
- Hook (texto nos primeiros 2,8 s): fonte 77 px, base a y=560 (altura da cabeça, logo acima dos olhos), 2ª linha em amarelo. `--hook-size`, `--hook-bottom-y`.
- Legenda palavra a palavra, 2 palavras por vez, palavra falada em amarelo, **sempre em uma linha**: eventos sem sobreposição (sobreposição faz o libass empilhar em 2 linhas) e grupo de no máximo 16 caracteres. *(Atualização: hoje o modo é por receita e opt-in — frase com highlight amarelo/`color_cycle`, ou `kinetic` palavra a palavra fraseada com ênfase permanente e `stack` vertical/arco ao lado do rosto via `face_anchor`; ver `captions.py` e `arquitetura/19`.)*
- Barra de progresso, marca d'água no topo esquerdo e zoom-out 30% em 2,5 s.

## Registro de decisões
- 2026-11-29: padrão 1 (zoom-out 3 s, 15–20%) registrado como **hipótese** do usuário; será aplicado no corte teste e comparado ao mesmo corte sem zoom.
- 2026-11-29: usuário pediu começar maior, **~30%**. Versão `B_zoom-out30_v2` do corte teste usa 1,30x → 1,00x em 3 s. A versão de 18% (`B_zoom-out`, v1) foi mantida para comparar.
- 2026-11-29: marca d'água obrigatória (ver `Campanhas/podcast/double-coverage/campanhas/shannon-briggs/REGRAS.md`); overlay 9:16 em `Images/logo.webp`, aplicado por cima do vídeo e sob a legenda.
- 2026-11-30: usuário escolheu o zoom-out **30% em 2,5 s** como padrão (versão `E2_hook_v4`); defaults do `make_clip.py` atualizados. As versões de teste sem zoom, 18% e 3 s foram apagadas.
- 2026-11-30: hook movido para a altura da cabeça e 10% maior; legenda forçada a uma linha (bug de eventos sobrepostos corrigido).
