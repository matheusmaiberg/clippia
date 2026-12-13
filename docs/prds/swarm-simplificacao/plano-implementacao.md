# Plano de implementação (rev. 4) — Swarm enxuto (só nota, `moments.md`, `simple-plus` + `broll.md`)

**PRD:** `docs/prds/swarm-simplificacao/prd.md` · **Gates:** `docs/prds/swarm-simplificacao/gates.md`
**Regra de execução:** o Opus planeja e revisa (só leitura); o Sonnet executa. Uma fase = um commit (ou poucos), com testes verdes e o gate da fase aprovado antes da próxima. Depois de fase que toca código: `graphify update .`. Comandos sempre `clippia <comando> --compact`.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).
**Nenhuma fase move dados do usuário** em `Cortes\`. Só a F5 e a F7 escrevem lá, e só arquivos novos: `documentos/moments.md` e `cortes/<NNN>/_fontes/<v>/{clip.json,broll.md}`. Só a F10 gasta requisições, com autorização do usuário (Q7).
**Proibido em todas as fases:** rodar `clip-review` ou `gatilhos-approve`; ler ou imprimir `.env`; escrever em `bruto/`; editar `.clippia/` à mão; chamar LLM fora da F10 (os testes usam transporte falso ou o replay).

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com | Ganho |
|---|---|---|---|---|
| 1 | F0 Hotfix do capítulo (`u_start`/`u_end`) | — | — | imediato: o pool volta a cobrir o episódio |
| 2 | F1 Falha não descarta + plano de requisições | F0 | — | imediato: fim do "0 candidatos" silencioso |
| 3 | F2 Pool por código (fichas + heurístico) | F1 | F6 | ≥ 20 momentos a 0 requisição |
| 4 | F3 Lacunas por capítulo; sai `moment_finder` e as janelas | F2 | F4, F6 | −20 chamadas |
| 5 | F4 Nota sem veredito; saem árbitro, portão e bloqueio de saúde | F2 | F3, F6 | só nota; nada bloqueia |
| 6 | F5 `documentos/moments.md` + `--episode all` | F3, F4 | F6 | saída única |
| 7 | F6 Plano de B-roll: formato, cadência e consumo no pré-voo/render | F0 (independente do swarm) | F2-F5 | `broll.md` legível pelo pré-voo |
| 8 | F7 `swarm make --ids` → `simple-plus` + `broll.md` | F5, F6 | — | render do jeito novo |
| 9 | F8 Desinchar (com contrato dos 5 comandos mantidos) | F7 | — | −1 600 linhas |
| 10 | F9 Docs de regra e de arquitetura | F8 | — | docs batem com o código |
| 11 | F10 Medição real (1 run `--fresh`, ~8 req, autorizado) | F9 | — | prova O3/O4/O5 |

A F6 mexe só em `factories/edit/` e não disputa arquivo com F2-F5 (que mexem em `agents/swarm/`), por isso pode correr em paralelo. F3 e F4 mexem em arquivos diferentes (`pool` × `critic`/`runner`), mas ambas mudam o `swarm.json`. Quem fechar por último resolve o conflito nesse arquivo.

---

## F0 — Hotfix do capítulo · P · Sonnet · [muda comportamento]
Entregáveis:
- `candidate_pool.py:119-128`: a faixa do capítulo vem de `idx.span(ch["u_start"], ch["u_end"])` quando o capítulo tem `u_start`/`u_end`; `start`/`end` em segundos só como alternativa. Capítulo sem nenhum dos dois é pulado, com registro em `metrics.capitulos_sem_faixa`.
- Dedupe de janelas idênticas: a mesma faixa `[a, b]` vinda de dois capítulos vira uma janela só.
Arquivos: `app/factories/agents/swarm/agentes/candidate_pool.py`, `app/tests/test_candidate_pool.py`.
Testes (escrever vermelhos antes do conserto):
- `test_capitulos_por_uid_nao_viram_episodio_inteiro`: 2 capítulos só com `u_start`/`u_end` (como o `episode_map/3` real) → toda janela dentro da faixa do seu capítulo; nº de janelas ≤ ⌈dur_cap/45⌉ por capítulo.
- `test_sem_janela_duplicada`: 10 capítulos → nenhuma faixa `[a, b]` repetida.
- Reprodução do run 034338 no replay (`clippia swarm replay --json`): as janelas escolhidas cobrem mais de 2 faixas.
Rollback: `git revert` do commit.
Gate: G0.

## F1 — Falha não descarta + plano de requisições · P · Sonnet · [muda comportamento]
Entregáveis:
- `candidate_pool.run`: antes da 1ª chamada calcula `n_previstas = janelas_1a + 2a_passada` e, se `budget.session + n_previstas > session_limit`, levanta `SystemExit` com a conta ("previstas N, restam M; use --session-limit"). Sem chamada parcial.
- `BudgetExceeded` deixa de ser engolido pelo `except Exception` da janela (`candidate_pool.py:188`): sobe e para a fase.
- Erros de modelo por janela continuam isolados, mas a fase grava `exec.status = "parcial"` e `metrics.janelas_falhas`. O `swarm run` imprime "PARCIAL: N janelas sem resposta" no resumo; com 100 % de falha, sai com código ≠ 0 em vez de "ok".
- `swarm metrics` ganha `removidos` (descartes sem motivo objetivo) e `janelas_falhas`.
- Log do `swarm run`: o `FIM` usa `status: erro` quando houve `ERROR` (corrige o "swarm-run: ok" do log do shannon-briggs).
Arquivos: `agentes/candidate_pool.py`, `runner.py` (resumo/status), `agentes/metrics.py`, `cli.py` (resumo e código de saída), `core/llm_budget.py` (expor `restantes()`), `app/tests/test_candidate_pool.py`, `app/tests/test_swarm_metrics.py`.
Testes: `test_orcamento_insuficiente_para_antes_da_rede` (transporte falso conta 0 chamadas); `test_budget_exceeded_nao_vira_lista_vazia`; `test_falha_total_sai_com_erro`; `test_metrics_removidos`.
Rollback: `git revert`.
Gate: G1.

## F2 — Pool por código · M · Sonnet · [muda comportamento]
Entregáveis:
- Agente novo `agentes/pool.py` (substitui `candidate_pool` no grafo; `candidate_pool.py` fica até a F3). Faz, a 0 requisição:
  (a) fichas `stories[]` → momento (`hook_options[0]` → parte `hook` via `hook.py`; `payoff_uid` → `payoff`; `fit.fit_moment`; consertos do `pregate.Gate`);
  (b) heurístico `moments.heuristic.find_moments(top=K)`, com K = ⌈minutos de fala útil⌉;
  (c) fusão por sobreposição ≥ 50 % das unidades tocadas: fica a de maior `retention.score` e as outras vão para `variantes[]`;
  (d) `code_risks` calculado uma vez sobre o momento final (`critic.code_risks` + `pregate_risks` + `compliance.text_findings`);
  (e) falha objetiva vira risco `nao_renderizavel` (o momento não sai);
  (f) id `m###` estável por sha1 das unidades tocadas, persistido em `runs/<run>/moment_ids.json`.
