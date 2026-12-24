# Processo em camadas (fases isoladas)

> **Antes da fase 2 (legendas) e da 4 (títulos):** ler `preferencias.md` (perfil ativo) — valores vêm de lá, nunca de memória. Ajuste durante uma fase = atualizar `preferencias.md` na hora (com motivo no histórico) e seguir com o valor novo.

## As 7 fases

Ordem que minimiza retrabalho — cada fase só usa o que a anterior congelou:

| Fase | Dono | Entrega (saída) | Congela |
|---|---|---|---|
| **0. Brief/lock** | usuário aprova, agente registra | restrições travadas: música, hook, duração-alvo, o que NÃO mexer | o contrato |
| **1. Cuts** | agente | estrutura + áudio/música sobre inventário completo (mapa de impacto reconciliado) | snapshot da timeline (a verdade) |
| **2. Legendas** | agente | palavra-a-palavra a partir dos cuts congelados; não toca em mais nada | mapa fala→tempo (`words`) |
| **3. B-roll** | agente | slots ancorados na palavra falada (nome citado = imagem daquele nome) | slots + arquivos |
| **4. Títulos/cards** | agente | editorial; checa colisão com legenda e com a punchline falada | textos + timings dos cards |
| **5. Efeitos** | agente | polish por último: embutido no clipe + keyframe (`efeitos.md`) | efeitos aplicados |
| **6. QA/export** | agente (usuário confere) | frames conferidos, export, projeto **fechado** | arquivo final |

Por que legendas antes de b-roll: o slot certo vem da palavra falada — sem o mapa da fase 2, b-roll em 2º é chute. Efeitos por último: punch/zoom ancoram na palavra e no slot já congelados.

## Comparar antes de montar (fase 0 → fase 1)

Quando houver **≥2 ordens de frases, trechos ou versões plausíveis**, **não monte ainda**: apresente **uma tabela por alternativa** e só execute a escolhida (ou a mistura que o usuário pedir).

Formato obrigatório de cada tabela: colunas `N | tempo ini–fim | frase` (tempo na timeline montada), última linha **Total**. Hook travado pelo brief = **mesma 1ª frase em todas** (só o meio se rearranja). Feche com **1 linha** de recomendação e **pare para aguardar a escolha** — não monte junto.

```markdown
### Alternativa A — <nome curto>
| N | tempo | frase |
|---|---|---|
| 1 | 0.00–1.24 | I'm probably on the spectrum. |
| 2 | 1.24–5.12 | … |
| Total | 0.00–21.90 | |

### Alternativa B — <nome curto>
| N | tempo | frase |
|---|---|---|
| 1 | 0.00–1.24 | I'm probably on the spectrum. |
| … | … | … |
| Total | 0.00–22.40 | |

Recomendo a A porque <motivo de uma linha>.
```

Sem alternativa plausível: monte direto, **sem tabela** e sem reabrir comparação a cada ajuste. Depois que o usuário escolhe, montar direto (C15 Autism, 22/12/2026: usuário aprovou o formato e escolheu “I'm probably on the spectrum” como 1ª frase).

## Contrato entre fases (freeze)

Cada fase termina com **freeze leve intra-sessão**:

1. `project_save`.
2. Lista curta de ids mudados + pendências (fase seguinte é o mesmo agente; snapshot completo só em handoff/gate/nova sessão).

**Fechar (`project_close`) é só no fim da tarefa, em handoff ou em gate humano.** Fechar/reabrir a cada fase multiplica cache/undo morto/reseleção sem liberar o editor para ninguém. A próxima fase **começa do estado salvo** (não da memória da conversa); em handoff, o snapshot é a entrada — se não bate com o documento, a fase anterior não congelou: volte e congele.

## Regra de invalidação

Mudou a fase **N**? Refaça **N+1 em diante** nos trechos tocados:

- Cuts (1) → legendas (2), b-roll (3), títulos (4), efeitos (5) inválidos nos trechos tocados. Refaça a partir de 2.
- Só legenda (2) → b-roll (3) pode precisar de reâncora nos blocos tocados; títulos/efeitos só se a palavra do punch mudou.

Nunca “conserte por cima” sem declarar qual fase foi reaberta — o relatório diz qual fase reabriu e o que foi refeito.

## Paralelismo: o lock

Duas fases **no mesmo projeto** não rodam juntas: um único `concat.lock`, e o modo `window` nem abre o que está na tela. Paralelo só com **cópia do projeto** (outra pasta), e mesmo assim a seguinte precisa do freeze da anterior — na prática compra pouco. Não prometa paralelo no mesmo projeto.

## Gates (onde parar e revisar)

- **Gate humano:** só no **brief (0)** e no **QA/export (6)**. No meio, gate automático: `timeline_read`/`project_get` + `preview_frame` antes de salvar/fechar.
- **Gate de freeze:** fase sem snapshot+save **não está pronta** — a próxima não começa.
- **Gate de inventário (fase 1):** edição estrutural só começa com inventário COMPLETO e só congela com o mapa de impacto reconciliado (todo clip classificado uma vez — MOVE/SPLIT+MOVE/EXTEND/KEEP/NEW; contagens, overlaps e textos conferidos). Leitura filtrada não conta. Procedimento/script: `leitura-timeline.md` §Inventário completo.
- **Gate de colisão (fase 4):** card não sobrepõe legenda nem punchline falada; shape/sticker nunca em cima da palavra-chave.

Fase de áudio separada e fase de cor separada ficam de fora (YAGNI): áudio trava junto aos cuts (1); cor/grade entra em efeitos (5). Para Short de 15–20s, o mínimo que muda o resultado é 0–6 acima.
