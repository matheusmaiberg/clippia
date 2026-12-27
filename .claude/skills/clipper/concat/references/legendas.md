# Legendas palavra-a-palavra que ACENDEM

> **Valores (tamanho, altura, cores) NÃO moram aqui** — moram em `preferencias.md` (perfil ativo). Aqui é técnica (como fazer acender). Ajuste pedido = atualizar `preferencias.md`, não este arquivo.

## A armadilha

`captions_add` sozinho cria legenda **estática** (tudo na mesma cor). O highlight por palavra só existe com **as duas coisas juntas** no título:

- `style.words` — `{from, to, start, end, keyword}` por palavra (segundos **relativos ao início do título**, caracteres como nos `runs`).
- `style.wordLooks` — `spoken` (falada), `said`/`upcoming` (opacidades), `keyword`, `motion:{kind:"pop", seconds:0.12}`.

Sem um dos dois, o renderer desenha tudo branco. Foi assim que horas foram perdidas: a forma “óbvia” não acende nada.

## Receita que funciona

1. **Uma chamada única** de `captions_add` com **todas** as legendas (`captions:[{start,end,text}]`) + `offsetY` + estilo com `wordLooks`. Repetir chamadas separadas **clona a lane inteira** a cada vez.
2. Blocos curtos (1–3 palavras, **keyword começa bloco novo**). Texto em title-case na criação; `textCase:"upper"` exibe maiúsculo sem mudar o conteúdo.
3. Por clipe, `clip_update` enviando **`content` + `words` + `wordLooks` + fonte juntos** na mesma chamada:

```js
await tools.concat.clip_update({ path:P, clipId:id, patch:{ text:{
  content: txt,                              // OBRIGATÓRIO junto (ver "Your text")
  color:"#ffffff", fontSize:/* preferencias.md (hoje 0,026) */, fontWeight:800, textCase:"upper",
  strokeColor:"#000000", strokeWidth:/* idem (hoje 0,004) */, shadow:true, align:"center",
  wordLooks:{
    spoken:{ color:"#ffd60a", fontWeight:900 },
    said:{ opacity:/* idem 0,55 */ }, upcoming:{ opacity:/* idem 0,92 */ },
    keyword:{ color:"#ff2a2a", fontWeight:900 },
    motion:{ kind:"pop", seconds:0.12 },
  },
  words: arr.map(([f,w,s,e])=>({ from:f, to:f+w.length, start:s, end:e, keyword: KEY.has(...) })),
} } });
```

Valores moram em `preferencias.md` — exemplo é só forma. `maxWidth:0.95` ajuda.

## Variante confirmada: rolling captions vertical (grupo de 3)

> Nome no mercado: **karaoke word-by-word / rolling captions** — 3 palavras por vez empilhadas na vertical. Pedido típico do usuário (copiar/adaptar): "legenda karaoke word-by-word (rolling captions): 3 palavras por vez, coluna vertical (uma embaixo da outra), ao lado do rosto; palavra atual maior com pop; a 4ª palavra sai a 1ª (rollover) / grupo de 3 some e vem o próximo; sombra em volta (nunca contorno); inglês, maiúsculas, fonte pesada, tempos palavra por palavra".

Desenho (o usuário valida no preview — não assuma):

- **Grupo de 3, não rolagem:** as 3 palavras entram (cada uma com pop/escala maior na falada), ficam as 3, o grupo some por inteiro e vem o próximo grupo. Nunca 4 palavras nem 2 grupos ao mesmo tempo. Coluna estável durante o grupo (offsetY fixo por posição), sem subir/descer a cada palavra.
- **Lanes:** a rolagem antiga precisava de 3 lanes porque clipes sobrepostos não coexistem na mesma lane. Nos grupos sem sobreposição, 1 lane com blocos de 3 bastaria na teoria — se pedir 3 lanes ao usuário, confirme a forma visual primeiro; o número de lanes é meio, não o desenho.
- **Destaque:** palavra falada maior com `motion` pop (escala no `wordLooks` se o renderer oferecer). Cor de palavra falada do perfil (hoje amarela no brainrot) é do `preferencias.md`, não invenção do agente; keyword vermelha segue como dado, **sem** trocar o mecanismo principal (pop+escala) por cor.
- **Leitura do rosto:** coluna ao lado da face, nunca cobrindo olhos/boca. Palavra longa (LYMPHOMA, PEOPLE, LIVING) pode encostar na borda da testa em close-up — conferir nos frames de virada e de grupo completo.
- **Recusa explícita:** entregar legenda rolante antiga (janela que sobe a cada palavra) como "a nova" é erro — se o visual pedido não for viável na API, pare com o bloqueador exato.