- Saída `pool/1`: `candidates[]` com `id`, `origem` (`ficha|heuristico|lacuna_llm`), `ch_id`, `ch_title`, `moment` (`moments/1`), `retention`, `pregate`, `code_risks`, `variantes[]`; `lacunas[]`, `lacunas_sem_ia[]`; `metrics` (`por_origem`, `fundidos`, `removidos`, `capitulos_cobertos`, `requisicoes`, `wall_s`).
- `swarm.json`: `pool` entra no lugar de `candidate_pool`; `critic` lê `pool`.
Arquivos: `agentes/pool.py` (novo), `swarm.json`, `agentes/critic.py` (aceitar `pool`), `agentes/metrics.py`, `app/tests/test_swarm_pool.py` (novo), `app/tests/golden/swarm_benavidez/` (fixture `episode_map` já existente).
Testes: `test_pool_fichas_viram_momentos` (17 fichas → ≥ 15 momentos válidos ou anotados); `test_pool_heuristico_recupera_C01_C02` (faixas 169–204 e 115–164 s cobertas ≥ 50 %); `test_pool_funde_e_guarda_variantes`; `test_pool_nao_remove` (`listados + fundidos == gerados`); `test_pool_ids_estaveis` (2 execuções → mesmos ids); `test_pool_zero_requisicao`.
Rollback: `swarm.json` volta a `candidate_pool` (1 linha) + `git revert`.
Gate: G2.

