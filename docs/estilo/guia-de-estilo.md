# Guia de estilo (gerado de 2 referência(s) em `referencias/`)

Medianas: **7.2 cortes duros/min** · **16.6 mudanças visuais/min** · plano mediano **9.0 s** · **226.0 palavras/min** · **-18.7 LUFS**.

| referência | s | cortes duros/min | mudanças/min | intervalo med. (s) | palavras/min | pausas >= 350 ms | LUFS | gancho (3 s) |
|---|---|---|---|---|---|---|---|---|
| fluxo-claude-edicao-4-passos | 60 | 0.0 | 6.0 | 16.03 | 213 | 8 | -17.6 | Todo mundo tá editando vídeo com o Claudio, mas ninguém te e |
| ia-editou-video-fitfolio | 33 | 14.5 | 27.2 | 2.04 | 239 | 0 | -19.8 | Eu não editei nenhum segundo desse vídeo, nem eu, nem um edi |

Números vêm de `app/run.py ref-analyze` (determinístico). A seção abaixo NÃO é regerada: é onde a leitura visual fica.
<!-- QUALITATIVO -->
## Observações qualitativas (primeira leitura das contact sheets de 2026-11-30; só o que se vê em quadros de 3-4 s)
- **Legenda:** uma a duas palavras por vez (palavra a palavra), branca, sans-serif limpa, SEM contorno grosso, centrada, sobre o fundo escuro ou logo abaixo dos gráficos. No `ia-editou-video-fitfolio`, quando o texto é "a legenda", ela aparece num quadro com selo "legenda gerada por IA" (metalinguagem). Nossa legenda atual (Arial Black 96, 2 palavras, destaque amarelo) é mais pesada: é escolha da campanha, não do guia.
- **Motion/gráficos (parte de cima, fundo quase preto):** cartões escuros de borda fina com cantos arredondados, rótulo pequeno com numeração ("01 configuração", "Passo 2 Análise"), ícones e diagramas de linha (árvore de pastas, hub central com 4 ramos), acento único laranja/vermelho-coral (#E8553D aprox., hipótese), tipografia sem serifa. Cada gráfico dura ~3 s e troca por fade/slide; entre gráficos volta o rosto.
- **Layout:** vertical 9:16; metade de cima = gráfico, metade de baixo = rosto (talking head) em um dos vídeos; no outro, rosto em tela cheia alternando com gráfico.
- **Ritmo:** vídeo de 60 s quase sem corte duro (os gráficos fazem a variação); o de 33 s tem corte duro a cada ~4 s. Fala densa: 213 a 239 palavras/min, quase sem pausa longa. Gancho: afirmação que provoca em < 3 s ("Eu não editei nenhum segundo desse vídeo").
- **Áudio:** voz alta (-17.6 a -19.8 LUFS), não deu para identificar música nas sheets (hipótese: sem música ou baixa).
- **Copiar:** densidade de fala, gancho que provoca, gráfico que ilustra cada frase, acento de cor único, numeração de passos.
- **NÃO copiar:** nada deles (vídeo, gráficos, marca) entra na saída; legenda e cores continuam as da campanha Double Coverage (marca d'água, só o logo do podcast, inglês).
