# Títulos e cards

## Card grande vs legenda

Camadas com papéis diferentes — ocupando a mesma faixa/instante, brigam:

- **Card/Editor** (`title`/`text` grande, caixa branca, “Editor:” vermelho — valores em `preferencias.md`): comentário, piada, contexto. No **topo**, poucas trocas, texto maior.
- **Legenda palavra-a-palavra**: transcrição fiel da fala, **embaixo** (altura em `preferencias.md` — brainrot `offsetY` 0,10; 0,34 cobria a UI do Shorts), fonte menor, troca a cada 0,2–1s.

Card em cima, legenda embaixo — sempre.

## Anatomia do highlight (runs)

Nos cards, destacar palavra com `runs` no estilo do título:

```js
runs: [
  { start:0, end:22, fontScale:0.75 },              // resto
  { start:22, end:32, fontScale:0.75, color:"#ff0000" }, // palavra-chave vermelha
]
```

`start`/`end` são **índices de caractere** no conteúdo (espaços contam). Calcule pela string exata que vai gravar; off-by-one pinta a palavra vizinha. Para palavra isolada sem mexer no resto, `title_style_words` (`start`/`end` + patch de `color`/`fontScale`/`fontWeight`) — confira no documento: restyle parcial em título de legenda pode apagar conteúdo (`legendas.md`).

## Não quebrar o conteúdo ao restilizar

Regra de ouro para **qualquer** título: envie `content` (texto real) **junto** com estilo/`words`/`wordLooks` na mesma chamada de `clip_update`. Patch que muda só cor/fonte pode zerar o conteúdo e voltar o placeholder. Depois de restilizar, releia `project_get.items[id].content.title.content` antes de salvar.

## Posição: não cobrir a punchline falada

Antes de fechar timing de card:

1. Localize o instante da punchline na timeline (legenda daquele trecho).
2. Se o card sobrepõe, encurte/mova o card — não a fala.
3. Shape/sticker decorativo (coração etc.) nunca em cima da legenda da punchline; reposicione ou remova.
