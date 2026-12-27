# Plano de implementação — Revisão do algoritmo do Clippia (ordem do processo e funções)

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (método já escolhido pelo usuário em 2026-12-24: fases com subagente implementador + subagente revisor por tarefa, commits graduais semânticos por fase/verificação). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Executar RF1–RF6 do PRD `clippia-algorithm-review` reordenando o processo (pré-voo de roteiro antes do B-roll, `transcript_source` registrado, `medidas` fora do grafo sem perder o desempate `loop`, Concat declarado principal, subetapas do pool nomeadas, dono por raiz formalizado) com zero migração destrutiva.

**Architecture:** Sem pastas/contratos novos. RF2 é campo aditivo no artefato `units/1`; RF5 tira a fase `medidas` do grafo `swarm.json` mas a nota **computa as medidas internamente** (só código, 0 requisição), preservando prompt, desempate e coluna `loop` byte a byte; RF1 divide o uso de `preflight()` por escopo (`roteiro` antes do gasto de B-roll/visual, `completo` antes do render) mantendo o artefato único `preflight.md`; RF3/RF4/RF6 são declarações em `fases.json`/docs + tabela de dono, sem fase executável nova (evita a armadilha A8 do `_pronta()`).

**Tech Stack:** Python (app/), JSON de grafo (`swarm.json`, `fases.json`), testes `unittest` existentes via `clippia test`.

**Spec:** `docs/prds/clippia-algorithm-review/prd.md` · **Gates:** `docs/prds/clippia-algorithm-review/gates.md`

## Global Constraints

- Zero migração destrutiva: nenhuma pasta/artefato de estado (`.clippia/`, `_fontes/`, `documentos/`, `settings/`, `data/campaigns/`) é renomeada, movida ou apagada (PRD §7.2); artefato antigo sem `transcript_source` = origem desconhecida (`None`), nunca inválido.
- Compatível com `_pronta()` por glob/mtime (`app/factories/workflow/cli.py:25-43`) e com o cache por fingerprint do runner (`app/factories/agents/swarm/runner.py:227-237`).
- Nenhuma flag de CLI muda diretório de saída; caminhos continuam travados em `settings/*.yaml` (inalterados).
- `BLOQUEADOS = {"clip-review", "gatilhos-approve", "render"}` (`workflow/cli.py:6`) intocado; a IA nunca roda `clip-review` nem `gatilhos-approve`.
- **Só testes existentes** (PRD §3/§8): nenhum teste novo. Quando uma expectativa existente descreve o comportamento removido (fase `medidas`), atualizar a expectativa no mesmo commit da tarefa — não criar caso novo.
- Orquestração (decisão do usuário 2026-12-24): por tarefa = subagente implementador fresco → verificação com testes existentes → commit(s) semântico(s) graduais → subagente revisor (spec + qualidade) → fix loop até limpo ou parking com ruling no ledger. Implementadores nunca em paralelo; implementador nunca despacha subagentes. Commit só ao fim da verificação verde da tarefa.
- Execução em worktree isolado a partir do HEAD (`cfdc328` ou o HEAD no início da execução): a main está suja com trabalho do usuário fora deste escopo — não tocar nem commitar esses arquivos. No setup, copiar esta pasta `docs/prds/clippia-algorithm-review/` (não commitada na main) para o worktree.
- Depois de fase que toca código: `graphify update .` se `graphify-out/graph.json` existir, incluindo o gráfico no commit da tarefa.

## Review Focus

1. Cache `units` v1 antigo (sem `transcript_source`) lido pelo código novo: deve virar `None`/desconhecida — nunca erro de schema nem crash.
2. `swarm run --until medidas` e `workflow --until medidas` após a remoção da fase: erro claro listando as fases existentes (runner já faz em `runner.py:297-298`), nunca fase fantasma nem hang.
3. Clipe cujo único ERRO é de material (`broll_obrigatorio`) no escopo `roteiro`: **não** pode ser bloqueado antes do `broll_plan` — o escopo exclui os findings de material.
4. Empate em nota+retenção com `loop.score` diferente entre candidatos: a ordem final deve ser idêntica à de hoje (desempate preservado pelo cômputo interno na nota).
5. Spec com `broll` em receita sem `broll.enabled`, no escopo `roteiro`: `broll_receita_sem_suporte` continua ERRO (o filtro do escopo não o remove).