## F3 — Lacunas por capítulo; saem `moment_finder` e as janelas · M · Sonnet · [muda comportamento]
Entregáveis:
- `pool.py`: capítulos (`core.chapters.load`: YouTube → mapa → 120 s) com fala ≥ 20 s e sem momento após a F2 → 1 chamada `ctx.ask("moments_window", "moment_finder", ...)` com o texto do capítulo inteiro (≤ 4 000 tokens; acima disso, divide em 2 metades). `ThreadPoolExecutor(4)`. Raciocínio `off` (já no `routing.json`).
- Plano de requisições (F1) aplicado ao nº de lacunas.
- Falha → `lacunas_sem_ia[]` (capítulo, faixa, motivo); nada removido.
- Ficam de fora do grafo: `moment_finder` e `candidate_pool`. Os arquivos `agentes/moment_finder.py` e `agentes/candidate_pool.py` são apagados; `prompts/moment_finder_v1..v3` vão para `app/prompts/_archive/`.
- `replay.py`: fixtures de janela trocadas por fixtures de lacuna (ou o caso "sem lacuna" a 0 fixture).
Arquivos: `agentes/pool.py`, `swarm.json`, `replay.py`, `app/prompts/index.json`, `app/prompts/_archive/`, `app/tests/test_swarm_lacunas.py` (novo), `app/tests/test_swarm_replay.py`, `app/tests/test_candidate_pool.py` (apagado).
Testes: `test_lacuna_uma_chamada_por_capitulo`; `test_lacuna_falha_vira_anotacao`; `test_sem_lacuna_zero_requisicao`; `test_plano_de_requisicoes_lacunas`; replay verde.
Rollback: `git revert` (os arquivos voltam).
Gate: G3.

## F4 — Nota sem veredito; saem árbitro, portão e bloqueio de saúde · M · Sonnet · [muda comportamento]
Entregáveis:
- `agentes/critic.py` vira `agentes/nota.py` (VERSION 4): lotes de 10, 4 workers, prompt novo `prompts/nota_v1.md` (derivado de `critic_v3`: espectador frio, devolve `{id, nota_viral 0-10, motivo ≤140, riscos[]}`; âncoras por faixa de nota). Sem `verdict`, `aggravate`, `objective_failure` como rejeição, `merge_risks` com árbitro ou rodada 2. Lote que falha → `nota: null`, `sem_nota_ia`.
- Nota final pelo código (`swarm.json params.nota`: `{"desempate": ["retention", "heat"]}`).
- `runner.py`: saem `gate`, `soft_gate`, `approval`, `invalidate_soft_gate_dependents`, `_gate_md`; `transcript_health` grava o veredito e **nunca** para o run (`record_health(..., blocked=False)`); a flag `--ignore-transcript-health` fica aceita e sem efeito (aviso de deprecada).
- `cli.py`: `swarm approve` imprime "portão removido: escolha ids em documentos/moments.md e rode `clippia swarm make --ids`" e sai com 0.
- Saem: `prompts/arbiter_v1..v3`, `critic_v1..v2` (para `_archive/`), a capacidade `swarm_arbiter`.
Arquivos: `agentes/critic.py` → `agentes/nota.py`, `prompts/nota_v1.md` (novo), `prompts/index.json`, `runner.py`, `cli.py`, `swarm.json`, `factories/agents/models/routing.json`, `app/tests/test_swarm_nota.py` (novo), `app/tests/test_swarm_runs.py`, `app/tests/test_swarm_exec.py`.
Testes: `test_nota_sem_veredito` (saída sem `verdict`); `test_nota_lote_falha_mantem_momentos`; `test_nota_ordem_e_desempate`; `test_saude_erro_nao_bloqueia`; `test_approve_avisa_portao_removido`; `Select-String 'aggravate|verdict_do_arbitro|soft_gate' app/factories/agents/swarm` = 0.
Rollback: `git revert`.
Gate: G4.

## F5 — `documentos/moments.md` + `--episode all` · M · Sonnet · [muda comportamento] (escreve arquivo novo em `Cortes\`)
Entregáveis:
- `settings/naming.yaml`: `documentos.moments: "moments.md"`; leitor em `core/settings.py`.
- Agente `agentes/moments_md.py` (substitui `assemble.py`): grava `runs/<run>/moments.json` (`moments/1`, para `clip --run`) e regera `<campanha>/documentos/moments.md` juntando o último run de cada episódio (`runner.latest_run_por_episodio`). Formato exato do PRD §7.3. Escrita atômica. Não sobrescreve arquivo sem a linha `Gerado: … swarm` (sai com ERRO explicando).
- `cli.py swarm run --episode all`: itera `sources.ids(c)`; falha de um episódio vai para o cabeçalho e os outros seguem; sem `--episode` com 2+ lives continua sendo erro (regra dura).
Arquivos: `settings/naming.yaml`, `core/settings.py`, `agentes/moments_md.py` (novo), `agentes/assemble.py` (apagado), `runner.py`, `cli.py`, `swarm.json`, `app/tests/test_swarm_moments_md.py` (novo).
Testes: `test_md_uma_linha_por_momento`; `test_md_ordenado_nota_desc_nulos_no_fim`; `test_md_colunas_sem_vazio`; `test_md_mmss_bate_com_segundos` (±0,5 s); `test_md_nao_sobrescreve_arquivo_do_usuario`; `test_md_junta_episodios`; `test_episode_all_falha_parcial`; `test_caminho_vem_do_settings`.
Rollback: `git revert`; o `moments.md` gerado é arquivo novo e pode ser apagado com OK do usuário.
Gate: G5.

