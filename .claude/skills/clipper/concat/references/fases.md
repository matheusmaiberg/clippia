# Processo em camadas (fases isoladas)

> **Antes das fases 5, 6, 7 e 8 (câmera, look, títulos/elementos, legendas):** ler `preferencias.md` (perfil ativo) — valores vêm de lá, nunca de memória. Ajuste durante uma fase = atualizar `preferencias.md` na hora (com motivo no histórico) e seguir com o valor novo.

## As 9 fases

Ordem que minimiza retrabalho — cada fase só usa o que a anterior congelou. O que muda de um Short para outro é, no geral, **cortes, b-roll e efeitos**; o resto (estrutura de lanes, elementos, look) vem do modelo/perfil e não se reinventa por clipe:

| Fase | Dono | Entrega (saída) | Congela |
|---|---|---|---|
| **1. Brief/modelo** | usuário aprova, agente registra | restrições travadas (música-base, hook, duração-alvo, o que NÃO mexer) + **contrato de lanes** (principal/crus, b-roll única e contígua, música, elementos, legenda) + modelo/template de referência quando existir (`template_list` via MCP) | o contrato |
| **2. Cortes + mapa de palavras** | agente | cortes na lane principal sobre inventário completo (mapa de impacto reconciliado) + tabela `id/lane/in-out/sourceStart/speed`; música só como lane travada (sem ajuste fino); **mapa dry-run** (`gerador_legenda.py`): valida tempos/cobertura e entrega a lista de keywords — andaime das fases 3, 5 e 8, **não** é a legenda aplicada | cortes + mapa fala→tempo/keywords |
| **3. B-roll** | agente | slots conferidos na palavra falada a partir do manifesto/frames (`download-asset`): arquivo distinto por slot, nome citado = imagem daquele nome, **1 lane só, contígua** (consolidar strays antes de congelar) + **quebra tela-cheia obrigatória no podcast-split: ≥3s entre 5–10s do clipe final ilustrando o falado na janela (ex.: dinheiro → b-roll de dinheiro), sai do split e volta ao 50/50** | slots + arquivos |
| **4. Música (ajuste fino)** | agente | cama aparada na duração final, nível medido (≈ −28 LUFS), fade-out — técnica em `musica.md` | música final |
| **5. Efeitos de câmera** | agente | zoom curto de 2–3s (punch) ou push-in por frase ancorado na keyword, **só nos crus visíveis** (nunca sob b-roll em tela cheia — na quebra 5–10s o cru some; no split 50/50 com b-roll embaixo o cru do topo está visível e pode receber): embutido em `videoEffects` + keyframe sobre a escala base do perfil. Por perfil (`preferencias.md`): `matheus-brainrot` admite beat/zoom-pulse; `podcast-split` usa push-in por frase e **rejeita** zoom-pulse | câmera/boosts aplicados |
| **6. Efeitos/look** | agente | polish de imagem independente de timing: grão, escurecer (`concat.adjust`) **só nos crus originais** (nunca no b-roll), embutido no clipe + keyframe (`efeitos.md`) | look aplicado |
| **7. Elementos/títulos** | agente | elementos obrigatórios da campanha (logo/créditos) + engajamento (ex.: coração de like) + manchetes/cards do Editor, nas zonas reservadas do perfil; nunca sobre a punchline falada | textos/timings dos elementos e cards |
| **8. Legendas finais** | agente | aplica o plano **regenerado dos cortes finais** (`captions_add` 1× + `clip_update` por bloco com `content+words+wordLooks` juntos; idempotência de `legendas.md`) — a legenda é folha: depende de tudo, nada visual depende dela | legendas aplicadas |
| **9. Áudio master + QA/export** | agente (usuário confere) | loudnorm medido **no MP4 final** (LUFS ≈ −14 **e** TP ≤ −1 dBTP; estourou TP = dip + reexporte), frames conferidos (inclui colisão legenda×elementos/logo da fase 7), reconciliação final de lanes, export serializado, projeto **fechado** (`notOpen`) | arquivo final |

Por que o mapa vai cedo e a legenda aplicada vai tarde: o slot de b-roll e o zoom de câmera nascem da palavra falada — sem o dry-run da fase 2, ambos são chute; mas aplicar a legenda cedo é retrabalho puro, porque qualquer corte refeito invalida a lane inteira. Câmera (5) depois de b-roll (3): o punch só vale onde o cru está visível. Look (6) é batch independente de timing e pode ir por último entre os efeitos sem invalidar nada.