## Rulings (pré-voo do plano — valem se o usuário não vetar na revisão)

- **R-Q1 (PRD §11.1):** pré-voo de roteiro = regra interna ao `swarm make`, sem artefato novo e sem fase nova no `fases.json` (resolve R1/A8).
- **R-Q2 (PRD §11.2, decisória):** align por janela (etapa 13 do §7) **fica fora** deste plano — follow-up separado, com custo wav2vec2/janela medido antes. Este plano entrega só o registro + AVISO que um dia o disparará.
- **R-Q3 (PRD §11.3):** legado declarado fora da rota padrão por texto (`fases.json` motivos/args + help do `workflow make`); comandos `clip`/`render`/`swarm make` continuam funcionando sob demanda explícita.
- **R-medidas (conflito PRD × código, ver Task 2):** alternativa B do PRD §6 ("tirar a fase e as entradas") **quebraria** o aceite (d) — hoje `loop.score` desempata (`nota.py:176-178,296`) e entra no prompt (`nota.py:101-102,225`), e o `moments.md` ganha coluna (`test_swarm_medidas.py:598-599`). Por isso: fase sai do grafo, cômputo vai para dentro da nota. Saídas idênticas às de hoje com `medidas=["loop"]`.
- **R-RF3:** nenhuma fase executável `concat` no `fases.json` (Concat é MCP/skill do editor, não argv de subprocesso; fase `manual` com `gera=[]` nunca fica pronta — A8). Declaração textual no `nota` do arquivo + motivos das fases legadas.

---

### Task 1 (F1/RF2): Registrar `transcript_source` no artefato de units

**Files:**
- Modify: `app/core/units_index.py` (`units_for`, `platform_transcript_path`)
- Modify: `app/factories/stages/units.py` (`units_stage`, decorator `@stage("units", version="1")`)
- Modify: `app/core/contracts.py` (docstring do schema `units/1` em `:3`; `UnitIndex.__init__`/`from_doc` em `:73-85`)
- Test (existentes): `app/tests/test_core.py` (assert de schema `units/1` em `:121`), `app/tests/test_workflow.py`

**Interfaces:**
- Consumes: `platform_transcript_path(c, episode)` (caminho vencedor: `.yt/.drive/.tw.json` = plataforma; `.json` = Whisper) — já existe.
- Produces: `UnitIndex.transcript_source: str | None` — `"plataforma"`, `"whisper"` ou `None` (doc antigo sem o campo). Artefato `units/1` ganha campo aditivo `transcript_source`: `units_for` passa `params={"transcript_source": <valor>}` ao `run_stage`; `units_stage` ecoa `p.get("transcript_source")` no doc. Decorator sobe para `version="2"` (regra de `core/stage.py:4` "Mudou o código do estágio? Suba version"; a chave de cache inclui version+params, `stage.py:52`). Schema continua `units/1`.

- [ ] **Step 1:** Implementar em `units_index.py` (derivar a fonte do caminho vencedor e passá-la em `params`), `stages/units.py` (version `"2"` + campo no doc) e `contracts.py` (`UnitIndex` expõe `transcript_source` via `doc.get(...)`, default `None`; construtor ganha parâmetro opcional com default para não quebrar os chamadores atuais).
- [ ] **Step 2:** Rodar os testes existentes da área: `python -m unittest tests.test_core tests.test_workflow` a partir de `app/` (bootstrap de `sys.path` já existe nos arquivos) — esperado: PASS (schema continua `units/1`; doc antigo sem campo não quebra).
- [ ] **Step 3:** Commit semântico: `feat(units): registra transcript_source (plataforma|whisper) no artefato units/1`
- [ ] **Step 4:** Revisão (subagente revisor): spec RF2 + Review Focus nº 1 (doc antigo → `None`). Fix loop até limpo; registrar no ledger.

