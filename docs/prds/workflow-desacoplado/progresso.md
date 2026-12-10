# Progresso — Workflow desacoplado

## F0 — rede de proteção (2026-12-10)

**G0.1 base:** `clippia test` -> `Ran 1054 tests ... OK` (0 falhas, 0 erros).
**G0.2 golden:** `app/tests/test_preflight_camera.py` (4 testes, passa): `camera.plan` sem `cameras.json` e sem `roi` devolve `[]` + o aviso "sem <dir>/cameras.json: usando cx padrão 960 ..." (o aviso falso da F2); `camera_findings` sem referências é silencioso; com arquivo e sem janelas dá `sem_janela_camera`.

**G0.3 greps (app/, sem tests/):**

1. Leitores de `runs/*/<fase>.json` fora do runner: **3 achados**.
   - `app/factories/agents/swarm/agentes/metrics.py:19,24` — `_phase`/`_phase_doc` leem `<run>/{episode_map,pool,nota}.json` direto (2 linhas, 3 fases; nenhuma é `moments`/`medidas`, então o nome muda para `.phase.json` e eles quebram sem ajuste).
   - `app/core/chapters.py:74` — lê `<run>/episode_map.json` direto.
   - (`moments_md.py`, `make.py:52`, `cli.py:343` usam `runner.read_phase`: ok, passam pelo runner.)
2. Chamadas a `clip-review`/`gatilhos-approve` em código: **0 chamadas** (só definição do subcomando, docstrings e mensagens em `edit/cli.py`, `edit/review.py`, `effects/cli.py`, `effects/core/eval.py`).
3. Flags de CLI que mudam caminho: **2 achados** — `app/factories/campaign/cli.py:62` (`--output`, default `campaign.ics`) e `app/factories/effects/cli.py:511` (`--output`, índice compacto). `--out` em `edit/adapters/ffmpeg_skill.py:251` é argumento interno de subprocesso, não CLI do usuário. `--dir`: 0.

**G0.4:** achados nos greps 1 e 3 -> F1 pausada, pergunta aberta ao usuário.

Decisão do usuário (F1): as duas `--output` (`campaign/cli.py:62`, `effects/cli.py:511`) ficam como estão; não mexem em `runs/`. `metrics.py` e `core/chapters.py` passam a ler por `read_phase`.

## F1 — nome único do wrapper (2026-12-10)

`<id>.phase.json` é o wrapper; `core.atomicio.read_phase` (usado por `runner.read_phase`, `metrics.py` e `core/chapters.py`) tenta o novo, depois `<id>_fase.json`, depois `<id>.json` só se parecer wrapper (`phase`/`data`). `ARQUIVO_FASE` removido. `_files` terminando em `.phase.json` -> `RuntimeError` antes de gravar qualquer extra/wrapper.
Gates: G1.1 0 ocorrências de `ARQUIVO_FASE`; G1.2 e2e (`moments.json` = `moments/1`, `moments.phase.json` = `swarm_phase/2`); G1.3 `test_run_antigo_com_nomes_legados_continua_legivel`; G1.4 `test_extra_com_sufixo_phase_json_falha_antes_de_gravar`; G1.5 `test_retomada_pula_as_fases_feitas` (`net_requests == 0`, skipped = todas). `clippia test`: 1060 testes OK. `graphify update .` exit 0.

## F2 — avisos de câmera honestos (2026-12-10)

`camera.plan(..., tracking=)`: sem `cameras.json` e sem `roi`, receita com `tracking.enabled` não avisa (montar passa o flag). `helpers.py`: o nome do falante sem `cameras.json` cai em `policy.falantes[0]`, depois `spec["referents"][0].refers_to`, depois `?`. `preflight.to_markdown(..., nao_verificado=)` imprime `## Não verificado:` (logo, narrador, janelas de câmera) só quando não há `cameras.json`. `montar` não grava `referents` no clip.json (campo desconhecido gera AVISO de schema; entra na F5).
Gates: G2.1 `test_g21`; G2.2 `test_g22` (3 linhas); G2.3 `test_g23` (aviso mantido); G2.4 `test_g24` + testes de `camera_findings` com arquivo inalterados. `clippia test`: 1063 OK.

## F3 — resolução única de momento (2026-12-10)

`core/moments_doc.py::resolver(c, id, run=None) -> (run, momento)` (run indicado, senão o mais recente que contém o id; mensagens idênticas às antigas). `montar.py` usa `resolver`. `latest_run_por_episodio` saiu de `runner.py` e virou `core.moments_doc.ultimo_run_por_episodio` (usado por `make.localizar_momentos` e `moments_md.regerar`; a lógica por episódio/`ep:id` do make continua no make). O 3º uso do plano (runner:117-130) era essa função, não uma busca por id.
Gates: G3.1 `glob("*/moments.json")` só em `moments_doc.py` e `moments/cli.py`; G3.2 `test_moments_doc` + `Localizar` (mensagens do make) passam; G3.3 `test_arquitetura` passa. `clippia test`: 1069 OK. `graphify update .` exit 0.

