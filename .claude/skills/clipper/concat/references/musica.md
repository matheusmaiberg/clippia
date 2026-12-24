# Música e áudio — medir, alinhar, aparar

> Técnica (COMO medir e aplicar). Alvos de gosto (cama, fade/corte seco) moram no perfil ativo em `preferencias.md` — aqui, método e contas.

## Medir loudnorm (sempre, antes de escolher volume)

```powershell
ffmpeg -i <arquivo> -af loudnorm=print_format=json -f null -
```

`input_i` = LUFS integrado · `input_tp` = pico real.

- **Fala/mix final:** alvo ≈ **−14 LUFS**, `input_tp` ≤ −1 dB.
- **Voz crua de podcast** ≈ −24 LUFS → `concat.loudness` `{target:-14}` nos crus resolve (C13: cru −24,09 → −14,47). **Default = só loudness**; `concat.enhance-voice` só se o usuário pedir (rejeitado no C13). Limpar cadeia: patch `{filters: []}` (`{audioFilters: []}` é ignorado — `armadilhas.md`).

## Volume da cama (conta, não chute)

```
vol = 10 ^ ((alvoLUFS − arquivoLUFS) / 20)
```

- Alvo cama ≈ **−28 LUFS** (~14 dB sob a voz em −14). Ex.: Acid Rain −10,01 LUFS → vol **0,126**.
- “Baixar 20%” no editor ≈ −2 dB — quase nunca basta p/ faixa loud (−10 LUFS a 0,2075 entra a ~−23,7 LUFS e mascara a fala). Medir decide.

## Alinhamento por convergência de waveform

> **Default do usuário: começar do COMEÇO da faixa (`sourceStart` 0).** O offset de maior correlação (56,95s na Acid Rain) foi **rejeitado na escuta** no C13. Usar convergência só como diagnóstico quando o usuário pedir alinhamento explícito, confirmar por escuta/frame; correlação 0,2–0,3 em música densa é palpite fraco.

O MCP **não tem** waveform (`armadilhas.md`) — gerar fora com ffmpeg/python:

1. **Voz:** segmentos da timeline **na ordem atual** (reler antes — usuário pode ter rearranjado entre sessões; nunca assumir ids/ordem) → wav 16k mono (`atrim` por segmento + `atempo` com `speed`).
2. **Música:** arquivo inteiro → wav 16k mono.
3. Envelope RMS janela 0,1s, hop 0,05s nas duas; **Pearson por offset** (passo 0,05s) voz inteira × janela da música (prefix sums p/ média/variância por offset).
4. Offset de **maior correlação** (centro do platô); pontuar o atual: se ≥ ~90% do melhor, manter. Conferir com `showwavespic` (voz × trecho, mesma largura/escala) antes de aplicar.

## Aplicar no Concat

- **Música longa sem aparar estoura a duração** (171s → timeline de 171s no C13). Aparar o `end` na duração do vídeo **sempre** ao adicionar.
- **Offset:** remover o clipe atual e re-adicionar → `clip_trim` start `+offset` → `clips_move` p/ o start → `clip_trim` end até a duração → `clip_update` com o volume da conta.
- **Fade conforme o perfil:** podcast-split = corte seco (loop); brainrot = fade-out no fim. Limpar fade é `fadeOut: 0`, não `null`.

## Verificar

Exportar → loudnorm no **MP4 final**: mix ≈ −14 a −14,5 LUFS, **TP ≤ −1 dBTP**. TP não é garantido pelo loudnorm — estourou, baixar o volume da música/pico (não mexer na voz) e reexportar. Conferir os primeiros 0,5s (buraco de offset).