### Task 2 (F2/RF5): Medidas fora do caminho crítico — fase sai do grafo, nota computa internamente

**Files:**
- Modify: `app/factories/agents/swarm/swarm.json` (remover a fase `medidas` de `phases`; tirar `"medidas"` de `inputs` de `nota` e `moments`; reescrever a frase sobre medidas no campo `nota`)
- Modify: `app/factories/agents/swarm/agentes/nota.py` (`run()`: computar `por_medida` internamente; retorno com `_files`)
- Modify: `app/factories/agents/swarm/agentes/moments_md.py` (`run()` `:350-362`: ler medidas do item da nota, não de `ctx.inputs`)
- Modify: `app/factories/agents/swarm/agentes/medidas/__init__.py` (só docstring `:1-3` — a fase vira biblioteca chamada pela nota)
- Modify: `app/factories/workflow/fases.json` (remover a entrada `medidas`; `nota.precisa` ← `runs/*_swarm/pool.*json`)
- Test (existentes, só atualizar expectativas): `app/tests/test_workflow.py:103,128`; `app/tests/test_swarm_medidas.py:584-600`

**Interfaces:**
- Consumes: `medidas.run(ctx)` (função existente: espera `ctx.inputs["pool"]`, `ctx.params`, `ctx.idx`, `ctx.c`; devolve `doc["por_momento"]` + `_files["medidas.json"]`) e `dimensionamento.of(ctx.params)["medidas"]`.
- Produces: grafo `episode_map → pool → nota → moments` (sem fase `medidas`); `nota.run` anexa `item["medidas"]` como hoje (`nota.py:296-297`) e devolve `"_files": {"medidas.json": doc}` **somente quando** `dimensionamento.medidas` não-vazio (runner grava em `runner.py:386-395`); com `medidas=[]`/`"nenhuma"`, nenhum `medidas.json` (comportamento atual do grafo sem a fase). `moments_md` deriva `por_medida` de `{cd["id"]: cd["medidas"]}` dos candidatos da nota. `ordenar()` e o prompt da nota **não mudam**.

- [ ] **Step 1:** `swarm.json`: remover a fase e as entradas; atualizar o campo `nota` (o texto `"medidas"` em `params.dimensionamento` continua — é o seletor das medidas, não a fase).
- [ ] **Step 2:** `nota.py`: substituir a leitura `(ctx.inputs.get("medidas") or {})` por `medidas.run(ctx)` interno quando `dimensionamento.of(ctx.params)["medidas"]` não-vazio; incluir `_files` no retorno (`:313-316`).
- [ ] **Step 3:** `moments_md.py:350`: `por_medida` derivado dos itens da nota. Docstring de `medidas/__init__.py` atualizada ("chamada pela nota; sem fase própria no grafo").
- [ ] **Step 4:** `fases.json`: remover a fase `medidas`; `nota.precisa = ["runs/*_swarm/pool.*json"]`.
- [ ] **Step 5:** Atualizar expectativas existentes: `test_workflow.py` (remover `"medidas"` da lista de `:103` e de `ate` em `:128` → `["episode_map", "pool", "nota"]`); `test_swarm_medidas.py:584-600` (grafo novo sem fase: com `medidas=["loop"]` o `medidas.json` existe via nota e o `moments.md` tem a coluna `| loop |`; com `"nenhuma"`, sem arquivo e sem coluna; ids iguais nos dois — preservar a intenção do teste).
- [ ] **Step 6:** Rodar: `python -m unittest tests.test_swarm_medidas tests.test_workflow tests.test_swarm_moments_md` a partir de `app/` — esperado: PASS. A invalidação de cache de nota/moments uma única vez (fingerprint muda sem o `ups["medidas"]`) é a esperada do PRD §7.2.
- [ ] **Step 7:** Commits semânticos: `feat(swarm): medidas computadas na nota; fase medidas sai do grafo` + `test: mapa do workflow e e2e de medidas sem a fase medidas`
- [ ] **Step 8:** Revisão: aceite (d) do PRD §8 + Review Focus nº 2 e nº 4. Atenção do revisor: prompt da nota e desempate intocados no diff.

