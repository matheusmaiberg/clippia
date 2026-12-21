# Gates — montagem eficiente no Concat

| Gate | Fase | Critério |
|---|---|---|
| G1.1 | F1 | Leitura filtrada devolve só clips da ativa (sem dump de mídia) |
| G1.2 | F1 | Montagem sem close/open intermediário (1 open, 1 select) |
| G1.3 | F1 | Backup `project.concat.bak-<data-hora>` criado antes de editar timeline nova |
| G1.4 | F1 | Assert nome+id+duração da timeline ativa antes de qualquer export |
| G2.1 | F2 | Script gera legendas com `words`+`wordLooks` (falada amarela, keyword vermelha) |
| G2.2 | F2 | Tempos corrigidos por `speed` (bloco no instante da palavra) |
| G3.1 | F3 | Conferência por frame do MP4 em 3 instantes (não só preview) |
| G3.2 | F3 | Subagente revisor devolve desvios ou “aprovado” antes da entrega |
| G3.3 | F3 | Projeto fechado (lock liberado) e reportado com caminho |
