# Gates — Swarm enxuto (só nota, `moments.md`, `simple-plus` + `broll.md`)

**PRD:** `docs/prds/swarm-simplificacao/prd.md` · **Plano:** `docs/prds/swarm-simplificacao/plano-implementacao.md`
Cada gate é objetivo: um comando ou uma contagem, com critério de passa/falha. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando> --compact`. Os testes rodam com transporte falso ou replay (0 requisição), salvo a G10.

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falha nova (as 2 antigas, `prompt_moments_sha1` e `vendor_gsap`, só podem cair, nunca aumentar) |
| GG2 | Nada escrito fora do lugar | sha1 de `bruto/` e `content/` antes/depois; `git status` limpo fora dos arquivos da fase | idênticos |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Nenhuma flag muda diretório | revisão das flags novas (`--episode all`, `--ids`) | caminhos só de `settings/*.yaml` |
| GG5 | 0 requisição fora da G10 | `clippia llm-budget --campaign david-benavidez` antes/depois da fase | contador do dia igual |
| GG6 | Replay verde | `clippia swarm replay --json` | exit 0, 0 requisição |

## G0 — Hotfix do capítulo

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | Janela dentro do capítulo | `test_capitulos_por_uid_nao_viram_episodio_inteiro` | verde (e vermelho antes do conserto, conferido no commit anterior) |
| G0.2 | Sem janela duplicada | `test_sem_janela_duplicada` | verde |
| G0.3 | Benavidez: nº de janelas | pool sobre o `episode_map.json` do run 034338 (teste com fixture) | ≤ 40 (hoje 330) e ≥ 8 faixas distintas (hoje 2) |

## G1 — Falha não descarta

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.1 | Orçamento curto para antes da rede | `test_orcamento_insuficiente_para_antes_da_rede` | 0 chamadas no transporte falso; mensagem com "previstas" e "restam" |
| G1.2 | `BudgetExceeded` não vira `[]` | `test_budget_exceeded_nao_vira_lista_vazia` | exceção sobe; fase não grava "fresh" com 0 candidatos |
| G1.3 | Falha total = erro | `test_falha_total_sai_com_erro` | código de saída ≠ 0; log `FIM` com `status: erro` |
| G1.4 | Métrica | `test_metrics_removidos` | `removidos` e `janelas_falhas` presentes |

## G2 — Pool por código

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2.1 | Quantidade | `test_pool_fichas_viram_momentos` + pool sobre a fixture Benavidez | ≥ 20 momentos listados |
| G2.2 | Ouro mínimo | `test_pool_heuristico_recupera_C01_C02` | 169–204 s e 115–164 s cobertos ≥ 50 % |
| G2.3 | Nada removido | `test_pool_nao_remove` | `listados + fundidos == gerados`; `removidos == 0` |
| G2.4 | IDs estáveis | `test_pool_ids_estaveis` | 2 execuções → mesmos `m###` |
| G2.5 | 0 requisição | `test_pool_zero_requisicao` | transporte falso com 0 chamadas |
| G2.6 | Cobertura | métrica do pool na fixture | ≥ 15/20 capítulos do YouTube (o restante vai para as lacunas da F3) |

## G3 — Lacunas

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3.1 | 1 chamada por capítulo sem momento | `test_lacuna_uma_chamada_por_capitulo` | nº de chamadas == nº de lacunas |
| G3.2 | Falha vira anotação | `test_lacuna_falha_vira_anotacao` | `lacunas_sem_ia` preenchido; momentos do código intactos |
| G3.3 | Sem lacuna, sem rede | `test_sem_lacuna_zero_requisicao` | 0 chamadas |
| G3.4 | Código antigo fora | `Test-Path agentes/moment_finder.py, agentes/candidate_pool.py` | ambos `False`; `swarm.json` sem os ids |
| G3.5 | Cobertura com lacunas | fixture Benavidez + transporte falso que devolve 1 momento por lacuna | ≥ 17/20 capítulos |

## G4 — Nota, sem portão

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G4.1 | Sem veredito | `test_nota_sem_veredito`; `Select-String -Path app/factories/agents/swarm -Pattern 'aggravate\|verdict_do_arbitro\|soft_gate\|bloqueia_render' -Recurse` | verde; 0 ocorrências |
| G4.2 | Lote que falha não remove | `test_nota_lote_falha_mantem_momentos` | momentos com `nota: null` + `sem_nota_ia` |
| G4.3 | Ordem | `test_nota_ordem_e_desempate` | nota desc, nulos no fim, empate pela retenção |
| G4.4 | Saúde não bloqueia | `test_saude_erro_nao_bloqueia` | `run.json.health.blocked == false` com `status: erro`; AVISO impresso |
| G4.5 | `approve` | `test_approve_avisa_portao_removido` | exit 0 e mensagem com `swarm make --ids` |
| G4.6 | Chamadas | contagem no replay (25 momentos) | nota = 3 chamadas |

## G5 — `documentos/moments.md`

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G5.1 | Existe e é completo | `test_md_uma_linha_por_momento` | linhas da tabela == `metrics.listados`; cabeçalho com totais iguais às métricas |
| G5.2 | Ordenado | `test_md_ordenado_nota_desc_nulos_no_fim` | verde |
| G5.3 | Colunas | `test_md_colunas_sem_vazio` | 11 colunas em toda linha; nenhuma célula vazia (`—` quando não há valor) |
| G5.4 | Tempos | `test_md_mmss_bate_com_segundos` | `mm:ss` == `moments.json` ± 0,5 s |
| G5.5 | Não pisa no usuário | `test_md_nao_sobrescreve_arquivo_do_usuario` | arquivo sem `Gerado: … swarm` intacto (sha1); ERRO explicativo |
| G5.6 | Episódios | `test_md_junta_episodios`, `test_episode_all_falha_parcial` | 2 episódios no arquivo; falha de 1 no cabeçalho, o outro listado |
| G5.7 | Caminho | `test_caminho_vem_do_settings` | `documentos.moments` lido de `settings/naming.yaml` |
| G5.8 | Atômico | teste com falha simulada no meio da escrita | arquivo anterior intacto; nenhum `.tmp` sobra |

## G6 — Plano de B-roll (edit)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G6.1 | Formato ida e volta | `test_parse_render_ida_e_volta` | byte-idêntico |
| G6.2 | Linha ruim | `test_parse_linha_ruim_da_erro_com_numero` | ERRO `broll_plano_invalido` com o nº da linha |
| G6.3 | Cadência 5 s em `simple-plus` | `test_cadencia_5s_simple_plus` | rev. 4: > 5 s de fala entre o fim de um B-roll e o início do próximo → `broll_lacuna`; 2 s + 5 s de fala passa |
| G6.9 | Reuso da biblioteca | `test_reuso_ranking_palavra_chave`, `test_reuso_mesmo_arquivo_varios_clipes`, `test_reuso_penaliza_so_no_mesmo_clipe`, `test_reuso_src_start_distinto` | verde |
| G6.4 | Outras receitas iguais | `test_outras_receitas_mantem_15s` + goldens de filtro de `tests/golden/recipes/` | verde; goldens byte-idênticos |
| G6.5 | Trava por falta de material | `test_pendente_trava`, `test_sem_material_nao_cobre` | ERRO `broll_pendente`/`broll_lacuna`; render não roda |
| G6.6 | Liberação | `test_ignore_broll_libera` | só `--ignore-broll` libera; `--ignore-preflight` não |
| G6.7 | `clip.json` manual manda | `test_clip_json_manual_manda` | com `broll` no `clip.json`, o `broll.md` é ignorado (AVISO) |
| G6.8 | Efeitos | validação de efeitos (`clippia effects index` + teste de conflitos) | 0 conflito novo de densidade para `simple-plus` |

## G7 — `swarm make --ids` → `simple-plus`

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G7.1 | Receita | `test_make_ids_gera_clip_simple_plus`, `test_make_recusa_outra_receita` | `clip.json.recipe == "podcasts/simple/plus"`; outra receita → exit ≠ 0 |
| G7.2 | Plano gerado | `test_make_gera_broll_md_cadencia` | `_fontes/<v>/broll.md` existe; clipe de 40 s → ≥ 5 pontos (rev. 4: 5 s de fala + ≤ 2 s de B-roll); 0 ponto no gancho, nas emendas ou no último 1 s |
| G7.3 | Degradação | `test_make_broll_llm_falha_usa_busca_do_codigo` | todas as linhas com `busca` preenchida e `sem_ia` |
| G7.4 | Re-execução | `test_make_preserva_linhas_ok` | linhas `ok`/`sem_material` iguais (sha1 da linha) |
| G7.5 | Trava | `test_make_nao_renderiza_com_broll_pendente` | sem MP4; `preflight.md` com `broll_pendente` |
| G7.6 | Custo | `test_make_uma_chamada_por_clipe` | 1 chamada `broll_plan` por clipe; 0 do `creator` |
| G7.7 | Nada sobrescrito | sha1 de `cortes/` antes/depois (fixture) | só arquivos novos em `_fontes/<v>/` de versão nova |

## G8 — Desinchar

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G8.1 | Contrato dos 5 comandos | `test_swarm_contrato_comandos.py` (F8.0) antes e depois | verde nos dois momentos; snapshot sem diff |
| G8.2 | Tamanho | `(Get-ChildItem -Recurse app/factories/agents/swarm -Include *.py \| Get-Content \| Measure-Object -Line).Lines` | ≤ 5 800 (hoje 7 361) |
| G8.3 | Capacidades órfãs | `test_routing_orfas.py` | 0 capacidade sem referência em `app/**/*.py` |
| G8.4 | Prompts | `clippia prompts-check` | 0 ERRO; v1/v2 sem leitor em `app/prompts/_archive/` |
| G8.5 | Cliente LLM | `test_llm_rate_limit.py` + teste novo de cadeia | timeout 120 s; ≤ 2 modelos por cadeia; sem passada `temperature=0` |
| G8.6 | `REGRAS.md` | teste do `Ctx.ask` | só a capacidade da nota recebe o `REGRAS.md` |
| G8.7 | Camadas | `test_arquitetura.py` | verde |

## G9 — Docs

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G9.1 | Regra `split` removida | `Select-String -Path AGENTS.md,CLAUDE.md,app/ARCHITECTURE.md,.claude/skills/clippia/SKILL.md -Pattern 'sai em .split\|Padrão .split'` | 0 ocorrências |
| G9.2 | Provedor | `AGENTS.md` §2 e ARCHITECTURE "IA passo 1" | citam NVIDIA direto como padrão |
| G9.3 | Índice | `python -I docs/planejamento/_tools/indice_check.py` | exit 0 |
| G9.4 | Links | `python docs/planejamento/_tools/links.py --graph` | 0 link quebrado |
| G9.5 | Swarm descrito | `docs/planejamento/06_swarm/CONTEXT.md` | sem "10 fases", qwen, llama, deepseek, `budget_usd` |

## G10 — Medição real (autorizada pelo usuário, Q7)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G10.1 | Uma execução só, dentro do autorizado | `run.json` + `clippia swarm metrics --campaign david-benavidez --json` | exatamente 1 run `--fresh`; requisições de rede ≤ 10 (meta ~8) |
| G10.2 | Parede | soma de `exec.wall_s_real` das fases | ≤ 600 s (baseline: ≈ 1 200 s até o portão para 2 momentos) |
| G10.3 | Momentos | `metrics.listados` e linhas do `documentos/moments.md` | ≥ 20; iguais entre si |
| G10.4 | Nada removido | `metrics.removidos` | 0 |
| G10.5 | Cobertura | `metrics.capitulos_cobertos` | ≥ 17/20 |
| G10.6 | Registro | `docs/prds/swarm-simplificacao/medicao-F10.md` | tabela fase × parede × requisições + comparação com a baseline do PRD §1.2-D |
| G10.7 | Não renderizou | listagem de `cortes/` antes/depois | 0 MP4 novo |

## G11 — qualidade do top-10 (mede e avisa; nunca reprova)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G11.1 | Top-10 da nota | `agentes/topo.py::avaliar` sobre os 10 primeiros momentos em ordem de nota | 10 momentos avaliados; cada um recebe os 4 checks |
| G11.2 | Gancho literal | `transcricao.riscos_gancho_fora_da_janela` nas unidades tocadas | cada avaliado recebe veredito `gancho_literal`; a função do risco é a fonte única |
| G11.3 | Fala perdida | `transcricao.fala_perdida_na_janela` + `core.transcript_health.load` (0 requisição) | cada avaliado recebe veredito `fala_perdida`; passa quando a perda é ≤ 20 % da duração tocada |
| G11.4 | Sem crédito/rodapé | `transcricao.riscos_credito_bumper` nas unidades tocadas | cada avaliado recebe veredito `sem_credito`; a função do risco é a fonte única |
| G11.5 | Duração tocada | `core.contracts.parts_duration` (com `parts`) ou `dur`/`end - start` (contígua), limites da **banda da campanha** (`core.campaign_cfg.banda_dur`; padrão 25–60 s) | cada avaliado recebe veredito `duracao`; passa dentro da banda (padrão: 25 a 60 s) |
| G11.6 | Placar do gate | bloco `g11` de `metrics.json` e linha `G11 <episódio>` no cabeçalho de `documentos/moments.md` | **PASSA** se ≥ 8 dos 10 passaram os 4 checks; se não, a linha começa com `AVISO` e traz os ids + checks que falharam. *Com menos de 10 momentos para avaliar, o AVISO diz que não havia 10 para avaliar (não é "topo ruim") — rev. 9, B3* |
| G11.7 | Gate não veta | comparar o `moments.json` antes/depois e o exit code do run | 0 momento removido/reordenado; run continua válido (não vira erro) |
| G11.8 | Fala perdida **medida** (rev. 9, A1) | `g11.fala_perdida_medido` no `metrics.json` + o AVISO de "não medida" no `moments.md` | a saúde da transcrição está disponível **ou** o check aparece como `n/a` com aviso — o gate **nunca** reporta "passou" sem ter medido |

## G12 — métricas de calibração e sanidade

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G12.1 | Distribuição da nota | `swarm metrics`: bloco `nota_dist` + seção `## Nota` | histograma, média, desvio, mediana, banda 6–8,5, notas distintas e empates presentes |
| G12.2 | Calibração contra rótulos | `swarm metrics`: bloco `nota_rotulos`, com `<campanha>/.clippia/avaliacao/rotulos.jsonl` quando houver | MAE, acordo do top-10 e Spearman presentes; sem rótulos, a seção diz `sem rótulos` e não erra |
| G12.3 | Resultado do G11 | `swarm metrics`: bloco `g11` + seção `## Qualidade do top-10 (G11)` | placar, contagem por check e ids/checks que falharam presentes |
| G12.4 | `dur` no `moments.json` | `momentos_com_dur` em `metrics.json` | 1 por momento com `dur` (run novo: total/total) |
| G12.5 | `score` independente da nota | `momentos_com_score_independente` em `metrics.json` | `score` é o score do código; a nota fica em `flags.nota` (run novo: total/total) |