## F4 — fronteira swarm -> edit (2026-12-10)

`edit/api.py` (13 linhas, só imports + `__all__`: `Timeline` e os módulos `advanced, broll_plan, camera, montar, people, post, preflight, recipe, render, resolve, scorecard`). `montar_plano_broll`, `textos_do_plano`, `cabecalho_broll` e `_check_plano` moveram do `swarm/make.py` para `edit/broll_plan.py`; a IA entra por `textos_fn(pontos)` (o swarm passa `BP.textos_do_plano(ctx_for(ep, run).ask, pts)`, só chamado quando há pontos); a receita vai no parâmetro `receita` (antes a constante `SIMPLE_PLUS`). Todos os imports de `factories.edit.*` do swarm (make, postpack, nota, pregate, speakers, visual_planner, common) agora são `factories.edit.api`; `swarm/cli.py` não importa edit (não foi tocado).
Gates: G4.1 `test_swarm_so_importa_do_edit_pela_api` (exceções = lista vazia); G4.2 `test_edit_api_sem_logica`; G4.3 `test_edit_nao_importa_swarm`; G4.4 `test_broll_plano_golden` (golden `tests/golden/broll_plano/broll.md` capturado do código ANTES da F4, só o carimbo de hora normalizado). `clippia test`: 1073 OK.
Escopo da regra: a guarda cobre swarm -> edit (G4.1). A regra global "factory só importa de outra a `api`/`contracts`" tem 65 violações fora disso (assets, audit, vision, status, effects.core, moments, motion, sources, transcribe...) e não foi aplicada: fica como pergunta aberta. Imports do swarm para `moments`, `motion` e `effects.core` (este saiu do make ao mover o plano; `edit` já importava `effects.core`) seguem diretos.

## F5 — referentes ao pré-voo (2026-12-10)

`swarm make` grava `referents` no clip.json (`make.referentes_do_momento`: `[{pronoun, refers_to}]` das fichas do `episode_map` que cruzam o corte; só em spec novo, ficha sem referente não grava o campo). As fichas só trazem NOMES (`refers_to`), então `helpers._ids_referentes` mapeia nome -> id de pessoa do registro efetivo (e `convidado`); sem `referents` ou sem nome reconhecido devolve None e o pré-voo roda como antes. `helpers.findings` passa `moment_referents`. Schema `clip-1` ganhou `referents` (array, opcional): sem AVISO `schema_campo_desconhecido`.
Gates: G5.1 `test_g51...` (findings com `moment_referents=None` idêntico ao default); G5.2 1 referente -> 0 `referente_ambiguo` (e sem ele continua o ERRO); G5.3 `pronome_sem_referente` continua ERRO. `clippia test`: 1079 OK. Nenhuma reescrita de texto.

## F6 — `make_ids` real ponta a ponta (2026-12-10)

`tests/test_make_ids_real.py` (3 testes): `make_ids` com o `montar_spec` REAL sobre o golden do Benavidez (campanha temporária com `fontes.yaml` + `bruto/raw.mp4` vazio; a receita `simple/plus` tem tracking, então a câmera não toca ffmpeg), IA do plano injetada (`CtxFalso`), pré-voo/render/score injetados. Nenhum código de produção alterado.
Gates: G6.1 clip.json passa em `validar.validate_clip` (0 ERRO, 0 AVISO) e o pré-voo recebe o spec; G6.2 `broll.md` gerado (todas `pendente`) -> `carregar` (1 achado por linha) -> com 2 linhas `ok` e 1 `sem_material`, `resolve_extras` devolve só os 2 `ok` (arquivos em `<clipe>/assets/`), ignora `pendente`/`sem_material`; G6.3 tudo dentro da pasta temporária e listagem de `Cortes/**/cortes` do projeto real com hash idêntico antes/depois do `clippia test`.

## F7 — guarda de orçamento por fase (2026-12-10)

`tests/test_swarm_orcamento.py` (7 testes): grafo real com `ReplayContado` (replay que chama `Budget.charge()` real por chamada, como `LLMClient._post`).
G7.1: as 3 fases com `capability` (episode_map, pool, nota) consomem `client.budget` (`requests` > 0; soma = total do run); fases sem capability gastam 0; com limite pequeno (antes da fase e faltando 1) o run para e a fase estourada e as seguintes NÃO gravam nada. **Achado:** os agentes pré-checam (`_check_budget`) e param com `SystemExit("orçamento insuficiente ...; use --session-limit")` ANTES de gastar; varrendo limite 1..12 o `BudgetExceeded` nunca chegou ao topo do grafo (sempre SystemExit). O teste aceita os dois; a guarda "não vira resultado vazio" vale.
G7.2: **divergência do texto do gate.** `LLMClient._post` chama `budget.charge()` ANTES do transporte, por tentativa, inclusive em falha de rede (docstring: "cada tentativa de rede conta"). O teste fixa o comportamento ATUAL (falha de rede consome 1; estouro é antes da rede). Decidir se o gate deve ser reescrito ou se é bug a corrigir (não corrigido: fora do escopo desta fase).
`clippia test`: 1089 OK (1079 + 10). `graphify update .` exit 0.