## Lote pelo script (montagem do zero)

Script: `scripts/gerador_legenda.py` (stdlib, dry-run; lê words JSON + plano de clips, emite plano validado). Nenhum valor de perfil mora no script — `perfil.json` vem de `preferencias.md` a cada uso; chave obrigatória faltando = exit 2.

Entradas: `--words <words.json>` (`{segments:[{words:[{w,s,e}]}]}`, recortar p/ união dos clips antes — palavra fora de qualquer clip = **erro**, exit ≠ 0; `--ignorar-fora` só declarado no plano) · `--clips clips.json` (`{clips:[{id, sourceStart, speed, start, duration}]}`; `speed` ausente=1; sai da projeção de `leitura-timeline.md`) · `--keywords "jaw,iron"` · `--perfil perfil.json` (chaves: `fontSize, fontWeight, color, textCase, strokeColor, strokeWidth, shadow, offsetY, spokenColor, spokenWeight, keywordColor, keywordWeight, saidOpacity, upcomingOpacity, popSeconds` + opcionais `tracking`, `maxWidth`, `fontFamily`). `fontFamily` presente entra no patch como fonte (o perfil `podcast-split` exige Montserrat — testar 1 bloco e reler `font_family` antes do lote).

```powershell
py -3.12 .claude\skills\clipper\concat\scripts\gerador_legenda.py `
  --words <words.json> --clips <clips.json> --keywords "jaw,iron,joshua" `
  --perfil <perfil.json> --out <plano.json>
```

Valida antes de emitir: cobertura exata (toda palavra 1×), palavra cruzando fronteira = erro, ≤3 palavras/bloco, sem `\n`, `start<end` monotônico. Tempos: `(s − sourceStart)/speed` com `s/e` reais do ASR; sem tempo válido cai em fallback por caracteres **declarado** (`tempo_fallback` + metadados — conferir antes de aplicar).

Aplicar (1 projeto aberto, nesta ordem):

1. **Idempotência:** projeção filtrada (`kind: title` na lane alvo) — se **já houver lane de legenda**, ABORTE e liste os ids. Substituir só com decisão explícita: `clips_remove` antes do passo 2. Nunca `captions_add` por cima.
2. **1× `captions_add`** com `plano.captions_add` inteiro.
3. **`clip_update` por bloco** com `plano.blocos[i].clip_update_patch` completo. Id do bloco = ordem de retorno do `captions_add`; se divergir, case por `(start, end, text)` antes de atualizar.

## Timings

- Por bloco (1–3 palavras); keyword (jaw, titanium, manifested, broken, balls, joshua, return, iron…) **abre bloco novo** e ganha `keyword:true` + cor de keyword **do perfil ativo** (brainrot: vermelha; podcast-split: branca — valores só em `preferencias.md`).
- Dentro do bloco: tempo real do ASR — `(s − sourceStart)/speed` na timeline, `(s − s_da_primeira)/speed` nos tempos relativos `words` (script faz). Repartir por caracteres só sem `s/e` válido, declarado no plano.
- Sem `\n` no texto (linhas sobrepõem). Frase cortada no fim fecha com reticências (“Joshua and...”) — não complete o que não foi dito.
- ASR duvidoso (“turn” vs “return”): escreva o sentido (“return”), saiba que é interpretação; se o usuário preferir literal, troque e avise.

## Corrigir sem virar "Your text"

Patch parcial sem `content` apaga o conteúdo nos títulos de `captions_add` → tudo “Your text”.

1. **Não salve** → `project_close{save:false}` + reabrir.
2. Remover placeholders (`clips_remove`).
3. Recriar com `content`+`words`+`wordLooks` **juntos**.
4. Conferir `project_get.items[id].content.title` (conteúdo real? `font_size`? `hasLooks`?) **antes** de salvar.

## Conferir no frame

`preview_frame` em 3 instantes (início/meio/fim): falada/keyword nas cores **do perfil ativo** (brainrot: amarela/vermelha; podcast-split: branca nos dois estados — `preferencias.md` manda), bloco cabe na largura sem cobrir o logo, cards do Editor legíveis (legenda embaixo, cards em cima). Quadro idêntico após editar ⇒ feche/reabra (cache) e gere novo antes de concluir que falhou — ver `armadilhas.md`/`export.md`.

Na variante vertical (grupo de 3): conferir 1 palavra, 2 acumuladas, 3 no grupo, a **virada** (grupo antigo some, novo aparece — sem 4 visíveis nem 2 grupos) e o fecho; a palavra falada deve estar maior/com pop logo após entrar, com **sombra em volta, nunca contorno pesado**.