### Task 3 (F3/RF1): Pré-voo de roteiro antes de gastar B-roll/visual (+ consumidor do RF2)

**Files:**
- Modify: `app/factories/edit/cli.py` (flag `--escopo` nos parsers de `render` que já têm `--preflight-only`, `:1387` e `:1395`)
- Modify: `app/factories/edit/helpers.py` (`_preflight` `:153`: escopo roteiro pula o bloco de B-roll `:227-234`; AVISO de fonte após o `units_for` de `:212`)
- Modify: `app/factories/agents/swarm/make.py` (`preflight(c, spec, recipe, escopo="completo")` `:117`; gate de roteiro em `make_ids` antes de `montar_plano_broll` `:608`; gate em `make_one` antes do `visual_plan` `:218`)
- Test (existentes, só atualizar fakes/assinaturas): `app/tests/test_make_ids_real.py:59`, `app/tests/test_swarm_make_simple_plus.py:87`, `app/tests/test_plano_consolidado.py:239,250`, `app/tests/test_pendencias.py:318`; suítes `test_preflight_viewer_promise`, `test_swarm_make_simple_plus`, `test_make_ids_real`, `test_pendencias`

**Interfaces:**
- Consumes: `idx.transcript_source` (Task 1) via `units_for` que o `_preflight` já chama (`helpers.py:212`); categoria `material_pendente` de `preflight.categoria()` (`preflight.py:316-320`) como referência do que é material.
- Produces: `preflight(c, spec, recipe, escopo="completo") -> {rc, erros, avisos, md, falha}` (mesmas chaves); com `escopo="roteiro"`, o subprocesso ganha `--escopo roteiro` e o `_preflight` **não** executa o bloco do planner/`broll_findings` habilitado (`helpers.py:227-234`) — mantém só `broll_receita_sem_suporte` (`:224-225`). AVISO novo nos dois escopos: código `transcript_source_plataforma`, nível `AVISO`, emitido quando `idx.transcript_source == "plataforma"` (mensagem: fonte de plataforma venceu, drift de tempos é possível). Em `make_ids`: `preflight_fn(c, spec, recipe, escopo="roteiro")` logo após o spec pronto e **antes** de `montar_plano_broll`; ERRO → `status="reprovado_no_preflight"` (mesmo status de hoje), passo `preflight_roteiro` no `res["passos"]`, sem `broll_plan`/render, pendências geradas com o `preflight.md` de roteiro (`pf` = resultado de roteiro nos caminhos de skip). Em `make_one`: gate `preflight_roteiro` antes do passo `visual_plan`, mesmo tratamento via `_finish`. O pré-voo `completo` existente (`make_ids:614`, `make_one:226`) permanece antes do render.