## F6 — Plano de B-roll: formato, cadência e consumo · M · Sonnet · [muda comportamento] (só `simple-plus`)
Entregáveis:
- `factories/edit/broll_reuse.py` (novo, puro, rev. 4/Q8): índice de reuso da biblioteca (`cortes/*/assets/_manifest/*.meta.json` + `assets/`, só leitura) e `rank(ponto, indice, usados_no_clipe) -> candidatos` por palavra-chave, com `src_start` por janela; penaliza repetição só dentro do mesmo clipe; um arquivo pode servir a vários clipes. `broll_plan.to_items` aceita linhas `ok` apontando para arquivos reaproveitados.
- `factories/edit/broll_plan.py` (novo, puro): `parse(md_text) -> list[row]` (tabela do PRD §7.6; erro com nº da linha), `render(rows, header) -> str`, `to_items(rows, assets_dir) -> broll[]` (só `status ok` com arquivo existente), `path(clip_folder, v)` = `_fontes/<v>/broll.md` (via `cliplayout`).
- Receita `recipes/podcasts/simple/plus/recipe.json`, bloco `broll`: `cada_s 5.0` (rev. 4: 5 s de FALA entre um B-roll e o próximo, medido do fim de um ao início do seguinte), `spacing_s 3.0`, `density_cap_s 5.0` (+ `max_s 2.0` explícito). Schema `recipe-1.schema.json` aceita `cada_s`.
- `preflight.py`: `BROLL_CADA_S`/`BROLL_ESPACO_S` passam a padrão; `broll_findings` lê `recipe.broll.cada_s`/`spacing_s`; códigos novos `broll_pendente` (ERRO, lista a busca) e `broll_plano_invalido` (ERRO); ambos entram em `BROLL_TRAVA`.
- `helpers.py:82-89` e `render.py:606`: se a versão tem `broll.md` e o `clip.json` não tem `broll`, usa `broll_plan.to_items` em memória; linhas `pendente` viram findings `broll_pendente`.
- `broll_slots.py`: `params` já lê a receita; ajustar a docstring (sem a fase `broll_planner`).
- Efeito `video.broll.fullscreen@1`: densidade compatível com 12/min para `simple-plus` (via parâmetro da receita, ou `max_per_min` 12 e `min_gap_s` 3). Confirmar antes em `effects/core/conflicts.py` se o valor é aplicado (PRD R6).
Arquivos: `app/factories/edit/broll_plan.py` (novo), `edit/broll_reuse.py` (novo), `edit/preflight.py`, `edit/helpers.py`, `edit/render.py`, `edit/broll_slots.py`, `edit/recipes/podcasts/simple/plus/recipe.json`, `edit/schemas/recipe-1.schema.json`, `effects/lib/video/broll/fullscreen/effect.json`, `app/tests/test_broll_plan.py` (novo), `app/tests/test_broll_reuse.py` (novo), `app/tests/test_broll_trava.py`, `app/tests/test_broll_slots.py`, golden de filtro de `simple/plus` (`tests/golden/recipes/`).
Testes: `test_parse_render_ida_e_volta` (byte-idêntico); `test_parse_linha_ruim_da_erro_com_numero`; `test_to_items_so_ok_com_arquivo`; `test_cadencia_5s_simple_plus` (rev. 4: fala sem B-roll > 5 s entre fim de um e início do próximo → `broll_lacuna`; 2 s de B-roll + 5 s de fala = início a início 7 s passa); `test_reuso_ranking_palavra_chave`; `test_reuso_mesmo_arquivo_varios_clipes`; `test_reuso_penaliza_so_no_mesmo_clipe`; `test_reuso_src_start_distinto`; `test_outras_receitas_mantem_15s`; `test_pendente_trava`; `test_sem_material_nao_cobre`; `test_clip_json_manual_manda`; `test_ignore_broll_libera`; golden de filtro de `simple/plus` sem `broll.md` byte-idêntico ao de hoje; `clippia effects` (validação) sem conflito novo.
Rollback: `git revert` (a receita volta a 15 s).
Gate: G6.

