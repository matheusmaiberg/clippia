# Leitura da timeline

## Índice
- Fonte da verdade: timeline_read x project_get
- O que extrair (e o formato compacto)
- Mapear fala → corte (sourceStart, speed, scale)
- Conferir estado antes de editar

## timeline_read x project_get

- **`timeline_read`** — leitura compacta da timeline selecionada: lanes/clips em ordem de tempo, mídias, ids. Use para entender **o que toca quando**.
- **`project_get`** — documento inteiro do projeto (todos os itens, lanes, títulos com conteúdo/estilo). Use para inspecionar **conteúdo e estilo** de um clipe específico (ex.: legenda tem `words`? `word_looks`? qual `font_size`?).

Regra: leia com `timeline_read` para estrutura; confirme com `project_get` só o item que você vai tocar. Não despeje o documento inteiro sem recorte — custa tokens e esconde o problema.

## O que extrair numa leitura útil

Para cada trilha: id da trilha, nº de itens, e por item: `id`, `kind`, `start`, `end`, `duration`, mídia (nome via mapa de `media`), `sourceStart`, `scale`, `speed`, `volume`, `text/name`.

```js
const tl = await tools.concat.timeline_read({ path: P });
const clips = tl.timeline.clips;
const mediaById = {}; for (const m of tl.media||[]) mediaById[m.id]=m.name;
// agrupar por track, ordenar por start, resumir cada clip (campos acima)
```

Saída boa = frases faladas por segmento + onde cada efeito/card mora. Saída ruim = dump bruto sem agrupamento.

## Mapear fala → corte (para legenda fiel)

A legenda palavra-a-palavra precisa seguir **os cortes da timeline**, não a transcrição corrida:

1. Cada clipe de vídeo tem `sourceStart` (onde começa no bruto) e `speed` (ex.: 1,13 acelera a fala). A duração na timeline já reflete o speed.
2. Pegue as palavras do JSON de transcrição (`.json` com `w/s/e`) dentro de `[sourceStart, sourceStart + duração_no_bruto)`.
3. Divida a duração **na timeline** proporcionalmente ao nº de caracteres das palavras do bloco — assim o timing acompanha o áudio mesmo com speed.
4. Ordem montada de propósito (ex.: “didn't work out” antes da história do Tyson) deve ser respeitada: legenda segue o corte, não a frase lógica.

Frases cortadas no fim do clipe (“…with Joshua and”, “…broken so”) ganham reticências na legenda — não invente o resto da frase.

## Conferir estado antes de editar

Antes de mexer, responda com evidência:

- Quantas legendas existem hoje? Em qual lane (`track`)? O texto é real ou “Your text”?
- Os títulos têm `words`/`word_looks` (via `project_get.items[id].content.title`)?
- Quais efeitos já existem (layers/transições) e em quais trilhas? Efeito novo não deve duplicar o que já está lá.

Se a leitura mostrar lixo (placeholders, duplicados), **limpe primeiro** (`clips_remove` dos ids ruins) e só depois recrie. Editar por cima de lixo só empilha o erro.