- [ ] **Step 1:** `edit/cli.py`: adicionar `--escopo` (`choices=["completo","roteiro"]`, default `"completo"`) aos dois parsers; `helpers._preflight`: ler `getattr(a, "escopo", "completo")`, pular o bloco `:227-234` no escopo roteiro, emitir o AVISO de fonte após `:212`.
- [ ] **Step 2:** `make.py`: `preflight(..., escopo="completo")` repassa a flag; inserir os dois gates acima preservando o isolamento por clipe (um clipe reprovado nunca derruba os outros) e o fluxo de pendências.
- [ ] **Step 3:** Atualizar os 4 fakes existentes para `preflight_fn(c, spec, recipe, escopo="completo")` e a docstring de `make_ids` (`:527`).
- [ ] **Step 4:** Rodar: `python -m unittest tests.test_preflight_viewer_promise tests.test_swarm_make_simple_plus tests.test_make_ids_real tests.test_pendencias tests.test_plano_consolidado` a partir de `app/` — esperado: PASS.
- [ ] **Step 5:** Commits semânticos: `feat(preflight): escopo roteiro roda antes do B-roll no swarm make` (+ `feat(units): AVISO transcript_source_plataforma no preflight` se o revisor preferir o AVISO em commit próprio)
- [ ] **Step 6:** Revisão: aceite (a) do PRD §8 (roteiro reprovado não chega ao `broll_plan`) + Review Focus nº 3 e nº 5.

### Task 4 (F4/RF4): Subetapas reais do pool nomeadas (declarativo, sem comportamento novo)

**Files:**
- Modify: `app/factories/agents/swarm/swarm.json` (campo `nota`: enumerar as subetapas internas do pool)
- Modify: `app/factories/workflow/fases.json` (campo `motivo` da fase `pool`)
- Test (existente): `app/tests/test_workflow.py`

**Interfaces:**
- Consumes: ordem real em `pool.py` — sinais na fronteira (`:507`, consumo em `:1262`), `heuristic.find_moments(idx, ..., signals=sig_marks)` (`:1263`), `viewer_promise()`/gate e `pregate.Gate` antes da nota (PRD §7 etapa 8); banda da campanha × banda interna já está no cabeçalho do `moments.md` (`moments_md.py:117-119,177`) — nada a mudar ali.
- Produces: só texto declarativo ("subetapas do pool: sinais de áudio → heurístico → viewer_promise/gate → pregate; `clippia find`/`clippia signals` = debug manual declarado, não são consumidos pelo workflow"). Nenhum `params`/fase nova → fingerprint do swarm inalterado.

- [ ] **Step 1:** Atualizar os dois textos nomeando as subetapas na ordem real e o status de debug manual de `find`/`signals`.
- [ ] **Step 2:** Rodar `python -m unittest tests.test_workflow` a partir de `app/` — esperado: PASS.
- [ ] **Step 3:** Commit: `docs(swarm): nomeia subetapas do pool e declara find/signals como debug manual`
- [ ] **Step 4:** Revisão: conferir a ordem declarada contra `pool.py` (revisor lê o arquivo, não só o diff).

### Task 5 (F5/RF3+RF6): Concat principal declarado, legado explícito, dono por raiz

**Files:**
- Modify: `app/factories/workflow/fases.json` (campo `nota` de topo; `motivo` de `clip_json`/`broll`/`preflight`/`render`)
- Modify: `app/factories/workflow/cli.py` (help do subcomando `make` em `:136`)
- Modify: `docs/planejamento/arquitetura/06-principios-e-portas.md` (nova subseção "Dono por raiz de estado" junto ao princípio P2 já documentado ali)
- Test (existente): `app/tests/test_workflow.py`

**Interfaces:**
- Consumes: roteamento vigente (skill `concat` = caminho principal de Short novo; `swarm make` = produção em massa da IA) e as 5 raízes do PRD §1.1/A7.
- Produces: `fases.json` declara no `nota`: caminho principal de clipe novo = Concat fases 1–9 (manual, fora do `workflow run`); fases `clip_json`→`render` prefixadas com "LEGADO (recipes/swarm make, sob demanda explícita)". Help de `workflow make` idem. Tabela de dono por raiz (`.clippia/`, `_fontes/`, `documentos/`, `settings/`, `data/campaigns/`, `Cortes/...` via `settings/paths.yaml`) sem mover nada.