## F7 — `swarm make --ids` → `simple-plus` + `broll.md` · M · Sonnet · [muda comportamento] (escreve `clip.json`/`broll.md` novos em `cortes/`)
Entregáveis:
- `make.py` (`swarm make --ids m003,m007`): lê `runs/<run>/moments.json`; monta o `clip.json` por código (partes, gancho, overlay, `recipe: podcasts/simple/plus`) na pasta `cortes/<NNN Título>/_fontes/<v>/` (`cliplayout`, `creator_ids` → `moment_ids`); qualquer `--recipe` diferente de `simple/plus` = erro.
- Plano de B-roll: `broll_slots.plan` com a cadência da receita → pontos (tempo final, palavra) → 1 chamada `ctx.ask("broll_plan", "broll_plan", ...)` (prompt novo `prompts/broll_plan_v1.md`: para cada ponto, `o que mostrar` + `busca`; IDs de ponto, nunca segundos; raciocínio `off`) → `broll_plan.render` → `_fontes/<v>/broll.md`. Falha do LLM → busca do código + `sem_ia`. Re-execução preserva linhas `ok`/`sem_material`.
- `render --preflight-only`; com `--render`, render + `clip-score` só se o `preflight.md` não tiver ERRO. Resumo em `runs/<run>/RESULTADO.md` (já existe).
- `creator` sai do caminho do `--ids` (continua usado por `swarm post`).
- `routing.json`: capacidade `broll_plan` (Super VL → Lightning, `reasoning: off`, `max_tokens 3000`).
Arquivos: `agents/swarm/make.py`, `agents/swarm/cli.py` (`make --ids`), `edit/broll_plan.py`, `prompts/broll_plan_v1.md` (novo), `prompts/index.json`, `factories/agents/models/routing.json`, `app/tests/test_swarm_make_simple_plus.py` (novo).
Testes (transporte falso): `test_make_ids_gera_clip_simple_plus`; `test_make_recusa_outra_receita`; `test_make_gera_broll_md_cadencia` (40 s → ≥ 5 pontos (rev. 4), nenhum no gancho/emenda); `test_make_broll_llm_falha_usa_busca_do_codigo`; `test_make_preserva_linhas_ok`; `test_make_nao_renderiza_com_broll_pendente`; `test_make_uma_chamada_por_clipe`.
Rollback: `git revert`; arquivos gerados em `cortes/` são novos (versão `<v>` nova) e não sobrescrevem nada.
Gate: G7.

## F8 — Desinchar · G · Sonnet (revisão do Opus antes do merge) · [muda comportamento interno, não a CLI]
**F8.0 — contrato antes de mexer (obrigatório):** `app/tests/test_swarm_contrato_comandos.py` congela, para `swarm post`, `swarm visual-plan`, `swarm visual` (`swarm interludes` saiu na rev. 5, 2026-12-10) e `swarm make --recipes`: (a) `--help` (flags e padrões), (b) saída em disco num caso de replay/transporte falso (nomes de arquivo e chaves do JSON). Sem esse teste verde, o módulo do comando **não** é tocado.
**F8.1 — remoções:**
- Apagar: `agentes/compliance_check.py` (lógica que sobrou já está no `code_risks` do pool), `agentes/rules_reviewer.py` + `prompts/rules_reviewer_v1.md`, `benchmark.py` + `swarm benchmark` (o que importa vai para `metrics`), `swarm migrate-paths`, os 13 apelidos `swarm-*` (após 1 ciclo com aviso, ou já, se o usuário não usa), `fewshot.py` se ficar sem leitor, `fit` como fase.
- `agentes/creator.py`: remover `run()` da fase, rascunhos (`drafts`, `draft_spec`, `preflight_cli`), cards/interlúdios que só a fase usava; manter o que `postpack.py`/`make --recipes` importam (verificado com grep). Consertar `criar_um` só se algum comando mantido o usar.
- `routing.json`: apagar as 12 capacidades órfãs + `moments_discover`, `swarm_arbiter`, `rules_review`; teste que cruza capacidades × código.
- `prompts/`: v1/v2 sem leitor para `app/prompts/_archive/`; `prompts-check` verde.
**F8.2 — cliente LLM:** `llm_setup.make_client(timeout=120)`; cadeia limitada a 2 modelos no `complete_chain`; sai a passada `temperature=0`; `MAX_REPAIRS=1`; circuit breaker só em memória (confirmar antes que nenhum teste dependa do arquivo); `REGRAS.md` injetado só nas capacidades `critic_cold_viewer`/nota (`common.py:59-63` com lista de capacidades).
Arquivos: os listados + `app/tests/test_routing_orfas.py` (novo), `app/tests/test_llm_rate_limit.py`, `app/tests/test_arquitetura.py`.
Testes: F8.0 verde antes e depois, sem mudança no snapshot; `clippia test`; replay verde; contagem de linhas.
Rollback: `git revert` por sub-fase (F8.1 e F8.2 em commits separados).
Gate: G8.
**Estado (2026-12-10): FEITO** em 3 commits (F8.0 contrato, F8.1 remoções, F8.2 cliente). `agentes/swarm` de 7 490 para 5 799 linhas (`Measure-Object -Line`). Contrato de `interludes` congelado por help + assinaturas + chaves do documento (o `run_clip` ponta a ponta exige render/preflight de modelos gerados e não roda em transporte falso); `post`, `visual-plan`, `visual` e `make --recipes` têm também a saída em disco congelada. Também saíram `pool_seed.py` (sem leitor), `metrics`/`benchmark` com fallbacks legados (fixture `metrics_run` trocada por um run v4 gerado do replay) e os 13 apelidos `swarm-*`. O circuit breaker nunca disparava (a contagem zerava a cada chamada) e foi consertado ao torná-lo só de memória.

