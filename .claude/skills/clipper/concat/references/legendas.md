# Legendas palavra-a-palavra que ACENDEM

> **Valores (tamanho, altura, espaçamento, cores) NÃO moram aqui** — moram em `preferencias.md` (perfil ativo `matheus-brainrot`). Este arquivo é a técnica (como fazer acender). Leia os dois: técnica aqui, valores lá. Ajuste pedido pelo usuário = atualizar `preferencias.md`, não este arquivo.

## Índice
- A armadilha (por que fica tudo branco)
- Receita que funciona (captions_add + words + wordLooks)
- Timings: blocos, keywords, frases cortadas
- Corrigir sem virar "Your text"
- Conferir no frame

## A armadilha

`captions_add` sozinho cria legenda **estática**: texto inteiro na mesma cor, sem saber qual palavra está sendo falada. O highlight por palavra (falada em amarelo, já dita esmaecida, pop de entrada) só existe quando o título tem **as duas coisas juntas**:

- `style.words` — tempo e posição de cada palavra: `{from, to, start, end, keyword}` (segundos **relativos ao início do título**, caracteres contados como nos `runs`).
- `style.wordLooks` — como cada estado aparece: `spoken` (amarelo + peso 900), `said` (opacidade), `upcoming`, `keyword` (vermelho), `motion:{kind:"pop", seconds}`.

Sem um dos dois, o renderer desenha tudo branco. Foi assim que horas foram perdidas: a forma “óbvia” não acende nada.

## Receita que funciona

1. **Uma chamada única** de `captions_add` com **todas** as legendas (`captions:[{start,end,text}]`) + `offsetY` + estilo com `wordLooks`. Repetir chamadas separadas **clona a lane inteira** a cada vez (duplicados empilhados na mesma posição).
2. Blocos curtos (1–3 palavras, **keyword começa bloco novo** — ver timings). Texto em title-case na criação; `textCase:"upper"` no estilo exibe maiúsculo sem mudar o conteúdo.
3. Depois, por clipe de legenda, aplique `words` com `clip_update` enviando **`content` + `words` + `wordLooks` + fonte juntos** na mesma chamada:

```js
await tools.concat.clip_update({ path:P, clipId:id, patch:{ text:{
  content: txt,                              // OBRIGATÓRIO junto (ver "Your text")
  color:"#ffffff", fontSize:/* de preferencias.md (hoje 0,026) */, fontWeight:800, textCase:"upper",
  strokeColor:"#000000", strokeWidth:/* idem (hoje 0,004) */, shadow:true, align:"center",
  wordLooks:{
    spoken:{ color:"#ffd60a", fontWeight:900 },
    said:{ opacity:/* de preferencias.md (hoje 0,55) */ }, upcoming:{ opacity:/* idem (hoje 0,92) */ },
    keyword:{ color:"#ff2a2a", fontWeight:900 },
    motion:{ kind:"pop", seconds:0.12 },
  },
  words: arr.map(([f,w,s,e])=>({ from:f, to:f+w.length, start:s, end:e, keyword: KEY.has(...) })),
} } });
```

Valores de tamanho/contorno/altura moram em `preferencias.md` (perfil ativo) — o exemplo acima é só forma. (Histórico: 0,095 estourava a largura e cobria o logo; o aprovado hoje é 0,026.) `maxWidth:0.95` no estilo ajuda.

## Timings

- **Por bloco, não por frase:** divida a fala em blocos de 1–3 palavras; keyword (jaw, titanium, manifested, broken, balls, joshua, return, iron…) **abre bloco novo** e ganha `keyword:true` + vermelho.
- **Dentro do bloco:** reparta a duração do bloco proporcional ao nº de caracteres de cada palavra (speed do clipe já está embutido na duração da timeline).
- **Sem `\n` no texto:** quebra de linha manual dentro do bloco faz palavras de linhas diferentes sobreporem. Deixe o renderer quebrar; bloco curto já resolve.
- **Frase cortada** no fim do corte: feche com reticências (“Joshua and...”, “broken so...”) em vez de completar a frase que não foi dita.
- **ASR duvidoso** (“turn” vs “return”): escreva o sentido (“return”) na legenda, mas saiba que é interpretação — se o usuário preferir literal, troque e avise.

## Corrigir sem virar "Your text"

Sintoma clássico: após um `clip_update` “só de cor/tamanho”, todas as legendas viram “Your text” (placeholder padrão). Causa: patch parcial de título que não inclui `content` apaga o conteúdo nos títulos vindos de `captions_add`.

Correção segura:

1. **Não salve** (o disco ainda está bom) → `project_close{save:false}` + reabrir.
2. Remova os clipes placeholders (`clips_remove`).
3. Recrie com a receita acima (content + words + wordLooks **juntos**).
4. Confira `project_get.items[id].content.title` (content real? `font_size`? `hasLooks`?) **antes** de salvar. Só salve com o documento certo.

## Conferir no frame

`preview_frame` em 3 instantes espalhados (início, meio, fim), não só no primeiro segundo. O que validar:

- Palavra falada **amarela** (se estiver tudo branco, faltou `words`/`wordLooks`).
- Keyword **vermelha** quando ela é a falada.
- Bloco cabe na largura (sem estourar “MANIFESTED”) e não cobre o logo inteiro.
- Cards do Editor continuam legíveis (legenda fica embaixo, cards em cima — não disputam a mesma faixa).

Se o quadro vier idêntico ao anterior após editar: feche/reabra o projeto (cache da janela) e gere quadro novo antes de concluir que não funcionou.