## F9 — orquestrador `clippia workflow` (2026-12-10)

`factories/workflow/{factory.json,cli.py (149 linhas, sem classes),fases.json}`. `workflow status|run [--until]|phase <nome>|make --ids [--render]`, todos com `--campaign/--episode` repassados (2+ lives: `Campaign.episode_id` para). `fases.json` (dado): 15 fases (as 12 do mapa + `gatilhos`, `review`, `post`), `manual`: download (precisa da URL), gatilhos, clip_json/broll/preflight (ids), render, review, post. Pronta = todos os `gera` existem e não são mais velhos que os `precisa` (globs relativos a `Campaign.bruto/transcricao/documentos/runs/cortes`). Subprocesso `clippia <cmd>` via `cli.EXEC` (injetável); `BLOQUEADOS` (`clip-review`, `gatilhos-approve`, `render`) e `--render` sem a flag são recusados no código, mesmo que o JSON mude. Ocultos da `--help` por `OCULTOS` em `cli/main.py` (só somem do índice; seguem registrados): `download-episode, transcribe, units, align, clip, render`.
Decisões conservadoras: `units` e `review`/`post` têm `gera` vazio (não detectável) = tratadas como não prontas e avisadas; `units` roda de novo (cacheada). `clip-review` e `gatilhos-approve` continuam VISÍVEIS (o usuário os digita). `swarm` continua visível (post/visual/doctor não cobertos).
Gates: G9.1-G9.8 em `tests/test_workflow.py` (15 testes); `test_cli_registry` ganhou `workflow` na lista conhecida. `clippia test`: 1104 OK. `graphify update .` exit 0.

## Ajustes pós-F9 e F8 (2026-12-10)

**Ajuste A (código):** `workflow/cli.py::_achados` filtra os globs `runs/*_swarm/...` pelo `episode` de `run.json` do run (lido por caminho, sem importar o swarm); run de outro episódio ou sem episódio gravado não conta como pronto. Teste `test_fase_do_swarm_so_conta_o_run_do_proprio_episodio` (2 episódios, só 1 pronto). `cli.py` segue ≤ 150 linhas (G9.7).

**Ajuste B (gates):** G7.1/G7.2 reescritos para o comportamento medido na F7 (pré-checagem -> `SystemExit` antes de gastar; `LLMClient._post` cobra por tentativa, inclusive falha de rede).
**DECISÃO PENDENTE (usuário):** isto diverge da nota da G10 ("falhas de rede não contam"); decidir se a G10 muda ou se `llm_client.py:215` deve só cobrar após resposta. Código não alterado.

## F8 — docs (2026-12-10)

`app/ARCHITECTURE.md` (Princípios 9-10: P2 nome de artefato e porta `edit/api.py`; seção do orquestrador `clippia workflow`; tabela "Fontes de config" com a nota das 2 `--output`). `architecture.indice.md` regerado (82 KB, 572 linhas; "Leitura por tarefa" reajustada). `prds.resumo.md`: PRD = implementado F0-F9 + mapa de seções.
Gates: G8.1 `indice_check.py` exit 0; G8.2 `links.py` 60 links, 0 quebrados; G8.3 linha e mapa atualizados.

## Propostas para AGENTS.md/CLAUDE.md (precisam do OK do usuário)

Nenhum dos dois foi editado. Linhas sugeridas:
1. `AGENTS.md` §0 Entrada, trocar a 1ª linha por: "- Fluxo completo: `clippia workflow status` (próximo passo exato) e `clippia workflow run`; comando avulso: `clippia <comando>` (skill `/clippia`; `--compact`/`--json`), nunca `py -3.12 ... app/run.py`. `workflow` para nas fases manuais e nunca roda `clip-review`, `gatilhos-approve` nem render sem `--render`."
2. `AGENTS.md` §0, acrescentar: "- `download-episode, transcribe, units, align, clip, render` não aparecem na `--help` (cobertos por `workflow`), mas funcionam: `clippia <comando> --help`."
3. `AGENTS.md` §1, acrescentar: "- Nome de artefato tem um dono: wrapper de fase = `<id>.phase.json`; documento de domínio = nome do schema. O swarm importa de `edit` só por `factories/edit/api.py`. Fontes de config: tabela em `app/ARCHITECTURE.md`."
4. `CLAUDE.md` (regra de uso das skills): "- Antes de qualquer comando, invocar `/clippia`; para o fluxo de fases comece por `clippia workflow status`."