## Comparar antes de montar (fase 1 → fase 2)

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

**Fechar (`project_close`) é só no fim da tarefa, em handoff ou em gate humano.** **Gate humano é pausa obrigatória:** antes de aguardar a decisão do usuário (ex.: tabelas de comparação da fase 1), `project_save` → `project_close{save:true}` → confirmar `notOpen`; ao retomar, reabrir e seguir do estado salvo. Não se fecha entre fases automáticas de uma execução contínua. Fechar/reabrir a cada fase automática multiplica cache/undo morto/reseleção sem liberar o editor para ninguém. A próxima fase **começa do estado salvo** (não da memória da conversa); em handoff, o snapshot é a entrada — se não bate com o documento, a fase anterior não congelou: volte e congele.

## Regra de invalidação

Mudou a fase **N**? Refaça **N+1 em diante** nos trechos tocados:

- Cortes/mapa (2) → b-roll (3), trim de música (4), câmera (5), âncoras do look (6), timings de elementos (7) e legendas (8) inválidos nos trechos tocados. Refaça a partir de 3 (com o mapa regenerado na 2).
- Só b-roll (3) → câmera (5) reavaliada nos trechos (punch sob b-roll é punch perdido); legendas (8) só se a palavra do punch mudou de lugar — na prática, regenerar o plano na 8 cobre.
- Só música (4) → nada visual invalida; se a duração total mudou, volte à 2.
- Só legenda (8) → **nada upstream invalida** (é folha); refazer só a conferência de colisão da fase 9.

Nunca “conserte por cima” sem declarar qual fase foi reaberta — o relatório diz qual fase reabriu e o que foi refeito.

## Paralelismo: o lock

Duas fases **no mesmo projeto** não rodam juntas: um único `concat.lock`, e o modo `window` nem abre o que está na tela. Paralelo só com **cópia do projeto** (outra pasta), e mesmo assim a seguinte precisa do freeze da anterior — na prática compra pouco. Não prometa paralelo no mesmo projeto.

## Gates (onde parar e revisar)

- **Gate humano:** só no **brief (1)** e no **áudio master/QA/export (9)**. No meio, gate automático: `timeline_read`/`project_get` + `preview_frame` antes de salvar/fechar.
- **Gate de freeze:** fase sem snapshot+save **não está pronta** — a próxima não começa.
- **Gate de inventário (fase 2):** edição estrutural só começa com inventário COMPLETO e só congela com o mapa de impacto reconciliado (todo clip classificado uma vez — MOVE/SPLIT+MOVE/EXTEND/KEEP/NEW; contagens, overlaps e textos conferidos). Leitura filtrada não conta. Procedimento/script: `leitura-timeline.md` §Inventário completo.
- **Gate de lanes (fases 2, 3 e 8):** reconciliar contagem por lane/kind antes/depois de salvar — lane principal sem stray, b-roll em **1 lane contígua** (fase 3), legenda em **1 lane** (fase 8: lane de legenda já existente = abortar e listar ids, nunca `captions_add` por cima). Clip novo sempre nasce já com a lane alvo do contrato da fase 1. Na fase 3 (podcast-split), conferir ainda a **quebra tela-cheia ≥3s entre 5–10s** do clipe final ilustrando o falado na janela.
- **Gate de câmera (fase 5):** punch/zoom só onde o cru está visível — b-roll embaixo no split 50/50 mantém o cru do topo visível (zoom pode); quebra tela-cheia da fase 3 oculta o cru (sem zoom naquele trecho); cadeia `videoEffects` lida inteira, mesclada e relida.
- **Gate de colisão (fases 7 e 9):** elementos/cards nas zonas reservadas do perfil e nunca sobre a punchline falada (fase 7); como a legenda é aplicada depois (8), a colisão real legenda×elementos/logo é conferida com frames na fase 9 — shape/sticker nunca em cima da palavra-chave.

Fase de áudio separada e fase de cor separada continuam fora (YAGNI) como fases próprias de edição: a cama entra travada nos cortes (2), ganha ajuste fino na 4 e só é **medida/masterizada** no MP4 final (9); cor/grade entra no look (6). Para Short de 15–20s, o mínimo que muda o resultado é 1–9 acima.
