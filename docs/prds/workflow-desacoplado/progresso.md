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
