# Gates — Workflow desacoplado

**PRD:** `docs/prds/workflow-desacoplado/prd.md` · **Plano:** `docs/prds/workflow-desacoplado/plano-implementacao.md`
Cada gate é objetivo. Uma fase só fecha com todos os itens em PASSA. Comandos: `clippia <comando>`.

## GG — globais (todas as fases)

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| GG1 | Suíte verde | `clippia test` | 0 falhas e 0 erros (mesmo número de testes ou mais que o base da F0) |
| GG2 | Nada escrito fora do lugar | listagem de `bruto/`, `content/`, `.clippia/` (runs existentes) antes/depois | 0 alteração |
| GG3 | Grafo atualizado | `graphify update .` | exit 0 |
| GG4 | Contrato congelado | `test_swarm_contrato_comandos.py` | passa |
| GG5 | Sem rede, sem render | revisão dos testes novos | 0 chamada de LLM, 0 ffmpeg |
| GG6 | Saldo de linhas | `git diff --stat` de `app/` sem `tests/` | ≤ +40 por fase; total ≤ +30 (meta honesta, PRD §6) |

## G0 — rede de proteção

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G0.1 | Base de testes registrada | `clippia test` | número e resultado em `progresso.md` |
| G0.2 | Golden do pré-voo sem `cameras.json` | `test_preflight_camera.py` | passa **com o comportamento atual** (documenta o aviso falso) |
| G0.3 | Greps registrados | `progresso.md` | 3 greps com contagem (leitores de `<fase>.json`, chamadas a `clip-review`/`gatilhos-approve`, flags de caminho) |
| G0.4 | Se algum grep achar leitor externo ou flag de caminho | revisão | pergunta aberta ao usuário antes da F1 |

## G1 — nome único do wrapper

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G1.1 | Sem dict de exceção | `grep -n ARQUIVO_FASE app/` | 0 resultados |
| G1.2 | Doc de domínio e wrapper separados | e2e no runner real | `moments.json` tem `schema: moments/1` e `moments.phase.json` tem `swarm_phase/2` |
| G1.3 | Run antigo legível | fixture com `moments_fase.json` | `read_phase` devolve o dado |
| G1.4 | Colisão falha cedo | teste com `_files` = `x.phase.json` | `RuntimeError` antes de gravar |
| G1.5 | Retomada sem requisição | e2e: 2ª execução | `requests == 0` e todas as fases `skipped` |

## G2 — avisos de câmera

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G2.1 | Sem aviso falso | `simple-plus` sem `cameras.json` | 0 ocorrência de "sem cameras.json" |
| G2.2 | Sem silêncio | mesmo caso | `preflight.md` tem seção `Não verificado:` com `logo`, `narrador`, `janelas de câmera` |
| G2.3 | Aviso legítimo mantido | receita sem tracking e sem arquivo | aviso presente |
| G2.4 | Com arquivo, nada novo | receita com `cameras.json` | saída idêntica à da F0 |

## G3 — resolução única de momento

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G3.1 | 1 implementação | grep de `glob("*/moments.json")` em `app/` fora de `moments_doc.py`, `moments/cli.py`, `eval/` | 0 em `edit/montar.py`, `swarm/make.py`, `swarm/runner.py` |
| G3.2 | Mensagens de erro iguais | testes de id inexistente | texto idêntico ao atual |
| G3.3 | `core` limpo | `test_arquitetura` | passa |

## G4 — fronteira swarm → edit

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G4.1 | Swarm só usa a porta | teste novo em `test_arquitetura` | `swarm/` importa de `factories.edit` apenas `api`; exceções = lista vazia (ou cada uma justificada no PRD) |
| G4.2 | Porta sem lógica | AST de `edit/api.py` | 0 `def`/`class`, ≤ 40 linhas |
| G4.3 | `edit` não importa swarm | `test_arquitetura` | passa |
| G4.4 | Plano de B-roll equivalente | golden do `broll.md` com IA injetada | byte idêntico ao de antes da F4 |

## G5 — referentes

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G5.1 | Spec sem `referents` inalterado | pré-voo de clip da F0 | saída byte idêntica |
| G5.2 | Com `referents` de 1 pessoa | clip de fixture | 0 `referente_ambiguo` |
| G5.3 | ERRO preservado | pronome sem nenhuma pessoa nomeada | `pronome_sem_referente` continua ERRO |

## G6 — `make` ponta a ponta

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G6.1 | `montar_spec` real | `test_make_ids_real.py` | clip.json gerado e validado por `validar` |
| G6.2 | Plano → render | teste | `resolve_extras` devolve os B-rolls `ok` do `broll.md` e ignora `pendente` |
| G6.3 | Sem efeito colateral | listagem de `cortes/` do projeto real | idêntica (o teste usa pasta temporária) |

## G7 — orçamento

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G7.1 | Toda fase com `capability` conta e estouro não vira resultado vazio | `test_swarm_orcamento.py` (grafo real, `ReplayContado`) | as 3 fases com `capability` consomem `client.budget`; com limite pequeno o agente pré-checa e o run para com `SystemExit("orçamento insuficiente ...")` ANTES de gastar (ou `BudgetExceeded`, se escapar da pré-checagem); a fase estourada e as seguintes não gravam nada |
| G7.2 | Contador de falha de rede (comportamento medido) | teste | `LLMClient._post` cobra `budget.charge()` por tentativa ANTES do transporte: falha de rede CONSOME 1; estouro acontece antes da rede |

## G9 — orquestrador

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G9.1 | Status honesto | `workflow status` em campanha fixture | lista cada fase como pronta/falta/manual e imprime o próximo comando exato |
| G9.2 | Para onde deve | `workflow run` | chama as fases não manuais em ordem e para na primeira `manual` ou falha, com o comando que falta |
| G9.3 | Nunca contorna o humano | teste | `clip-review`, `gatilhos-approve` e render sem `--render` **nunca** são executados pelo `workflow` |
| G9.4 | Sem acoplamento | `test_arquitetura` | `factories/workflow` não importa outra factory (só chama `clippia` por subprocesso) |
| G9.5 | Ajuda enxuta | `clippia --help` | não lista os comandos cobertos; `clippia <comando-antigo> --help` ainda funciona |
| G9.6 | Contrato congelado | `test_swarm_contrato_comandos.py` | passa |
| G9.7 | Tamanho | `wc -l` de `cli.py` | ≤ 150 linhas; sem classes novas |
| G9.8 | Sem escrita nova de caminho | revisão | nenhum caminho fora de `settings/*.yaml`; nenhuma flag de caminho |

## G8 — docs

| ID | Critério | Como medir | Passa se |
|---|---|---|---|
| G8.1 | Índice de linhas | `python -I docs/planejamento/_tools/indice_check.py` | exit 0 |
| G8.2 | Links | `python -I docs/planejamento/_tools/links.py` | 0 quebrado |
| G8.3 | Resumo dos PRDs | `docs/prds/prds.resumo.md` | linha e mapa de seções do PRD atualizados |