## F9 — Docs · P · Sonnet
Entregáveis: aplicar a tabela "Docs a ajustar" do PRD §12 (regra `split` (Q1): **feito** nos docs de regra; provedor NVIDIA, qualquer modelo (Q9): **feito** no `AGENTS.md` §2, **restam** `ARCHITECTURE` e template de PRD; seção "Swarm v4"; regras de B-roll de `simple-plus`; `06_swarm/CONTEXT.md` reescrito; roteador de `docs/planejamento/AGENTS.md`; template de PRD; status do PRD v3; docstring do `broll_slots`). Regenerar `architecture.indice.md`. Atualizar `prds.resumo.md` (status deste PRD).
Arquivos: os da tabela §12.
Testes: `python -I docs/planejamento/_tools/indice_check.py`; `python docs/planejamento/_tools/links.py --graph`; grep de `"sai em .split"` e `"10 fases"` = 0.
Rollback: `git revert`.
Gate: G9.
**Estado (2026-12-10): FEITO** (ver §12 do PRD, "Estado em 2026-12-10"). Pendente fora do repo: memória do usuário (`feedback-o-que-funcionou-edicao.md`, `project-recipes-and-naming.md`), só com OK.

## F10 — Medição real · P · Sonnet com OK já dado (Q7)
Entregáveis: 1 execução, e só uma:
`clippia swarm run --campaign david-benavidez --episode benavidez --new --fresh --session-limit 10 --compact`
(~8 requisições previstas; o plano de requisições da F1 aborta antes da rede se passar de 10). Depois: `clippia swarm metrics --campaign david-benavidez --json` e leitura do `documentos/moments.md`. Registrar em `docs/prds/swarm-simplificacao/medicao-F10.md`: parede por fase, requisições, momentos listados, capítulos cobertos, distribuição da nota, comparação com a baseline do PRD §1.2-D. Sem `swarm make --render` (render é decisão do usuário).
Rollback: não se aplica (o run fica em `.clippia/runs/`; o `moments.md` é regerado).
Gate: G10.

## F11 — Correções da auditoria real `ryan-serhant` (rev. 8) e banda de duração por campanha (rev. 9)

Cinco unidades **sequenciais** (um subagente por vez: o provedor devolve 429 com chamadas concorrentes). Detalhe e requisitos no PRD (rev. 8 §13, rev. 9 §14). Nenhuma toca campanha: só o repositório.

### F11.1 — Risco de transcrição por momento
Entregáveis: módulo determinístico `agentes/transcricao.py` com `fala_perdida`, `legenda_corrompida`, `credito_bumper`, `gancho_fora_da_janela`; integrado em `pool.objective_risks`.
Arquivos: `agentes/transcricao.py` (novo), `agentes/common.py`, `agentes/pool.py`, `app/tests/test_swarm_transcricao.py` (novo).
Testes: `app/tests/test_swarm_transcricao.py` (12) + suíte.
Rollback: `git revert`. Gate: G11/G12.
**Estado (2026-12-12): FEITO (rev. 2).** Hits no episódio real: legenda `u0066/u0067/u0079`; créditos `u0114/u0118/u0336/u0337/u0338/u0340`; 0 falso positivo em 690 unidades.

