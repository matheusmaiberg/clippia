# Processo em camadas (fases isoladas)

## Índice
- As 7 fases (0–6)
- Contrato entre fases (freeze)
- Regra de invalidação
- Paralelismo: o lock
- Gates (onde parar e revisar)

> **Antes da fase 2 (legendas) e da 4 (títulos):** ler `preferencias.md` (perfil ativo) — os valores de gosto vêm de lá, nunca de memória. Pedido de ajuste durante uma fase = atualizar `preferencias.md` na hora (com motivo no histórico) e seguir com o valor novo.

## As 7 fases

Ordem que minimiza retrabalho — cada fase só usa o que a anterior congelou:

| Fase | Dono | Entrega (saída) | Congela |
|---|---|---|---|
| **0. Brief/lock** | usuário aprova, agente registra | restrições travadas: música, hook, duração-alvo, o que NÃO mexer | o contrato |
| **1. Cuts** | agente | estrutura + áudio/música montados sobre inventário completo (mapa de impacto reconciliado) | snapshot da timeline (a verdade) |
| **2. Legendas** | agente | palavra-a-palavra a partir dos cuts congelados; não toca em mais nada | mapa fala→tempo (`words`) |
| **3. B-roll** | agente | slots ancorados na palavra falada (ex.: “jaw”→metal-jaw, “Joshua”→broll-joshua) | posições dos slots |
| **4. Títulos/cards** | agente | editorial; checa colisão com legenda e com a punchline falada | textos + timings dos cards |
| **5. Efeitos** | agente | polish por último: embutido no clipe + keyframe (ver `efeitos.md`) | efeitos aplicados |
| **6. QA/export** | agente (usuário confere) | frames conferidos, export, projeto **fechado** | arquivo final |

Por que legendas antes de b-roll: o slot certo do b-roll vem da palavra falada — sem o mapa da fase 2, b-roll em 2º é chute. E por que efeitos por último: punch/zoom ancoram na palavra e no slot já congelados; efeito cedo demais é retrabalho a cada ajuste de corte.

## Contrato entre fases (freeze)

Cada fase termina **obrigatoriamente** com **freeze leve intra-sessão**:

1. `project_save`.
2. Lista curta de ids mudados + pendências (a fase seguinte é o mesmo agente — snapshot completo só em handoff/gate/nova sessão, quando vira `timeline_read` legível).

Snapshot completo (`timeline_read` agrupado) é para handoff entre sessões/agentes, não dump por fase num Short de 15–20s.

**Fechar (`project_close`) é só no fim da tarefa, em handoff ou em gate humano.** Fechar/reabrir a cada fase multiplica os riscos de cache/undo morto/reseleção de timeline sem liberar o editor para ninguém (a fase seguinte reabre em seguida). O freeze que importa é snapshot + save + conferência.

A próxima fase **começa do estado salvo** (não da memória da conversa). Em handoff, o snapshot completo é a entrada — se não bate com o documento, a fase anterior não congelou: volte e congele antes de seguir.

## Regra de invalidação

Mudou a fase **N**? Refaça **N+1 em diante**. Exemplos:

- Mexeu em cuts (fase 1) → legendas (2), b-roll (3), títulos (4) e efeitos (5) estão inválidos nos trechos tocados. Refaça a partir de 2.
- Mexeu só em legenda (2) → b-roll (3) pode precisar de reâncora nos blocos tocados; títulos/efeitos só se a palavra do punch mudou.

Nunca “conserte por cima” sem declarar qual fase foi reaberta — o relatório diz qual fase reabriu e o que foi refeito.

## Paralelismo: o lock

Duas fases **no mesmo projeto** não rodam juntas: o projeto tem um único `concat.lock` e o MCP em modo `window` nem abre o que está na sua tela. Sequencial é o padrão.

Paralelo só com **cópia do projeto** (outra pasta), e mesmo assim a fase seguinte precisa do freeze da anterior — na prática, paralelismo aqui compra pouco. Não prometa paralelo no mesmo projeto.

## Gates (onde parar e revisar)

- **Gate humano:** só no **brief (0)** e no **QA/export (6)**. No meio, gate automático: conferir `timeline_read`/`project_get` + `preview_frame` antes de salvar/fechar.
- **Gate de freeze:** fase sem snapshot+save **não está pronta** — a próxima não começa. (Close entre fases não é gate; ver contrato acima.)
- **Gate de inventário (fase 1):** edição estrutural (inserir/mover/splitar/ripple/apagar) só começa com inventário COMPLETO da timeline e só congela com o mapa de impacto reconciliado pós-edição (todo clip classificado uma vez — MOVE/SPLIT+MOVE/EXTEND/KEEP/NEW; contagens por lane/kind, overlaps e textos de legenda conferidos). Leitura filtrada (`--janela`/`--refs`) não conta como inventário. Procedimento e script: `leitura-timeline.md` §Inventário completo.
- **Gate de colisão (fase 4):** card não sobrepõe legenda nem punchline falada; shape/sticker nunca em cima da palavra-chave.

Fase de áudio separada e fase de cor separada ficam de fora (YAGNI): áudio trava junto aos cuts (1); cor/grade entra em efeitos (5). Para Short de 15–20s, mais que isso vira burocracia — o mínimo que muda o resultado é 0–6 acima.
