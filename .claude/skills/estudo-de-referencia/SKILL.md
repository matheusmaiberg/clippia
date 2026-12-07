---
name: estudo-de-referencia
description: Estuda vídeos de referência de criadores (baixa, mede, lê os quadros) e transforma em guia de estilo (docs/planejamento/03_estilo/guia-de-estilo.md) que as receitas e o storyboard seguem. Use quando o usuário mandar link/arquivo de um vídeo "pra referência", pedir para editar "no estilo de X", ou antes de criar uma receita nova. Passo 3 do fluxo de edição assistida (docs/planejamento/fluxo-edicao-assistida.md).
---

# estudo-de-referencia

Objetivo: o estilo do usuário vira **dado versionado**, não memória da conversa. 3 a 5 referências bastam; mais que isso só dilui.

## Passos
1. **Baixar:** `clippia ref-add <url> --slug <criador-assunto>` (yt-dlp; vai para `content/referencias/<slug>/`). Link do TikTok/YouTube/Instagram. Conferir que o arquivo existe e tem áudio.
2. **Medir (determinístico, zero tokens):** `app/run.py ref-analyze [slug...]` gera `analise.json/.md`, `transcricao.json/.txt` e contact sheets em `frames/` (1 quadro a cada 2 s). Mede: duração, cortes duros, mudanças visuais, palavras/min, pausas, LUFS, gancho dos 3 s.
3. **Ler os quadros (a parte que exige olhar):** abrir cada `frames/sheet_*.jpg` com Read e anotar, por referência: legenda (posição, tamanho, fonte, animação, cor/destaque), motion/gráficos (tipo, paleta, duração, entrada/saída), o que acontece nos 3 primeiros segundos, onde o rosto/áudio original aparece, sfx/música. **Descrever só o que se vê**; o que for dedução vai marcado como hipótese. Sheets de 2 s perdem animações rápidas: se algo importa, extrair quadros densos daquele trecho com ffmpeg.
4. **Guia de estilo:** `app/run.py ref-style` regera a tabela de números em `docs/planejamento/03_estilo/guia-de-estilo.md` e PRESERVA a seção qualitativa (marcada `<!-- QUALITATIVO -->`); preencher/atualizar essa seção com o passo 3. Terminar com "o que copiar / o que NÃO copiar" (regras da campanha mandam: marca d'água, só o logo Double Coverage, legendas em inglês, sem vídeo gerado por IA, sem imagem negativa).
5. **Storyboard antes de renderizar:** qualquer vídeo novo seguindo o guia entrega primeiro um roteiro/storyboard (cena a cena: tempo, o que aparece, texto/legenda, gráfico) para o usuário ajustar; só depois renderiza. Clipes de podcast usam o `preflight.md` como roteiro (skill `/clip-preflight`).

## Regras
- Direitos: referência é para ESTUDAR; nunca reusar o vídeo, a música ou os gráficos de terceiros na saída.
- Não inventar métrica: se a medição não tem como saber (fonte, posição, cor), diz "ver sheet" e descreve o que viu.
- O guia manda no estilo; se uma referência contradiz a campanha, vale a campanha.