### F11.2 — Gancho repetido anotado, `dur` sempre presente, `score` independente
Entregáveis: `gancho_duplicado` nos dois lados (sem fusão, remoção ou reordenação); `dur` tocada em todo momento; `score` = score do código (a nota fica em `flags.nota`); `moments.md` mostra a duração tocada.
Arquivos: `agentes/pool.py`, `agentes/moments_md.py`, `core/contracts.py`, `app/tests/test_swarm_pool_dedupe.py` (novo).
Testes: `app/tests/test_swarm_pool_dedupe.py` (8) + suíte.
Rollback: `git revert`. Gate: G12.
**Estado (2026-12-12): FEITO (rev. 2).** 1 par real (`m864`×`m774`); falso positivo do crédito do programa (`m066`×`m548`) eliminado pela exigência de ordem (LCS ≥ 80 %) e piso de 3 tokens.

### F11.3 — Calibração mensurável da nota
Entregáveis: `swarm metrics` com a distribuição da nota (`nota_dist`) e a comparação com rótulos humanos (`nota_rotulos`: MAE, top-10 em comum, Spearman) lendo `.clippia/avaliacao/rotulos.jsonl` (só leitura); prompt `nota_v2.md` (escala inteira).
Arquivos: `agentes/metrics.py`, `swarm/cli.py`, `app/prompts/nota_v2.md` (novo), `app/tests/test_swarm_metrics_nota.py` (novo).
Testes: `app/tests/test_swarm_metrics_nota.py` (12) + suíte.
Rollback: `git revert`. Gate: G12.
**Estado (2026-12-12): FEITO.** Medição real das 52 notas: média 4,97 · mediana 4,5 · banda 6–8,5 = 34,6 % · **faixa 9–10 vazia** · 16 distintas · 36 empates. O sha1 novo invalida o cache da nota (R14): o próximo run real gasta requisições.

### F11.4 — Gate de qualidade do top-10 (G11) + docs
Entregáveis: `agentes/topo.py` com 4 checks determinísticos nos 10 primeiros (gancho literal, fala perdida ≤ 20 %, sem crédito, duração na banda); AVISO no `documentos/moments.md` quando falha; bloco `g11` + contagens `dur`/`score` no `metrics.json` (G12); docs (`gates.md`, `ARCHITECTURE.md`, `06_swarm/CONTEXT.md`, índice).
Arquivos: `agentes/topo.py` (novo), `agentes/moments_md.py`, `agentes/metrics.py`, `swarm/cli.py`, `agentes/transcricao.py`, `app/tests/test_swarm_topo.py` (novo), `docs/prds/swarm-simplificacao/gates.md`, `app/ARCHITECTURE.md`, `docs/planejamento/06_swarm/CONTEXT.md`, `docs/planejamento/00_contexto/architecture.indice.md`.
Testes: `app/tests/test_swarm_topo.py` + suíte + `indice_check.py` (exit 0).
Rollback: `git revert`. Gate: G11/G12.
**Estado (2026-12-12): FEITO.** Medição real (run `20261211-003747_swarm`): G11 **PASSA no limite — 8/10**; as duas falhas são de duração (`m842` 76,0 s, `m059` 93,7 s).

### F11.5 — Banda de duração por campanha (rev. 9)
Entregáveis: `campaign_cfg.banda_dur(c)` como fonte única; `contracts.dur_pref(dur, lo, hi, alvo)` com pico no alvo; a banda vale em validação, heurística, mineração, `moments find`, prompt (`DUR_MIN`/`DUR_MAX`/`DUR_RULE`), fingerprint das fases, `fit`, `pregate`, G11 e `metrics`. **Default sem mudança** (25–60 s, alvo 60 = comportamento atual byte a byte).
Arquivos: `core/contracts.py`, `core/campaign_cfg.py`, `core/prompt_store.py`, `factories/moments/{heuristic,mining,cli}.py`, `swarm/agentes/{pool,topo,common,moments_md,fit,pregate,metrics}.py`, `swarm/{runner,cli,dimensionamento}.py`, `app/tests/test_swarm_dur_band.py` (novo), `app/ARCHITECTURE.md`, `docs/planejamento/06_swarm/CONTEXT.md`, `docs/planejamento/00_contexto/architecture.indice.md`.
Testes: `app/tests/test_swarm_dur_band.py` + suíte + `indice_check.py` (exit 0).
Rollback: `git revert`. Gate: G11/G12.
**Estado (2026-12-12): FEITO (rev. 2).** Mecanismo pronto (`banda_dur`, `dur_pref` com alvo, banda em validação/heurística/mineração/prompt/fit/pregate/G11/`metrics`/fingerprint); **nenhuma campanha recebe valor agora** — o comportamento real continua 25–60 s até o usuário escrever as chaves (D20). Medida da rev. 2 no dado real: com banda 25–37, `m864` (43,96 s) é encurtado para **33,08 s** e valida dentro da banda.

