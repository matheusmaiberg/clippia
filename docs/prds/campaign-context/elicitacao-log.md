# Log de elicitação — Contexto de campanha

Métodos aplicados pelo planejador (Opus) sobre o rascunho do usuário, sem invocar a skill `elicitacao` (aplicação manual, registrada aqui para auditoria). Evidência medida com scripts de leitura no scratchpad da sessão (nada escrito nas campanhas).

| # | Método | Achado | Decisão no PRD |
|---|---|---|---|
| E1 | Pre-mortem ("o agente seguiu o checklist e cortou o trecho errado") | Os 13 runs do Benavidez usam `benavidez.v1.json`; só 44/399 unidades mantêm o tempo; `clip --moment` resolve unidades no índice atual | dedup e identidade em **segundos**; aviso `runs_transcricao_velha`; comando sugerido sempre `--segs` (§7.4.3, §7.13); achado colateral P4 |
| E2 | Pre-mortem ("o agente rodou o comando sugerido e quebrou") | `moments.json` do swarm é sobrescrito pelo envelope da fase | aviso `moments_json_sobrescrito`; `--moment` nunca é sugerido; achado colateral P3 |
| E3 | Red team no "id estável (run+id)" | ids `k001` repetem entre runs e mudam de nome dentro do run (`k`/`m`/`m`) | âncora = primeiro registro na ordem cronológica, `M##` só apelido; estabilidade provada por prefixo (§7.4.4) |
| E4 | Tree of Thoughts no limiar de dedup | IoU instável (24→34 no Benavidez); ligação simples encadeia vizinhos (shannon 23 a 0,5, "Foreman" 0,52) | ligação completa, `|A∩B|/min`, 0,6 = topo do patamar 0,4-0,6 nas duas campanhas |
| E5 | Red team no "md com data de geração" | data no corpo quebra "mesma entrada ⇒ mesmos bytes" | `dados_ate` lido do conteúdo; sem relógio no `.md`; avisos de relógio só no stdout |
| E6 | Pre-mortem ("gerou e apagou o checklist que o usuário escreveu") | `documentos/` é do usuário | marcador na 1ª linha; sem marcador = não sobrescreve (RF4) |
| E7 | Red team no `--campaign shannon-briggs` | o apelido resolve para `content/` legado; `documentos` legado = raiz | legado só imprime (RF3); G5.5 |
| E8 | Round table com a restrição "tudo desacoplado" | `status` importa `edit.review` e `transcript_health` (que grava); `stage_key` precisa do spec de `factories.stages` | portas de leitura próprias + testes de contrato; units atual pelo `source_sha1` do cache (D9, D11) |
| E9 | Critique and refine nas etapas | etapas como `if` no código viram o `status` de hoje (P6) | `etapas.yaml` com vocabulário fechado; G-ETAPA prova que etapa nova não toca `.py` |
| E10 | Red team em R1 do effects-library | o próximo comando pode mandar a IA aprovar | `quem: usuario` obrigatório para `clip-review`, `gatilhos-approve`, `swarm-approve`, `download-episode`, `campaign-tracking` (G3.4) |

Descartados: checklist à mão (apodrece), `CONTEXT.md` único (custo de leitura), SQLite (segundo estado), só stdout (subagente sem shell não lê). Pontuação em PRD §6.
