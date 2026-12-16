# Gates — PRD Integração spec × plano × camada

## G0 — Quick-wins (F0)

- [ ] Mutar `arquivo`/`src_start`/`status` no `broll.md` entre execuções ⇒ `render_key` muda e re-renderiza (teste; falha hoje).
- [ ] Sem mutação, a 2ª execução continua cacheada (teste existente de cache segue verde).
- [ ] Receita fixture com `max_s` ≠ 2,0: pré-voo e render aceitam o mesmo teto (teste); nenhum literal `2.0` de teto resta em `render.py`.

## G1 — Integração única (F1)

- [ ] `spec_efetivo` é o único lugar da precedência (grep: nenhum outro consumidor compara `spec.broll` × plano por conta própria).
- [ ] Spec com broll manual autoral: comportamento conforme Q1, com AVISO `broll_plano_ignorado` preservado quando o manual vence.
- [ ] Broll **preservado** pelo `montar` (sem origem) não trunfa o plano (teste de regressão de P2).
- [ ] Modo pré-voo: nenhum `SystemExit` escapa (tudo vira achado); modo render: inválido aborta com mensagem nomeada.

## G2 — Params único (F2)

- [ ] Planner, `broll_findings` e render produzem o mesmo teto/cadência para a mesma receita (teste parametrizado com 2 receitas reais: `cada=5` e `cada=17`).
- [ ] Teste de consistência do `effect.json` verde.

## G3 — Camada única (F3) — FECHADO (issue #42)

- [x] Paridade efeito×inline provada (filtros + inputs; comando ffmpeg idêntico ⇒ frames idênticos) **antes** da remoção; golden `_stress__speed115_broll_music_sfx` revisado (só o `setpts` do B-roll mudou, alinhado ao inline).
- [x] Efeito devolvendo <2 filtros falha com ERRO nomeado (teste), nunca cai em silêncio para inline inexistente.
- [x] Item com `asset:` cru ou path relativo ao graph ⇒ ERRO de contrato (teste, incl. `C:/...`).
- [x] Suítes `test_graph_broll_music`, `test_effects_broll*`, `test_layers_receitas` verdes (esta última só se o WIP alheio tiver sido resolvido pelo dono — ver PRD-1/F0).

## G4 — Compatibilidade geral

- [ ] Formatos `broll.md`/`clip.json` inalterados; códigos de achado e `--ignore-broll` preservados.
- [ ] `clippia test` sem escrita fora de temp (listagem antes/depois).