### F11.6 — Auditoria de bugs da série F11 (teste vivo + caça de defeitos)
Origem: **teste vivo** (run `20261212-093804_swarm`, campanha `ryan-serhant`, 8 requisições, exit 0) + caça de bugs por subagente sobre o diff da F11 (1 ALTO, 4 MÉDIOS, 6 BAIXOS; **nenhum CRÍTICO**).
Entregáveis (decididos no PRD, §15): (A1) terceiro estado no check de fala perdida do G11 — "não medido" nunca conta como aprovado; (B3) o AVISO distingue "havia menos de 10 para avaliar"; (M1) banda do `metrics.json` no layout legado; (M2) `top10_ia` usa a ordem real da fase `nota`; (M3) faixas de duração da diversidade vêm da banda da campanha; (M4) `moments llm-prepare` renderiza a banda da campanha; (B2) fallback de fala perdida prefere `health["gaps"]`; (B4/B5) `fit` limita (não descarta) os alvos do usuário e o alvo é alcançável quando `dur_alvo == dur_min`; (B1/B6) texto do PRD e `gates.md` corrigidos (prompt `dur_rule` adiado — mudá-lo invalidaria o cache de 13 chamadas).
Arquivos: `swarm/agentes/{transcricao,topo,moments_md,metrics,pool,fit}.py`, `swarm/cli.py`, `factories/moments/{llm,cli}.py`, `app/prompts/moments_v2.md` (novo), `app/tests/test_swarm_*.py`.
Testes: um teste por achado corrigido + suíte (tem de ficar nas **8 falhas pré-existentes**).
Rollback: `git revert`. Gate: G11/G12.
**Estado (2026-12-12): EM CURSO** (correções em subagentes sequenciais: A1+B3 → M1/M2/M3 → M4 → B2/B4/B5).

---

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|
| F0 Hotfix capítulo | P | Sonnet | não | sim | G0 |
| F1 Falha não descarta | P | Sonnet | não | sim | G1 |
| F2 Pool por código | M | Sonnet | não | sim | G2 |
| F3 Lacunas | M | Sonnet | não | sim | G3 |
| F4 Nota, sem portão | M | Sonnet | não | sim | G4 |
| F5 `moments.md` | M | Sonnet | escreve arquivo novo em `documentos/` | sim | G5 |
| F6 Plano de B-roll (edit) | M | Sonnet | não | sim (só `simple-plus`) | G6 |
| F7 `swarm make` simple-plus | M | Sonnet | escreve `clip.json`/`broll.md` novos | sim | G7 |
| F8 Desinchar | G | Sonnet + revisão Opus | não | interno; CLI dos 5 comandos igual | G8 |
| F9 Docs | P | Sonnet | não | não | G9 |
| F10 Medição | P | Sonnet (OK dado) | escreve run e `moments.md` | não | G10 |
| F11.1 Riscos de transcrição | M | subagente (sequencial) | não | só anotação | G11/G12 |
| F11.2 Gancho duplicado + `dur`/`score` | M | subagente (sequencial) | não | anotação + campo | G12 |
| F11.3 Calibração da nota | M | subagente (sequencial) | não | métrica + prompt | G12 |
| F11.4 Gate do top-10 | M | subagente (sequencial) | não | só AVISO | G11/G12 |
| F11.5 Banda de duração | M | subagente (sequencial) | não (config é do usuário) | só se a campanha configurar | G11/G12 |
| F11.6 Auditoria de bugs da F11 | M | subagente (sequencial) | não | só anotação/métrica; G11 passa a avisar quando não mediu | G11/G12 |

Fora do plano, de propósito: download automático de B-roll (regra "sem IA", fonte conferida); migração do `swarm post` para `post.json` (PRD post-json); mudança de modelo ou de transcrição; render automático no `swarm run`; apagar `visual-plan`, `interludes`, `visual`, `post` e `make --recipes` (Q4).
