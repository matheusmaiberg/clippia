# Legendas palavra-a-palavra que ACENDEM

> **Valores (tamanho, altura, espaçamento, cores) NÃO moram aqui** — moram em `preferencias.md` (perfil ativo `matheus-brainrot`). Este arquivo é a técnica (como fazer acender). Leia os dois: técnica aqui, valores lá. Ajuste pedido pelo usuário = atualizar `preferencias.md`, não este arquivo.

## Índice
- A armadilha (por que fica tudo branco)
- Receita que funciona (captions_add + words + wordLooks)
- Lote pelo script (`gerador_legenda.py`) — preferido p/ montar do zero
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

## Lote pelo script (`gerador_legenda.py`)

Montagem do zero = script, não chamada a chamada. O script (`.claude/skills/clipper/concat/scripts/gerador_legenda.py`, Python stdlib, dry-run) lê o words JSON + plano de clips e emite o plano validado; a edição no Concat consome o plano. Nenhum valor de perfil mora no script — `perfil.json` é montado a partir de `preferencias.md` a cada uso, e chave obrigatória faltando = exit 2.

Entradas:

- `--words <words.json>` — schema `{segments:[{words:[{w,s,e}]}]}` (o `<ep>.json` da transcrição). Recorte p/ a união dos intervalos dos clips antes (modo estrito: palavra fora de qualquer clip = **erro**, exit ≠ 0; `--ignorar-fora` só com declaração no plano).
- `--clips clips.json` — `{"clips":[{id, sourceStart, speed, start, duration}]}` (speed ausente = 1; `end` na timeline vale no lugar de `duration`; `sourceEnd` opcional). Sai da projeção filtrada de `leitura-timeline.md`.
- `--keywords "jaw,iron,joshua"` — keyword abre bloco novo e ganha `keyword:true`.
- `--perfil perfil.json` — chaves: `fontSize, fontWeight, color, textCase, strokeColor, strokeWidth, shadow, offsetY, spokenColor, spokenWeight, keywordColor, keywordWeight, saidOpacity, upcomingOpacity, popSeconds` (+ opcionais `tracking`, `maxWidth`).

```powershell
py -3.12 .claude\skills\clipper\concat\scripts\gerador_legenda.py `
  --words <words.json> --clips <clips.json> --keywords "jaw,iron,joshua" `
  --perfil <perfil.json> --out <plano.json>
```

O script valida antes de emitir: cobertura exata (toda palavra 1×, sem duplicar), palavra cruzando fronteira de clip = erro, ≤3 palavras/bloco, sem `\n`, `start<end` monotônico na timeline. Tempos por palavra: `(s − sourceStart)/speed` com `s/e` reais do ASR; palavra sem tempo válido cai em fallback por caracteres **declarado** (`tempo_fallback` na palavra + `fallback_caracteres` nos metadados — confira antes de aplicar).

Aplicar o plano no Concat (nesta ordem, 1 projeto aberto):

1. **Idempotência:** projeção filtrada (`kind: title` na lane alvo) — se **já houver lane de legenda**, ABORTE e liste os ids. Substituir só com decisão explícita: `clips_remove` dos ids listados **antes** do passo 2. Nunca `captions_add` por cima (clona a lane inteira).
2. **1× `captions_add`** com `plano.captions_add` inteiro (`captions` + `offsetY` + `style.wordLooks`).
3. **`clip_update` por bloco** com `plano.blocos[i].clip_update_patch` completo (`content` + `words` + `wordLooks` juntos — patch parcial vira "Your text"). O id de cada bloco = ordem de retorno do `captions_add` (mesma ordem de `captions`/`blocos`); se a ordem divergir, case por `(start, end, text)` antes de atualizar.

## Timings

- **Por bloco, não por frase:** divida a fala em blocos de 1–3 palavras; keyword (jaw, titanium, manifested, broken, balls, joshua, return, iron…) **abre bloco novo** e ganha `keyword:true` + vermelho.
- **Dentro do bloco:** tempo real do ASR por palavra — `(s − sourceStart)/speed` p/ `start` na timeline e `(s − s_da_primeira)/speed` p/ os tempos relativos `words` (o script faz isso; repartir por caracteres só quando a palavra não tem `s/e` válido, e mesmo assim declarado no plano).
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