- [ ] **Step 1:** Editar os textos e acrescentar a subseção com a tabela (raiz → dono/produtor → quem escreve → quem lê), incluindo a linha da ponte descoberta→ingestão: `scraper promote` (prateleira/`atual.json` → `documentos/fontes.yaml` da campanha) como passo explícito entre a descoberta e a ingestão (PRD §7 etapa 2).
- [ ] **Step 2:** Rodar `python -m unittest tests.test_workflow` — esperado: PASS.
- [ ] **Step 3:** Commit: `docs(workflow): declara Concat principal e legado sob demanda; tabela de dono por raiz`
- [ ] **Step 4:** Revisão: nenhum comportamento executável mudou (diff só texto/tabela); aceite (c) do PRD §8.

### Task 6 (F6): Fechamento — suíte inteira, gates e progresso

**Files:**
- Create: `docs/prds/clippia-algorithm-review/progresso.md`
- Modify: `docs/prds/clippia-algorithm-review/gates.md` (evidências dos gates)
- Modify: `docs/prds/clippia-algorithm-review/prd.md` (status/cabeçalho: rulings de §11 registrados)

**Interfaces:**
- Consumes: Tasks 1–5 completas e revisadas.
- Produces: evidência dos aceites (a)–(e) do PRD §8 no `gates.md`; `progresso.md` com commits por fase e rulings.

- [ ] **Step 1:** Rodar a suíte inteira: `clippia test` — esperado: PASS (comparar com o baseline da F0).
- [ ] **Step 2:** Rodar `graphify update .` (se houver `graphify-out/graph.json`) e incluir no commit.
- [ ] **Step 3:** Preencher `gates.md`/`progresso.md` e o cabeçalho do PRD (Q1–Q4 com os rulings acima); commit `docs(prd): progresso e gates da revisão do algoritmo (F0–F6)`.
- [ ] **Step 4:** Revisão final da branch inteira (subagente revisor sênior): diff `main..HEAD` contra os aceites (a)–(e); só então merge — merge/push são do usuário (nunca do agente sem pedido explícito).

---

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 0 | F0 rede de proteção (baseline `clippia test`, sem código) | — | — |
| 1 | Task 1 — RF2 `transcript_source` | F0 | — |
| 2 | Task 2 — RF5 medidas fora do grafo | F0 | — (disputa `swarm.json`/`fases.json` com as Tasks 4–5: sequencial) |
| 3 | Task 3 — RF1 pré-voo de roteiro + AVISO | Task 1 (consome `transcript_source`) | — |
| 4 | Task 4 — RF4 subetapas do pool | Task 2 | — |
| 5 | Task 5 — RF3/RF6 declarações + dono | Task 2 (`fases.json` já sem `medidas`) | — |
| 6 | Task 6 — fechamento/gates | Tasks 1–5 | — |

Justificativa da ordem: um único implementador por vez (regra SDD) elimina disputa de arquivos; F2 antes de F4/F5 porque ambas editam `swarm.json`/`fases.json`; F3 depois de F1 porque o AVISO lê `UnitIndex.transcript_source`.

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda comportamento? | Gate |
|---|---|---|---|---|---|
| F0 baseline | P | controlador | não | não | **G0** |
| Task 1 RF2 | M | subagente impl. → revisor | não (campo aditivo em cache) | sim (artefato units) | **G1** |
| Task 2 RF5 | G | subagente impl. → revisor | não | sim (grafo/cache 1x) | **G2** |
| Task 3 RF1 | G | subagente impl. → revisor | não | sim (novo gate no make) | **G3** |
| Task 4 RF4 | P | subagente impl. → revisor | não | não (texto) | **G4** |
| Task 5 RF3/RF6 | P | subagente impl. → revisor | não | não (texto/tabela) | **G5** |
| Task 6 fechamento | P | controlador + revisor final | não | não | **G6** |

Fora do plano, de propósito: align por janela (R-Q2 — follow-up após medir custo); qualquer fase executável `concat` no workflow (R-RF3); teste novo qualquer (PRD §8); tocar nos 70 arquivos sujos da main fora do escopo; merge/push (decisão do usuário).
