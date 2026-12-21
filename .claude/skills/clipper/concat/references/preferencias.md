# Preferências — estilos desacoplados

> **Este arquivo é o único lugar dos valores de gosto.** Técnica (COMO o Concat funciona) mora nos outros arquivos (`legendas.md`, `efeitos.md`…); aqui mora **O QUE o Matheus quer ver na tela**. Se o usuário mudar de ideia numa tarefa, atualize ESTE arquivo na mesma tarefa e registre o porquê (linha de histórico no fim).
>
> Fontes internas do projeto (verdade maior que este arquivo em caso de conflito):
> - `docs/clipper/estilo-edicao.md` — estilo de edição do Matheus (densidade, guacamole/aposentadoria/Titanium, manchetes, legendas, áudio/B-roll)
> - `docs/clipper/retencao-brainrot.md` — estratégia brainrot (manchetes 1–5 + frase final, comentários de reação, loop/sessão)
> - `docs/clipper/README.md` — índice dessas duas docs
> - `docs/planejamento/03_estilo/CONTEXT.md` + `titulos-cadeia-de-pensamento.md` — títulos de vídeo
> - `docs/planejamento/03_estilo/guia-de-estilo.md` — guia de estilo de referência (objeto de chaves/valores, consumido por receitas)

## Como usar (regra de ativação)

1. **Antes de qualquer legenda/título/efeito:** leia este arquivo e aplique o perfil ativo.
2. Perfil ativo padrão: **`matheus-brainrot`** (o Matheus edita mais cortes; é o default de toda tarefa).
3. Só use outro perfil se o usuário pedir (“faz no estilo X”, “legenda mais limpa”, “sem highlight”) — e diga qual perfil usou no relatório.
4. Pedido de ajuste numa tarefa (“menor”, “mais junto”, “mais baixo”) = **atualizar este arquivo na hora**, com linha no histórico. Não deixe o valor novo só na conversa.

## Perfil ativo: `matheus-brainrot` (default)

> Edita mais cortes no dia a dia. Densidade sem respiro: cada segundo entrega fala nova, imagem nova ou texto novo (pausa longa = swipe). Padrões que funcionaram: guacamole, aposentadoria, Titanium Jaw (14,67s picotados, B-roll nos beats, boom no início/fim).

### Legendas (valores atuais — aprovados na C7 em 20/12/2026)

| Campo | Valor | Origem |
|---|---|---|
| Tamanho (`fontSize`) | **0,026** | 0,095 estourava → 0,042 “ainda grande” → 0,028 → **0,026 aprovado (“perfeito”)** |
| Espaçamento entre letras (`tracking`) | **0** (sem tracking) | 0,01 ficava “muito separada” → removido |
| Altura (`offsetY` via `clip_transform`) | **0,10** | 0,34 cobria o logo/UI do Shorts → 0,18 → **0,10 aprovado** (perto do peito/mãos, longe da UI) |
| Contorno (`strokeWidth`) | 0,004 | fino, `docs/clipper/estilo-edicao.md` §Legendas (~0,005) |
| Peso/caixa | 800–900, uppercase (`textCase:"upper"`) | idem (peso 900 nas refs) |
| Sombra | ligada (`shadow:true`) | idem |
| Palavra falada | amarelo `#ffd60a`, peso 900, pop 0,12s | destaque ao vivo (antes: legenda toda branca — evolução aprovada na C7) |
| Palavra-chave (keyword) | vermelho `#ff2a2a`, peso 900 | jaw/titanium/manifested/broken/balls/joshua/return/iron/dislocated |
| Já dita / a vir | opacidade 0,55 / 0,92 | fundo legível sem disputar com a falada |
| Bloco | 1–3 palavras, keyword abre bloco novo | ritmo brainrot; frase cortada fecha com reticências |
| Lane | muda (sem áudio) quando os cortes já carregam o áudio do podcast | `estilo-edicao.md` §Legendas (“não desmutar”) |

> Nota de conflito resolvido (datado 20/12/2026): `estilo-edicao.md` diz “legenda embaixo tudo branca, destaque só na manchete”. **Neste ponto, a evolução aprovada na C7 vence a doc antiga**: palavra falada amarela + keyword vermelha é o valor vigente acima. Manchete mantém 1–2 palavras em amarelo (ver Títulos).

### Títulos / manchetes (caixa do topo)

- Caixa branca sólida no topo, texto preto — **não** texto branco gigante sem placa (estoura sobre o rosto). (`estilo-edicao.md` §Manchete)
- 5 manchetes em sequência, cada uma abre pergunta que a próxima responde (não afirmação fechada). 1–2 palavras por manchete em **amarelo**, resto preto.
- Manchete 3–6 pode virar **comentário do Editor** na mesma caixa (`Editor: …`, prefixo vermelho): reação curta e seca no beat certo, ≤12 palavras, inglês falado, sem hashtag, sem pedir nada (`retencao-brainrot.md` §Comentários).
- **6ª manchete = frase final grande**, parada nos últimos ~3s, sem palavra amarela (ou só o fecho) — frase compartilhável, não CTA.
- Posição: topo; nunca sobre a punchline falada (checar colisão na fase 4).

### Enquadramento dos crus (padrão verificado nas timelines do projeto)

- **Scale 1,8 (180%) centralizado é o padrão** dos crus (C2, C4, C7). Só muda quando o rosto do falante está fora do centro — aí reenquadra **1,9–2,13** (C6) ou ajusta `offsetX/offsetY`. Nunca `clip_frame fill` sobre crus nem scale inventado (3,16 esticou o rosto na C8).
- Sem grade/efeito contínuo nos crus por hábito: C1–C6 têm `videoEffects` **vazio** nos crus; só a C7 tem `concat.adjust` (exceção documentada abaixo). Padrão = cru limpo.

