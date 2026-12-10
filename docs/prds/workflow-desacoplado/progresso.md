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
