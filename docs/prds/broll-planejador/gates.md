# Gates — PRD Planejador único de B-roll

## G0 — Caracterização (F0)

- [ ] Cada eixo da matriz §7.2 do PRD tem fixture com saída de A **e** de B registrada (teste).
- [ ] Hipótese R2 (`overrides`) confirmada ou refutada com teste nomeado.

## G1 — Split sem mudança (F1)

- [ ] `test_broll_plano_golden` byte-idêntico (nenhum golden regenerado nesta fase).
- [ ] `test_broll_plan`, `test_broll_slots`, `test_broll_reuse`, `test_swarm_make_simple_plus` verdes.
- [ ] `montar_plano_broll` executável em teste sem `Campaign` real (índice/gatilhos/textos injetados).

## G2 — Planejador único (F2)

- [ ] Pré-voo e plano chamam **o mesmo** planejador (grep: `slots.plan`/`select` sem chamador de produção).
- [ ] Trocar `cada_s` da receita invalida o plano anterior (teste RF3).
- [ ] Linha `ok` preservada só com `fim` conferido + arquivo válido; perda vira aviso no cabeçalho (teste RF4).
- [ ] Diff do golden revisado: cada linha alterada corresponde a um eixo da matriz.

## G3 — Lotes de IA (F3)

- [ ] `BudgetExceeded` num lote ⇒ linhas do lote `[sem_ia]`, clipe **não** falha (teste com `ask` falso).
- [ ] `requisicoes_llm` reportado = nº de lotes executados.

## G4 — Arquitetura/compat

- [ ] Formato `broll.md` inalterado (`parse_doc(render(rows))` round-trip idêntico — teste existente).
- [ ] `to_items` com campos novos não quebra consumidores (spec antigo/devido verde).
- [ ] Nenhum import novo de `swarm` dentro de `edit`; shims de import preservados.
