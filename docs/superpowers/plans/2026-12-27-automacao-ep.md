# Automação EP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** EP novo roda ponta a ponta com um comando (`workflow run`): Whisper → units → swarm/moments → highlights → handoff em inglês, com defaults das engines em `settings/engines.yaml` e `--help` completo.

**Architecture:** Quatro fases sequenciais na branch `feat/sheets-avancadas`, cada uma com teste RED→GREEN e commit próprio. C destrava A/B; B consome A+C; D fecha descoberta. Nenhuma fase muda algoritmo existente — só wiring, config e registro de comando.

**Tech Stack:** Python stdlib + PyYAML (já dependência via `core.settings`), pytest/unittest, ffmpeg existente.

**Spec:** `docs/superpowers/specs/2026-12-27-automacao-ep-design.md`

## Global Constraints

- Testes da raiz da worktree com `python -m pytest` — NUNCA o binário `clippia` para validar código da branch.
- `bruto/` somente leitura; saídas só em `transcricao/`, `documentos/`, `runs/` da campanha.
- IA nunca roda `clip-review`/`gatilhos-approve`; `workflow run` continua parando em fase manual.
- Defaults atuais preservados quando `settings/engines.yaml` está ausente (arquivo novo, mas código tolerante).
- CLI explícita vence settings; settings vence default de código. Registrado em docstring/help.
- Escrita atômica via `core.atomicio`; docstrings PT-BR; ruff limpo nos arquivos tocados.
- Handoff (`documentos/handoff-<ep>.md`) em **inglês**.
- Push/PR/merge só com OK explícito do usuário.

## Review Focus

- `settings/engines.yaml` malformado (tipo errado, valor fora de faixa) deve falhar com mensagem nomeando arquivo+chave — nunca cair silenciosamente para default.
- `per_minute` vindo de settings inválido (0/negativo/texto) deve falhar ANTES de montar sheet, com `SystemExit` nomeado.
- CLI `--per-minute` explícito com valor igual ao default NÃO pode ser confundido com "não informado" — a precedência precisa de sentinela (`None` no argparse), não do valor.
- Vídeo ambíguo em `bruto/` (2+ mp4) no comando `highlights`: erro nomeando candidatos; nunca escolher por ordem alfabética.
- Fase `highlights` no workflow com `gera` detectável: se o json existir mas o jpg sumir, a fase NÃO pode contar como pronta (par jpg+json).

---

### Task 1 (Fase C): `settings/engines.yaml` + `core.settings.EnginesCfg`

**Files:**
- Create: `settings/engines.yaml`
- Modify: `app/core/settings.py` (`EnginesCfg`, campo `engines` em `Settings`, leitura em `load()`)
- Modify: `app/factories/transcribe/cli.py` (defaults de `--model/--threads/--block` via sentinela None → settings → default atual)
- Test: `app/tests/test_settings_engines.py` (novo) + casos em teste existente de transcribe se houver

**Interfaces:**
- Produces: `settings.load().engines` → `EnginesCfg(whisper_model: str, whisper_threads: int, whisper_block_s: float, sheets_per_minute: float | None, sheets_top_k: int)`.
- Defaults quando ausente/vazio: model=`medium.en`, threads=4, block_s=300, per_minute=None, top_k=24 (idênticos aos atuais).
- Consome: `_read("engines")` tolerante a arquivo ausente (diferente de paths/naming que são obrigatórios).

- [ ] **Step 1: Teste RED** — arquivo ausente → defaults; arquivo válido → valores lidos; tipo errado (`threads: "muitas"`) → SystemExit nomeado com `engines`; `per_minute: 0` → SystemExit.
- [ ] **Step 2: Rodar, confirmar falha** (`python -m pytest app/tests/test_settings_engines.py -q`).
- [ ] **Step 3: Implementar** `EnginesCfg` + leitura tolerante + `settings/engines.yaml` versionado com os defaults atuais documentados; ligar defaults do `transcribe` (argparse `default=None` → resolve settings → fallback literal atual). Manter `--batched` fora (experimento, não default).
- [ ] **Step 4: GREEN + suíte direcionada** (`test_settings*.py`, testes de transcribe) + ruff.
- [ ] **Step 5: Commit** `feat(config): defaults das engines em settings/engines.yaml`.

### Task 2 (Fase A): comando `highlights` + fase no workflow

**Files:**
- Modify: `app/factories/reference/cli.py` (+ `highlights` em `factory.json` comandos)
- Modify: `app/factories/reference/reference.py` (helper `episode_video(campaign, episode)` — resolução do vídeo em `bruto/`; ambíguo → SystemExit nomeando candidatos)
- Modify: `app/factories/workflow/fases.json` (fase `highlights` após `moments`, manual=false)
- Test: `app/tests/test_highlights_cmd.py` (novo) + teste de fases se existir

**Interfaces:**
- Consumes: `highlights_sheet(video, out_dir, top_k=, per_minute=)` (Task highlights-por-minuto), `EnginesCfg` (Task 1), `Campaign` (`core.paths`).
- Produces: `clippia highlights --campaign C --episode E [--per-minute N] [--top-k N]` → grava par em `transcricao/audio/` (nome: `highlights.jpg/json` se 1 live; `highlights-<ep>.jpg/json` se 2+ lives em fontes.yaml) e retorna dict com caminhos + contagens. Fase workflow `highlights` com `precisa: [bruto/*, transcricao/{ep}.json]`, `gera: [transcricao/audio/highlights*.json]` — atenção: o par precisa do jpg; `gera` lista os dois padrões quando aplicável pelo formato atual (glob por arquivo).

