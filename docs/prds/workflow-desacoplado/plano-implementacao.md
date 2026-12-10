# Plano de implementação — Workflow desacoplado

**PRD:** `docs/prds/workflow-desacoplado/prd.md` · **Gates:** `docs/prds/workflow-desacoplado/gates.md`
**Regra de execução:** o Opus planeja e revisa (só leitura); o Sonnet executa. Uma fase = um commit, com testes verdes e gate aprovado antes da próxima. Depois de fase que toca código: `graphify update .`. A IA nunca roda `clip-review` nem `gatilhos-approve`; nenhuma fase chama LLM nem renderiza.
**Estimativa:** P (≤ meia sessão), M (1 sessão).
Marcas: **[muda comportamento]** altera saída/validação existente. Nenhuma fase move dados do usuário.

## Linha do tempo

| Ordem | Fase | Depende de | Em paralelo com |
|---|---|---|---|
| 1 | F0 rede de proteção | — | — |
| 2 | F1 nome único do wrapper de fase | F0 | F2, F3 |
| 3 | F2 avisos de câmera honestos | F0 | F1, F3 |
| 4 | F3 resolução única de momento | F0 | F1, F2 |
| 5 | F4 fronteira swarm → edit (`api.py`) | F3 | — |
| 6 | F5 referentes ao pré-voo | F4 | F6 |
| 7 | F6 teste ponta a ponta do `make` + B-roll | F4 | F5 |
| 8 | F7 guarda de orçamento por fase | F1 | — |
| 9 | F9 orquestrador `workflow` | F4, F6 | F7 |
| 10 | F8 docs | tudo | — |

Ordem: primeiro o que reduz risco hoje (F1 colisão, F2 aviso falso), sem tocar fronteiras; F4 só depois de F3 porque `montar.py` e `make.py` compartilham a resolução de momento. Refatoração grande (dividir `make.py`, `context`) fica **fora**.

---

## F0 — Rede de proteção · P · Sonnet
Entregáveis: (1) `clippia test` base salvo; (2) golden do `preflight.md` de um clipe `simple-plus` sem `cameras.json`; (3) greps registrados em `progresso.md`: leitores de `runs/*/<fase>.json` fora do runner, chamadas a `clip-review`/`gatilhos-approve` em código, flags de CLI com `--out`/`--dir`.
Arquivos: `app/tests/test_preflight_camera.py` (novo), `docs/prds/workflow-desacoplado/progresso.md` (novo).
Rollback: remover os arquivos novos.
Gate: G0.

## F1 — Nome único do wrapper de fase · P · Sonnet · [muda comportamento]
Entregáveis: wrapper grava `<id>.phase.json`; `read_phase` tenta o novo e cai no antigo (incluindo `moments_fase.json`/`medidas_fase.json`); apagar `ARQUIVO_FASE`; erro claro se um `_files` terminar em `.phase.json` ou repetir caminho.
Arquivos: `app/factories/agents/swarm/runner.py` (`:155,159,402-403` e leitores), `app/tests/test_swarm_e2e.py`, `app/tests/test_swarm_exec.py`.
Testes: e2e no runner real grava `moments.json` (doc) e `moments.phase.json` separados; run antigo (fixture com `moments_fase.json`) ainda é lido; retomada pula fases feitas.
Rollback: `git revert`; runs novos continuam legíveis só se o fallback ficar (mantenha leitura dos dois nomes por pelo menos esta versão).
Gate: G1.

## F2 — Avisos de câmera honestos · P · Sonnet · [muda comportamento]
Entregáveis (decisão Q5: sem comando novo, sem IA): `montar_spec`/`helpers` funcionam sem `cameras.json` (nomes do roteiro vêm de `referents`/`episode_map` quando existem, senão o fallback atual); `camera.plan` não emite "sem cameras.json" quando a receita tem `tracking.enabled` ou `webcam_roi`; `preflight` imprime `Não verificado:` listando checagens puladas (`logo`, `narrador`, `janelas de câmera`) com o motivo.
Arquivos: `app/factories/edit/camera.py:208-210`, `app/factories/edit/helpers.py:63,96,106`, `app/factories/edit/preflight.py`, `app/tests/test_preflight_camera.py`.
Testes: `simple-plus` sem `cameras.json` → 0 aviso "sem cameras.json", seção `Não verificado:` com 3 linhas; receita sem tracking e sem arquivo → aviso mantido; com arquivo → seção ausente.
Rollback: `git revert`.
Gate: G2.

## F3 — Resolução única de momento · P · Sonnet
Entregáveis: `core/moments_doc.py::resolver`; os 3 usos trocados.
Arquivos: `app/core/moments_doc.py` (novo), `app/factories/edit/montar.py:30-35`, `app/factories/agents/swarm/make.py:332-356`, `app/factories/agents/swarm/runner.py:117-130`, `app/tests/test_moments_doc.py`.
Testes: id existe em run indicado; id só no run antigo; id inexistente → `SystemExit` com a mesma mensagem de hoje; `core` não importa `factories` (guarda existente).
Rollback: `git revert`.
Gate: G3.