### Cortes / ritmo

- Sem respiro pra Short de corte. Corte apertado por jump cuts, cada segundo entregando algo.
- Fim seco (sem cauda de silêncio) para loop colar no começo.

### Áudio / B-roll

- Música sempre baixa sob a fala, fade-out no fim. SFX só nos beats (1 por pico: boom no golpe, swoosh na virada) — nunca parede de som.
- B-roll curto e no beat falado (nome citado = imagem daquele nome); nunca B-roll do oponente errado.
- Logo DC visível o clipe todo. Crédito de transmissão na tela quando a imagem já traz — não apagar.
- **Coração de like (padrão C7, adotado 21/12/2026):** shape `heart` fill `#e22a2a` nos últimos ~0,94s, scale 0,134, offsetX 0,397 / offsetY −0,023 (direita, meio da tela), entrada `zoom-in` 0,353s — replicar nas próximas timelines.
- **Look escurecido de podcast** (contínuo, embutido via `videoEffects`, não layer): `concat.adjust` Saturation −20, Blacks −20, Contrast +10 — cores ~20% mais fechadas e pretos mais vivos, sem virar P&B. **Só no clipe original** (fala/raw do podcast); **nunca no B-roll** — o B-roll sem grade, vivo na tela, cria a quebra de padrão visual que faz o olho parar. Origem: pedido do Matheus na C7 (20/12/2026).

### O que evitar (gosto documentado)

- Hook parado o clipe todo entregando o payoff no frame 0.
- Janela longa do swarm sem aperto (momento é ponto de partida, não corte final).
- Palavra colorida na manchete inteira — destaque é 1–2 palavras.
- Pedir share/like **no vídeo** (CTA só no comentário; no vídeo, pergunta/frase compartilhável).

## Outros estilos (adicionar sem tocar no default)

Novo estilo = **nova seção com o mesmo formato** (nome, quando usar, tabela de legendas, títulos, ritmo, áudio/B-roll, evitar) + uma linha no “Perfil ativo” dizendo quando ele vence. Não edite valores de `matheus-brainrot` para acomodar outro estilo — crie o perfil dele.

Template de perfil (copie e preencha):

```markdown
## Perfil: `<nome-kebab>`
> Quando usar: <frase do usuário que ativa este perfil>

### Legendas
| Campo | Valor | Origem/porquê |
|---|---|---|
| Tamanho (`fontSize`) | | |
| Espaçamento (`tracking`) | | |
| Altura (`offsetY`) | | |
| Falada / keyword | | |
| Bloco | | |

### Títulos / Outros
...
```

## Histórico de ajustes (registre aqui, com motivo)

- 20/12/2026 — Criado `preferencias.md` desacoplado. Legenda C7: fonte 0,095→0,042→0,028→**0,026** (“muito grande”→“ainda grande”→“perfeito”); tracking 0,01→**0** (“muito separada”); altura 0,34→0,18→**0,10** (“fora da altura certa”). Fonte: `docs/clipper/estilo-edicao.md` + `retencao-brainrot.md`.
- 20/12/2026 — Look escurecido (`concat.adjust` −20/−20/+10) aplicado na C7 e registrado como preferência do perfil `matheus-brainrot`: era a única coisa que faltava no vídeo (“cores mais escuras, ~20% diferente”).
- 20/12/2026 — Correção de escopo do look: grade **só no clipe original**, removida dos B-rolls da C7 (5 clipes) — B-roll limpo/vivo = quebra de padrão visual deliberada.
- 20/12/2026 — Enquadramento confirmado nas timelines C1–C7 do DC 002: padrão **scale 1,8 centralizado** nos crus; reenquadro 1,9–2,13 só quando o rosto sai do centro (C6). Grade `concat.adjust` é **exceção da C7**, não padrão de projeto (C1–C6 sem efeitos). Erro que motivou: C8 com `clip_frame fill` + scale 3,16 e grade copiada da C7.
- 21/12/2026 — **C12 Tougher Than Joshua (brainrot v3) aprovado pelo Matheus** (`tl2982` no DC 002, MP4 `c12-tougher-than-joshua-brainrot-v3.mp4`): o que funcionou — (1) **montagem hiper-rápida multi-podcast**: hook do Jake (ep002) + 4 flashes 0,8–0,9s de menção a Joshua (Briggs ×2, Benavidez ×2) ancorados na palavra exata do ASR + payoff do Jake; (2) **legenda palavra-a-palavra** com `words`+`wordLooks` (falada amarelo, keyword vermelho, pop 0,12s, offsetY 0,10); (3) **darkzera** `concat.adjust` (Saturation −1,2/Blacks −1,2/Contrast +1,1) embutido nos 6 raws; (4) **Flicker** contínuo (`concat.flicker`, o brilho da C7) 0–20,2s; (5) só **2 efeitos pontuais** no payoff (zoom-transition 0,2s + flash 0,18s) — sem boom a cada beat; (6) **música** genesis.mp3 a 0,16 sob a fala. Erro registrado: manchetes nasceram com `fontSize` 0,09 (letra gigante, altura 0,205) — corrigido p/ **2,5 no editor = `fontSize` 0,025** na API (altura ~0,0625, igual ao padrão das demais timelines; conferir sempre com `clips_bounds` antes de exportar, nunca de memória).