- [ ] **Step 1: Teste RED** — resolução de vídeo (único ok; dois → SystemExit nomeia ambos; nenhum → SystemExit); precedência CLI > settings > default para per_minute/top_k; nomes de saída 1-live vs 2+-lives (fake: highlights_sheet monkeypatchado escreve par mínimo).
- [ ] **Step 2: Rodar, confirmar falha.**
- [ ] **Step 3: Implementar** helper + comando + factory.json + fase no fases.json (comando `["highlights", "--campaign", "{campaign}", "--episode", "{episode}"]`).
- [ ] **Step 4: GREEN + suíte direcionada** (highlights cmd, reference sheets, workflow) + ruff.
- [ ] **Step 5: Commit** `feat(workflow): fase highlights e comando highlights`.

### Task 3 (Fase B): `handoff-<ep>.md` em inglês + comando `handoff-ep`

**Files:**
- Create: `app/factories/workflow/handoff.py` (montagem determinística do md)
- Modify: `app/factories/workflow/cli.py` (comando `handoff-ep`; hook ao fim de `cmd_run`: regenera best-effort sem derrubar o run)
- Modify: `app/factories/workflow/factory.json` (comando novo)
- Test: `app/tests/test_handoff_ep.py` (novo)

**Interfaces:**
- Consumes: `_linhas(a)`/`_pronta` do workflow (estado por fase), `Campaign`, `settings.load().engines`, dimensionamento efetivo do último run (`run.json` se existir), caminhos padrão da campanha.
- Produces: `documentos/handoff-<ep>.md` (inglês) com: artifacts table (absolute paths), effective config (value + source per key), tunable knobs table (name/effect/where), next steps (exact commands; gatilhos-approve marked user-only). Comando retorna dict `{"handoff": path, "episodio": ep, "fases": {...}, "config": {...}}` para `--json`.

- [ ] **Step 1: Teste RED** — campanha fake (Campaign monkeypatchado ou tmp com estrutura mínima + monkeypatch de _linhas): md contém caminhos absolutos dos artefatos, seção de config com fontes, knobs com `settings/engines.yaml`, e NÃO contém comando executando clip-review/gatilhos-approve como automático (só como next step do usuário). Hook: cmd_run com falha no handoff não altera exit do run (best-effort, avisa).
- [ ] **Step 2: Rodar, confirmar falha.**
- [ ] **Step 3: Implementar** `handoff.py` puro sobre dados coletados + `cmd_handoff_ep` + hook best-effort no fim de `cmd_run` (try/except imprime aviso, nunca levanta).
- [ ] **Step 4: GREEN + suíte direcionada** (handoff, workflow) + ruff.
- [ ] **Step 5: Commit** `feat(workflow): handoff do EP em inglês (onde está tudo + config)`.

### Task 4 (Fase D): `--help` completo

**Files:**
- Modify: `app/cli/main.py` (`OCULTOS` → conjunto vazio na prática; `_indice` agrupa por família quando simples, senão lista completa ordenada)
- Test: `app/tests/test_help_completo.py` (novo): `build_parser()` → conjunto de comandos visíveis no índice ⊇ conjunto registrado (via registry) menos núcleo; `highlights` e `handoff-ep` presentes; comandos antes ocultos presentes.

**Interfaces:**
- Consumes: `registry.register_all` (já usado em `build_parser`).
- Produces: `--help` lista todos os comandos; nenhum comando registrado some do índice.

- [ ] **Step 1: Teste RED** — hoje `transcribe`/`highlights` não aparecem no índice.
- [ ] **Step 2: Rodar, confirmar falha.**
- [ ] **Step 3: Implementar** — remover ocultação (manter `OCULTOS` vazio documentando a decisão) e ordenar índice; ajustar help de `transcribe`/`highlights` citando `settings/engines.yaml`.
- [ ] **Step 4: GREEN + suíte direcionada** (help completo, cli registry se existir) + ruff; conferir `clippia --help` da worktree via `python -m app.run --help`? Não — via módulo: `python -c` chamando `cli.main.build_parser().format_help()` da worktree.
- [ ] **Step 5: Commit** `feat(cli): help completo com todos os comandos`.

### Task 5: Verificação ponta a ponta + review

- Rodar suíte completa da worktree (`python -m pytest app/tests -q`).
- Smoke real (só leitura/artefatos da campanha): `highlights` num EP já pronto (ep1 Kazlic) regenera par idêntico em contagens; `handoff-ep` gera md e o conteúdo é conferido.
- Self-review do diff por fase contra o spec; minors ao ledger.
- Reportar: commits por fase, evidências, pendências (push/PR/merge aguardando OK).

## Self-review (executado na escrita)

1. **Spec coverage:** Fase A→Task 2; Fase B→Task 3; Fase C→Task 1; Fase D→Task 4; verificação→Task 5. Handoff em inglês: Global Constraints + Task 3. Restrições (bruto RO, manuais, settings) em Global Constraints e em cada task via interfaces.
2. **Step scan:** cada task = teste RED → falha vista → implementação mínima → GREEN → commit. Interfaces nomeiam assinaturas exatas consumidas/produzidas.
3. **Type consistency:** `EnginesCfg` (Task 1) consumido por Tasks 2/3 com os mesmos nomes de campo; `highlights_sheet(per_minute=)` já existe (plano anterior) com essa assinatura.
4. **Review Focus:** 5 itens mapeados — engines malformado (Task 1 Step 1), per_minute inválido de settings (Task 1 validação + Task 2 CLI), sentinela None (Task 1 transcribe + Task 2 flags), vídeo ambíguo (Task 2 Step 1), par jpg+json no `gera` (Task 2).
5. **Proportion:** 5 tasks para wiring+config+help — o peso está nos testes de contrato (precedência, nomes, help), que é onde regressão mora.