## F4 — Fronteira swarm → edit · M · Sonnet
Entregáveis: `edit/api.py` (≤ 40 linhas, só re-exports); `montar_plano_broll` movido para `edit/broll_plan.py` com `textos_fn` injetado; imports do swarm trocados para `factories.edit.api`; regra nova em `test_arquitetura`: factory só importa de outra `api`/`contracts` (lista de exceções vazia no fim; começar com a lista atual e esvaziar).
Arquivos: `app/factories/edit/api.py` (novo), `broll_plan.py`, `app/factories/agents/swarm/{make,postpack}.py`, `agentes/{nota,pregate,speakers,visual_planner,common}.py`, `app/tests/test_arquitetura.py`.
Testes: suíte inteira + `test_swarm_contrato_comandos.py`; `api.py` sem `def`/`class`.
Rollback: `git revert` (um commit).
Gate: G4. Risco médio: `visual_planner` usa 4 módulos; se algum não couber na `api`, **não** alargar a porta: anotar como exceção explícita e abrir pergunta.

## F5 — Referentes ao pré-voo · P · Sonnet · [muda comportamento]
Entregáveis: `make` grava `referents` no clip.json (ids de pessoa da ficha); `helpers.findings` repassa `moment_referents`.
Arquivos: `app/factories/agents/swarm/make.py`, `app/factories/edit/helpers.py`, `app/factories/edit/validar.py` (campo opcional), `app/tests/test_preflight_referentes.py`.
Testes: clip com `referents` de 1 pessoa não dá `referente_ambiguo`; sem o campo, saída idêntica à de hoje (byte a byte).
Rollback: `git revert`.
Gate: G5.

## F6 — Teste ponta a ponta do `make` + B-roll · M · Sonnet
Entregáveis: um teste que roda `make_ids` com `montar_spec` real sobre o golden do Benavidez, plano de B-roll com IA injetada (resposta fixa), `broll.md` → `broll_plan.carregar` → `resolve_extras` (sem ffmpeg, sem rede).
Arquivos: `app/tests/test_make_ids_real.py` (novo).
Rollback: remover o teste.
Gate: G6.

## F7 — Guarda de orçamento por fase · P · Sonnet
Entregáveis: teste que roda o grafo com `session-limit` pequeno e confere que toda fase com `capability` consome `client.budget` e que estourar vira `BudgetExceeded`, não resultado vazio.
Arquivos: `app/tests/test_swarm_orcamento.py`.
Rollback: remover o teste.
Gate: G7.

## F9 — Orquestrador `clippia workflow` · M · Sonnet · [muda comportamento: `--help`]
Entregáveis: `app/factories/workflow/{factory.json,cli.py,fases.json}` conforme PRD §5.7; `workflow status|run|phase|make`; ocultar da ajuda (SUPPRESS) todos os comandos que o `workflow` cobre, mantendo-os registrados; `fases.json` cobre as fases 1-12 do mapa (§1.1) e marca como `manual` as de decisão humana.
Arquivos: `app/factories/workflow/*` (novos), `app/cli/main.py` (só a lista de visíveis), `app/tests/test_workflow.py`, `app/tests/test_cli_registry.py` se precisar.
Testes: com subprocesso falso (injetável): `status` numa campanha fixture lista pronto/falta/manual e o próximo comando; `run --until moments` chama as fases na ordem e para na manual; fase com falha para o laço; nenhum import de outra factory (guarda de arquitetura); `--help` não lista os ocultos mas `clippia swarm --help`/`clippia clip --help` ainda funcionam; `test_swarm_contrato_comandos.py` verde.
Rollback: `git revert` (comandos antigos nunca saíram).
Gate: G9.

## F8 — Docs · P · Sonnet
Entregáveis: `app/ARCHITECTURE.md` (seção Princípios: regra de nome P2 e porta `api.py`), regerar `architecture.indice.md` (`python -I docs/planejamento/_tools/indice_check.py`), uma tabela "fontes de config" (A6) no `ARCHITECTURE.md`.
Gate: G8.

---

## Resumo

| Fase | Tamanho | Executa | Dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|
| F0 | P | Sonnet | não | não | G0 |
| F1 | P | Sonnet | não (só escrita nova em runs novos) | sim | G1 |
| F2 | P | Sonnet | não | sim | G2 |
| F3 | P | Sonnet | não | não | G3 |
| F4 | M | Sonnet | não | não | G4 |
| F5 | P | Sonnet | não | sim | G5 |
| F6 | M | Sonnet | não | não | G6 |
| F7 | P | Sonnet | não | não | G7 |
| F9 | M | Sonnet | não | sim (`--help`) | G9 |
| F8 | P | Sonnet | não | não | G8 |

Fora do plano, de propósito: dividir `make.py`; gerador de `cameras.json` (decisão Q5: integrar ao `montar_spec`); apagar comandos antigos (Q6: só esconder); render/postagem automáticos; unificar config ou formatos de B-roll; factory `context`; correção automática de texto de tela; qualquer migração de runs antigos.
