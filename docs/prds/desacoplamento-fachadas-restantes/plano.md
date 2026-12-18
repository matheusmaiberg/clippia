# Desacoplamento — fachadas restantes (ciclo 2)

Status: **aprovado pelo controller (decisões D1–D6 na seção 8) — em implementação por fases.** PRD original revisado no ciclo 2; nenhum código alterado na etapa do PRD.
Data: 2026-12-16 · Branch: `feat/desacoplamento-ciclo2` (worktree isolada, base `2cffa76` = merge do PR #48) · Diagnóstico: AST com `ast.walk` (pega imports lazy) + `graphify-out/graph.json` conferido no código.

## 1. Objetivo

Fechar, sem mudar comportamento, output, `settings/*.yaml` nem receitas, as fronteiras entre factories que ainda têm import profundo (`factories.<x>.<módulo>` em vez de `factories.<x>.api`) e quebrar a única dependência reversa de lógica `vision → edit`:

1. Criar as fachadas públicas `vision/api.py`, `moments/api.py` e `motion/api.py` (e as pequenas `campaign/api.py` e `transcribe/api.py`), só com re-exports (0 lógica).
2. Rotear **19 imports profundos** (28 entradas na varredura AST, por causa da expansão `from ... import a, b`) para as fachadas, preservando lazy onde já é lazy e top-level onde já é top-level.
3. Mover `deep_merge` de `edit/recipe.py` para `core/dictmerge.py` (re-export em `recipe`), para `vision/track.py:params_of` (`vision/track.py:35`) parar de importar `factories.edit.api` — some a importação reversa anti-ciclo.
4. Fechar com guardas AST em `app/tests/test_arquitetura.py` (nada de grep textual como critério) e, na Fase 4, generalizar a regra "factory com `api.py` só é importada de fora pela `api`".

Base já pronta no PR #48 (não repetir): `effects/api.py`, `core/frame.py`, `edit/api.py` com `review`, guardas `test_factories_exceto_edit_so_importam_do_edit_pela_api`, `test_edit_nao_importa_effects_core`, `test_vision_nao_importa_edit_camera`, `test_effects_api_sem_logica` (`app/tests/test_arquitetura.py:139-193`).

## 2. Não-objetivos (follow-up explícito)

- **SCCs internos** (não são fronteira entre factories; ficam intocados):
  - swarm: 10 arquivos nos ciclos do grafo (`common`, `episode_map`, `medidas/__init__`, `nota`, `pool`, `pregate`, `dimensionamento`, `make`, `postpack`, `runner`; `GRAPH_REPORT.md:903-922`).
  - `edit/helpers.py ↔ edit/render.py` (`helpers.py:36,232,236` importa render; `render.py:51` importa helpers).
  - `assets/catalog.py ↔ manifest.py ↔ meta.py` (`catalog.py:42-43`, `manifest.py:26`, `meta.py:125-126`).
  - `moments/features.py ↔ heuristic.py` (`features.py:14` top-level; `heuristic.py:94` lazy).
- **`from factories import stages`** (13 call sites, side-effect de registro de estágio): 5 top-level (`edit/cli.py:18`, `edit/helpers.py:12`, `edit/montar.py:10`, `eval/cli.py:10`, `moments/cli.py:19`) e 8 lazy (`agents/swarm/agentes/moments_md.py:162`, `agents/swarm/cli.py:161,288,662`, `agents/swarm/make.py:64`, `agents/swarm/runner.py:291`, `doctor/cli.py:198`, `status/cli.py:31`). Já ficou fora do PRD anterior e continua fora: é registro, não dependência de dados.
- **`factories/sources`**: é biblioteca sem `factory.json`/`cli` (ver `test_factory_sem_cli_nem_json_so_se_for_biblioteca`, `test_arquitetura.py:71-75`); `llc.py` é parser stdlib puro. Os imports `eval/cli.py:11` e `moments/cli.py:20` (`from ..sources import llc`) ficam fora.
- **`transcribe/repair.py:100`** (`from factories.stages.units import DEFAULTS, build_units`): dependência real entre estágios (contraria o princípio 1 de `06-principios-e-portas.md`), mas tirá-la exige mover `DEFAULTS`/`build_units` para `core` e mexer no registro do estágio — comportamento sensível, fica como débito (seção 9).
- **`motion/interludes.py`**: continua fora de `motion/api.py` e continua importado lazy em `edit/render.py:541,573`. O módulo carrega catálogo e IA no import (`interludes.py:36` chama `ai_templates.load_all()`, que lê `catalog_ai/*.json`; `ai_templates.py:60`), então pôr `interludes` na fachada faria `edit.api` carregar isso no import. Refatorar essa carga é outro trabalho.
- Imports dinâmicos/`importlib`, subprocessos entre comandos, `desktop/`, `docs/` e os imports profundos **dentro dos testes** (`test_vision.py:121+`, `test_editing.py:11,475+` etc.): guardas varrem `app/factories` apenas; não mexer em testes para "conformar".
- Qualquer mudança de comportamento, output, `settings/*.yaml`, receitas, render de clipe ou mensagem de erro; qualquer mudança de superfície de `edit/api.py`.
- Não criar `vision/__init__.py` (a pasta é namespace package e funciona assim; fachada não depende disso).

## 3. Restrições duras (AGENTS.md)

- `bruto/` e `.llc` somente leitura; nenhuma flag de CLI muda diretório de saída; escrita atômica onde já se aplica.
- `core/` não importa `factories/` nem `cli/` (guarda `test_core_nao_importa_factories_nem_cli`, `test_arquitetura.py:114-120`).
- Swarm continua importando `edit` só por `factories.edit.api` (17/17 já limpos; guarda `test_arquitetura.py:139-148`).
- **Débitos (DT-019):** todo Minor/Important não bloqueante apontado pela revisão entra em `docs/debitos/README.md` **no mesmo ciclo** (regra nas linhas 11-12; meta-débito DT-019 na linha 56), com origem, impacto, severidade e gatilho. Nunca deixar só no ledger `.superpowers/sdd/` (não versionado). Item pago vai para a seção **Pagos**.
- A IA nunca roda `clip-review` nem `gatilhos-approve`; nada de render real neste ciclo.

## 4. Diagnóstico verificado (base `2cffa76`)

### 4.1 Como foi conferido

Varredura AST com `ast.walk` em `app/factories/**/*.py` (inclui `Import`/`ImportFrom` dentro de funções, resolve relativos contra a raiz do pacote e expande `from x import a, b` em `x`, `x.a`, `x.b`) + leitura direta de cada site. O grafo local foi consultado (`graphify query`, leitura de `graph.json`/`GRAPH_REPORT.md`) e mostra as mesmas fronteiras **top-level**, mas **não registra parte dos imports lazy**: por exemplo, `app_factories_edit_api` tem `imports_from` para os 21 módulos do edit (incluindo `app_factories_edit_render`, `app_factories_edit_review`), e `edit/render.py` aparece importando `app_factories_vision_track`/`trackdoc`; porém **não há aresta** de `vision/track.py` para `edit.api.recipe` (`track.py:35`) nem de `vision/cli.py` para `edit.api` (`cli.py:32,114,115`). O relatório de ciclos (`GRAPH_REPORT.md:902+`) também não lista o ciclo `edit.api → edit.render → vision.track → edit.api.recipe` por esse motivo; `graphify update` não corrige isso. **A fonte da verdade para lazy é o AST desta seção.**

Fatos de import medidos na worktree:
- `import factories.edit.api` já carrega `numpy` (True) e não carrega `PIL`, `markdown_it`, `vision.track`, `moments`, `motion.interludes`, `campaign.tracking`, `transcribe` (todos False). Logo, `vision/api.py` carregar `vision.track`/`face`/`autocam` não adiciona dependência pesada nova (numpy já é obrigatório em `pyproject.toml`; MediaPipe continua lazy em `vision/face.py:22-30`).
- `import factories.agents.swarm.cli` hoje não carrega `numpy` nem `moments.*`; `import factories.agents.swarm.agentes.pool` carrega `moments.llm` (via `features→heuristic`) mas não `numpy`. `moments/signals.py:25` importa `numpy` e `:28` `core.audio`. Ver decisão D2.

### 4.2 Inventário das fronteiras (linha exata, topo/lazy, destino)

| # | Origem (`app/factories/...`) | Import atual | Tipo | Destino |
|---|---|---|---|---|
| 1 | `edit/camera_plan.py:22` | `from factories.vision.trackdoc import TrackDocument, TrackSemChavesError` | topo | Fase 1 |
| 2 | `edit/faceplace.py:10` | `from factories.vision.trackdoc import TrackDocument` | topo | Fase 1 |
| 3 | `edit/graph.py:15` | `from factories.vision.trackdoc import TrackDocument` | topo | Fase 1 |
| 4 | `edit/cli.py:181` | `from factories.vision import autocam as _AC_render` | lazy | Fase 1 |
| 5 | `edit/montar.py:162` | `from factories.vision import face as VF` | lazy | Fase 1 |
| 6 | `edit/montar.py:194` | `from factories.vision import autocam` | lazy | Fase 1 |
| 7 | `edit/render.py:767` | `from factories.vision import track as T` | lazy | Fase 1 |
| 8 | `edit/render.py:777` | `from factories.vision.trackdoc import TrackDocument, TrackSemChavesError` | lazy | Fase 1 |
| R | `vision/track.py:35` | `from factories.edit.api import recipe as _recipe` (dentro de `params_of`, para `deep_merge`) | lazy | Fase 1 |
| 9 | `agents/swarm/agentes/evidence.py:13` | `from factories.moments import heuristic` | topo | Fase 2 |
| 10 | `agents/swarm/agentes/evidence.py:66` | `from factories.moments import signals as S` (dentro de `try`) | lazy | Fase 2 |
| 11 | `agents/swarm/agentes/fit.py:14` | `from factories.moments import features` | topo | Fase 2 |
| 12 | `agents/swarm/agentes/pool.py:23` | `from factories.moments import heuristic, llm as mllm` | topo | Fase 2 |
| 13 | `agents/swarm/agentes/pregate.py:18` | `from factories.moments import heuristic` | topo | Fase 2 |
| 14 | `agents/swarm/agentes/retention.py:11` | `from factories.moments import heuristic` | topo | Fase 2 |
| 15 | `edit/advanced.py:19` | `from factories.motion import elements as E` | topo | Fase 3 |
| 16 | `edit/preflight.py:821` | `from factories.motion import elements as hf_elements` | lazy | Fase 3 |
| 17 | `agents/swarm/agentes/visual_planner.py:20` | `from factories.motion import elements as E` | topo | Fase 3 |
| X1 | `edit/render.py:541` | `from factories.motion import interludes as MI` | lazy | exceção (Fase 3/4) |
| X2 | `edit/render.py:573` | `from factories.motion import interludes as MI` | lazy | exceção (Fase 3/4) |
| 18 | `edit/review.py:271` | `from factories.campaign.tracking import TrackingFile` (dentro de `try/except`) | lazy | Fase 4 |
| 19 | `reference/reference.py:85` | `from ..transcribe.transcribe import transcribe_words` | lazy | Fase 4 |

Contagem da regra genérica (segmento após `factories.<alvo>` ≠ `api`), considerando os 8 alvos que terão `api.py` após as 4 fases (`assets`, `edit`, `effects`, `vision`, `moments`, `motion`, `campaign`, `transcribe`): **28 violações na base** (0 fora da tabela acima), fechadas pelas 19 trocas das Fases 1-4, restando **1 exceção nomeada** (X1/X2 = `factories.motion.interludes`). Sem as exceções, o alvo é 0. Com os alvos atuais (`assets`, `edit`, `effects` apenas), a regra já dá 0.

Fronteiras que ficam fora (não-objetivos): `from factories import stages` (13 call sites citados na seção 2), `eval/cli.py:11` e `moments/cli.py:20 → sources.llc`, `transcribe/repair.py:100 → stages.units`, e todos os SCCs internos listados na seção 2 (o grafo tem 15 arquivos em ciclos: 10 do swarm + `assets/` 3 + `moments/` 2).

### 4.3 Já limpo (não tocar)

`download/asset.py:30,87 → assets.api`; os 12 imports de `edit → assets.api`; `edit → effects.api` (36 entradas AST, todas pela fachada); `edit → campaign` só em `review.py:271` (alvo da Fase 4); swarm `edit` 17/17 via `edit.api`.

## 5. Partes

Ordem de dependência: **Fase 1 → Fase 2 → Fase 3 → Fase 4** (a guarda genérica da Fase 4 só fecha com as fachadas 1-3 mergeadas). Cada fase é independente em código; nada de duas implementações em paralelo.

### Fase 1 — Fronteira `vision`: `vision/api.py` + `vision → edit` quebrado (`core/dictmerge.py`)

**O que muda**
1. Criar `app/factories/vision/api.py` (namespace package; **não** criar `__init__.py`), só re-exports:
```python
"""Porta única da factory vision para quem está fora dela (hoje: o edit). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from . import autocam, face, track, trackdoc
from .trackdoc import TrackDocument, TrackSemChavesError

__all__ = ["TrackDocument", "TrackSemChavesError", "autocam", "face", "track", "trackdoc"]
```
2. Criar `app/core/dictmerge.py` com o corpo de `edit/recipe.py:17-21` **idêntico** (só stdlib `copy`):
```python
"""Mescla profunda de dicts (receita e tracking). Pura: sem I/O, sem factories."""
from __future__ import annotations

import copy


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out
```
3. `app/factories/edit/recipe.py`: remover `import copy` (linha 4 — só `deep_merge` usava `copy`, linhas 18 e 20) e a `def deep_merge` (linhas 17-21); adicionar `from core.dictmerge import deep_merge` junto dos outros `from core...` (ordem alfabética: depois de `core.atomicio`, antes de `core.paths`). O nome `recipe.deep_merge` continua existindo por re-export (compat: `test_render_snapshots.py:48`, `apply_presets` linha 37, `load` linhas 174/182/183).
4. `app/factories/vision/track.py`: adicionar `from core.dictmerge import deep_merge` junto de `from core.atomicio ...` (linha 18) e trocar `params_of` (linhas 34-36) para:
```python
def params_of(recipe: dict) -> dict:
    return deep_merge(DEFAULTS, recipe.get("tracking") or {})
```
5. Trocar os 8 imports de `edit → vision` (mesmo ponto; alias preservado; lazy continua lazy):
   - `edit/camera_plan.py:22` → `from factories.vision.api import TrackDocument, TrackSemChavesError`
   - `edit/faceplace.py:10` → `from factories.vision.api import TrackDocument`
   - `edit/graph.py:15` → `from factories.vision.api import TrackDocument`
   - `edit/cli.py:181` → `from factories.vision.api import autocam as _AC_render`
   - `edit/montar.py:162` → `from factories.vision.api import face as VF`
   - `edit/montar.py:194` → `from factories.vision.api import autocam`
   - `edit/render.py:767` → `from factories.vision.api import track as T`
   - `edit/render.py:777` → `from factories.vision.api import TrackDocument, TrackSemChavesError`
   `vision/cli.py:32,114,115` **não** mudam: já usam `factories.edit.api` (porta pública de edit).

**Guardas novas em `app/tests/test_arquitetura.py`**
- `test_vision_api_sem_logica`: espelho de `test_effects_api_sem_logica` (linhas 188-193) para `factories/vision/api.py` (≤40 linhas, 0 `FunctionDef`/`AsyncFunctionDef`/`ClassDef`/`Lambda`).
- `test_vision_api_reexporta`: `api.track is track`, `api.trackdoc is trackdoc`, `api.TrackDocument is trackdoc.TrackDocument`, `api.TrackSemChavesError is trackdoc.TrackSemChavesError`, `api.face is face`, `api.autocam is autocam`.
- `test_factories_exceto_vision_so_importam_de_vision_pela_api`: mesmo laço de `test_factories_exceto_edit_so_importam_do_edit_pela_api` (linhas 150-161), com `d.name != "vision"` e `t[:2] == ["factories", "vision"] and len(t) >= 3 and t[2] != "api"`; `EXCECOES: list[str] = []` (vazia). Cobre `from factories.vision import track` porque `imports_of` expande para `factories.vision.track`.
- `test_vision_nao_importa_edit_fora_do_cli`: para `py_files(APP / "factories" / "vision")`, pulando `vision/cli.py`, zero `m == "factories.edit"` ou `m.startswith("factories.edit.")`; `EXCECOES` vazia. (`vision/cli.py` continua podendo importar `factories.edit.api`; a guarda de edit já o cobre.) A `test_vision_nao_importa_edit_camera` existente (175-179) permanece (sobreposição benigna).

**Critérios de aceite (AST/testes, não grep)**
- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` verde com as 4 guardas novas.
- `py -3.12 -m pytest app/tests/test_track.py app/tests/test_vision.py app/tests/test_graph_track.py app/tests/test_editing.py app/tests/test_render_snapshots.py -q` verde. `test_track.py:12` executa `params_of` no import; `test_render_snapshots.py:48` usa `R.deep_merge`.
- Smoke de import (raiz da worktree): `py -3.12 -c "import sys; sys.path.insert(0, 'app'); import factories.edit.api, factories.vision.api, factories.vision.track; print('ok')"` sem erro de ciclo.
- Check de AST do próprio diff: `vision/track.py` sem `factories.edit.*`; `edit/**` sem `factories.vision` com terceiro segmento ≠ `api`.

**Riscos e testes-alvo**
- `edit.graph`/`camera_plan`/`faceplace` passam a carregar `vision.api`, que carrega `vision.track`/`face`/`autocam` (numpy já estava no import de `edit.api`; mediapipe continua lazy em `vision/face.py:22-30`). Sem mudança de saída.
- `deep_merge.__module__` passa de `factories.edit.recipe` para `core.dictmerge`; só afetaria introspecção/pickle, inexistente no repo. Comportamento idêntico (corpo copiado).
- Testes-alvo: `test_track.py`, `test_vision.py`, `test_graph_track.py`, `test_editing.py`, `test_render_snapshots.py`, `test_arquitetura.py`.

### Fase 2 — Fronteira `moments`: `moments/api.py` + rotear o swarm

**O que muda**
1. Criar `app/factories/moments/api.py`:
```python
"""Porta única da factory moments para quem está fora dela (hoje: o swarm). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from . import features, heuristic, llm, signals

__all__ = ["features", "heuristic", "llm", "signals"]
```
2. Trocar os 6 imports do swarm (mesmo ponto; topo continua topo, lazy continua lazy; alias preservado):
   - `agents/swarm/agentes/evidence.py:13` → `from factories.moments.api import heuristic`
   - `agents/swarm/agentes/evidence.py:66` → `from factories.moments.api import signals as S` (continua dentro do `try/except`)
   - `agents/swarm/agentes/fit.py:14` → `from factories.moments.api import features`
   - `agents/swarm/agentes/pool.py:23` → `from factories.moments.api import heuristic, llm as mllm`
   - `agents/swarm/agentes/pregate.py:18` → `from factories.moments.api import heuristic`
   - `agents/swarm/agentes/retention.py:11` → `from factories.moments.api import heuristic`
   Os usos (`heuristic.unit_features`, `heuristic.find_moments`, `features.RE_SPONSOR`, `signals.marks/load`, `llm._clean_overlay`, `llm.CJK`, `llm.ingest`) não mudam.

**Guardas novas em `app/tests/test_arquitetura.py`**
- `test_moments_api_sem_logica` (≤40 linhas, 0 def/class/lambda).
- `test_moments_api_reexporta`: `api.heuristic is heuristic`, `api.features is features`, `api.llm is llm`, `api.signals is signals`.
- `test_factories_exceto_moments_so_importam_de_moments_pela_api`: laço em `fc.FACTORIES_DIR` exceto `moments` (como o da Fase 1), `t[:2] == ["factories", "moments"] and len(t) >= 3 and t[2] != "api"`, `EXCECOES: list[str] = []` (vazia). `py_files` desce em `agents/swarm/agentes` automaticamente.

**Critérios de aceite**
- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` verde com as 3 guardas novas.
- `py -3.12 -m pytest app/tests/test_moments_quality.py app/tests/test_moments_llm_banda.py app/tests/test_signals.py app/tests/test_mining.py app/tests/test_swarm_pool.py app/tests/test_swarm_nota.py app/tests/test_swarm_lacunas.py app/tests/test_swarm_dur_band.py -q` verde.
- Smoke de import: `py -3.12 -c "import sys; sys.path.insert(0, 'app'); import factories.agents.swarm.agentes.evidence, factories.agents.swarm.agentes.pool; print('ok')"`.
- AST: nenhum `factories.moments` com terceiro segmento ≠ `api` fora de `moments/`.

**Riscos e testes-alvo**
- `moments/api.py` importa `signals` junto, que puxa `numpy`/`core.audio` já no import de `evidence`/`pool` (antes `signals` era lazy em `evidence.py:66`). `numpy` é dependência obrigatória (`pyproject.toml`: `numpy` em `[project].dependencies`); aceito salvo decisão contrária do controller (D2).
- `llm._clean_overlay` (usado em `pool.py:410`) continua acessível via módulo `llm` re-exportado; não é API nova nem renomeação.
- Testes-alvo: os listados acima + `test_arquitetura.py`.

### Fase 3 — Fronteira `motion`: `motion/api.py` (`elements`) + rotear edit/swarm

**O que muda**
1. Criar `app/factories/motion/api.py` **só com `elements`** (não importar `interludes` — ver X1/X2):
```python
"""Porta única da factory motion para quem está fora dela (hoje: edit e swarm). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`).
`interludes` fica fora da porta: importá-lo dispara `ai_templates.load_all()`/montagem do catálogo no import (`interludes.py:36-42`); o render o carrega lazy."""
from . import elements

__all__ = ["elements"]
```
2. Trocar os 3 imports de `elements` (mesmo ponto; alias preservado):
   - `edit/advanced.py:19` → `from factories.motion.api import elements as E`
   - `edit/preflight.py:821` → `from factories.motion.api import elements as hf_elements`
   - `agents/swarm/agentes/visual_planner.py:20` → `from factories.motion.api import elements as E`
3. `edit/render.py:541,573` **não mudam** (`from factories.motion import interludes as MI`, lazy; exceção X1/X2).

**Guardas novas em `app/tests/test_arquitetura.py`**
- `test_motion_api_sem_logica` (≤40 linhas, 0 def/class/lambda).
- `test_motion_api_reexporta`: `api.elements is elements`; `"interludes" not in api.__all__`; `"interludes" not in vars(api)` (o módulo não importa interludes no import).
- `test_factories_exceto_motion_so_importam_de_motion_pela_api`: laço em `fc.FACTORIES_DIR` exceto `motion`; `t[:2] == ["factories", "motion"] and len(t) >= 3 and t[2] != "api"`; `EXCECOES = {("factories/edit/render.py", "factories.motion.interludes")}` (par arquivo/módulo; `rel = p.relative_to(APP).as_posix()`); exceção documentada no docstring (import-time do interludes). Hoje o único resto é X1/X2.

**Critérios de aceite**
- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` verde (guarda com a única exceção X).
- `py -3.12 -m pytest app/tests/test_motion_styles.py app/tests/test_interludes.py app/tests/test_advanced.py app/tests/test_effects_motion.py app/tests/test_render_interludes_findings.py app/tests/test_render_merge_findings.py app/tests/test_moments_llm_banda.py app/tests/test_swarm_contrato_comandos.py -q` verde.
- Smoke de import: `py -3.12 -c "import sys; sys.path.insert(0, 'app'); import factories.motion.api; assert 'factories.motion.interludes' not in sys.modules; print('ok')"` (importar `motion.api` não pode carregar interludes).
- AST: único `factories.motion.*` profundo fora de `motion/` é `factories.motion.interludes` em `edit/render.py:541,573`.

**Riscos e testes-alvo**
- `edit/advanced.py` é importado por `edit/api.py` (topo); `motion/api.py` agora entra no import de `edit.api`, carregando só `motion.elements` (já era carregado por `advanced.py:19` top-level) e `motion.styles` (via `elements.py:14`). Zero carga nova de `interludes`. `visual_planner.py:20` já era topo.
- Se outro consumidor futuro precisar de `interludes`, a decisão é deliberada: ou aceitar a carga no import, ou criar mecanismo lazy fora de `api.py` (não agora).
- Testes-alvo: os listados acima + `test_arquitetura.py`.

### Fase 4 — Fronteiras pequenas (`campaign`, `transcribe`) + guarda genérica

**O que muda**
1. Criar `app/factories/campaign/api.py`:
```python
"""Porta única da factory campaign para quem está fora dela (hoje: edit/review). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from .tracking import TrackingFile

__all__ = ["TrackingFile"]
```
2. Criar `app/factories/transcribe/api.py`:
```python
"""Porta única da factory transcribe para quem está fora dela (hoje: reference). Só re-exports: nada de lógica aqui (guarda em `tests/test_arquitetura.py`)."""
from .transcribe import transcribe_words

__all__ = ["transcribe_words"]
```
3. Trocar os 2 imports (lazy permanece lazy; aliases nenhum):
   - `edit/review.py:271` → `from factories.campaign.api import TrackingFile` (dentro do `try/except Exception` de `_saida_postada`; continua dentro).
   - `reference/reference.py:85` → `from ..transcribe.api import transcribe_words` (dentro de `transcribe()`; mesmo ponto).

**Guardas novas em `app/tests/test_arquitetura.py`**
- `test_campaign_api_sem_logica` + `test_campaign_api_reexporta` (`api.TrackingFile is tracking.TrackingFile`).
- `test_transcribe_api_sem_logica` + `test_transcribe_api_reexporta` (`api.transcribe_words is transcribe.transcribe_words`).
- `test_factories_com_api_so_sao_importadas_pela_api` (genérica; substitui a necessidade de guardas específicas futuras):
```python
EXCECOES: set[tuple[str, str]] = {("factories/edit/render.py", "factories.motion.interludes")}
alvos = [(d, nome) for d, nome in fc.iter_dirs() if (d / "api.py").is_file()]
# para cada (d_fonte, nome_fonte) de fc.iter_dirs() e cada p em py_files(d_fonte):
#   rel = p.relative_to(APP).as_posix()
#   para cada m em imports_of(p, APP):
#     t = m.split(".")
#     se t[0] != "factories" ou len(t) < 3: continua
#     para cada (d_alvo, nome_alvo):
#       partes = nome_alvo.split(".")
#       se nome_fonte == nome_alvo ou nome_fonte.startswith(nome_alvo + "."): continua  # dentro da própria factory
#       se t[1:1+len(partes)] != partes: continua
#       se len(t) > 1+len(partes) e t[1+len(partes)] == "api": continua
#       se (rel, m) in EXCECOES: continua
#       ruins.append(f"{rel} -> {m}")
# assertEqual(ruins, [])
```
  `fc.iter_dirs()` cobre o grupo `agents` (`agents.swarm`, `agents.models`); alvos de hoje: `assets`, `campaign`, `edit`, `effects`, `moments`, `motion`, `transcribe`, `vision`. Limitação conhecida (igual às guardas atuais): `from factories import <alvo>` puro (sem terceiro segmento) não é flagrado; hoje há 0 ocorrências (só `from factories import stages`, sem api). Registrar como minor se o revisor achar relevante.
- As guardas específicas das Fases 1-3 permanecem (duplicação benigna; diagnóstico mais rápido por factory), como aconteceu com `test_swarm_so_importa_do_edit_pela_api` no PR #48.

**Critérios de aceite**
- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` verde; a guarda genérica só pode ter a exceção X (`factories/edit/render.py`, `factories.motion.interludes`).
- `py -3.12 -m pytest app/tests/test_campaign_tracking_postiz.py app/tests/test_clip_review.py app/tests/test_cli_registry.py app/tests/test_transcribe_repair.py app/tests/test_media_probe.py -q` verde.
- Smoke: `py -3.12 -c "import sys; sys.path.insert(0, 'app'); import factories.campaign.api, factories.transcribe.api, factories.edit.review; print('ok')"`.
- Varredura AST independente (script descartável, fora do repo) com a mesma regra da guarda: 0 ruins com a exceção X.

**Riscos e testes-alvo**
- `campaign/api.py` puxa `campaign.tracking` → `markdown_it` apenas quando `edit.review._saida_postada` rodar (continua lazy; `import factories.edit.api` não carrega `markdown_it`, medido).
- `transcribe/api.py` importa `transcribe.py` (só stdlib/`core` no topo; `faster_whisper` continua lazy em `transcribe.py:132,192`).
- `edit/review.py:271` está dentro de `try/except Exception: return False`; trocar só o caminho do import preserva o fallback.
- Testes-alvo: os listados acima + `test_arquitetura.py`.

## 6. Orquestração (implementador → revisor → controller)

Por fase, nesta ordem: subagente implementador → subagente revisor (spec contra este plano + qualidade) → controller julga os pontos → divergência material volta ao implementador → havendo acordo, **o controller faz o commit/merge da fase** na branch `feat/desacoplamento-ciclo2` e só então a próxima fase começa. Nunca dois implementadores em paralelo.

Evidência obrigatória por fase (no relatório do implementador e conferida pelo revisor):
- diff dos arquivos da fase (sem tocar em mais nada);
- comandos de teste rodados e saída resumida (não só "passou");
- saída das guardas novas (nomes dos testes + verde) e o smoke de import;
- confirmação de que imports lazy continuaram no mesmo ponto (lazy) e top-level no mesmo ponto;
- zero alteração em `settings/`, receitas, `bruto/`, `outputs`, mensagens ao usuário.
- O revisor deve checar: superfície exata de cada `api.py` (`__all__`, sem lógica, ≤40 linhas), ausência de import de `factories.edit` em `vision` fora do cli, exceção X documentada, nomes/linhas do plano, e se algum minor surgiu → controller garante registro em `docs/debitos/README.md` **neste ciclo** (regra DT-019; ver seção 9).

## 7. Verificação final do PR

- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` inteiro verde.
- Suítes-alvo das 4 fases verdes (seção 5); se o tempo permitir, suíte completa (`py -3.12 -m pytest app/tests -q`).
- Varredura AST independente (script descartável fora do repo): 0 imports de `factories.<alvo>` com terceiro segmento ≠ `api` fora do próprio alvo, exceto X; `vision` (exceto `cli.py`) sem `factories.edit`; `vision/track.py:params_of` sem `factories.edit`.
- Smokes de import das 5 fachadas novas + `factories.edit.api`.
- `graphify update .` após o merge final (regra do repo; só AST, sem custo de API; `graphify-out/` é ignorado e **não** vai no commit). Lembrar que o grafo não vê parte dos lazy imports — o aceite é AST/teste.
- Relatório final: feito / falhou / pulado / risco. Push e abertura de PR no remoto só com OK explícito do usuário.

## 8. Riscos e decisões para o controller julgar

- **D1 — `motion.interludes` fora da fachada (exceção X).** `interludes.py:36-42` executa `ai_templates.load_all()` e monta `CATALOG` no import; `edit/render.py:541,573` o importam lazy de propósito. Pôr `interludes` em `motion/api.py` faria `edit.api` (que importa `advanced.py` → `motion.api`) carregar catálogo/leituras de disco no import. Decisão proposta: manter exceção explícita `("factories/edit/render.py", "factories.motion.interludes")` nas guardas (Fase 3 e genérica). Alternativa rejeitada neste ciclo: refatorar `interludes.py` para carga lazy (mexe em comportamento de import/catálogo).
- **D2 — `moments/api.py` exporta `signals` (numpy ansioso).** `evidence.py:66` importava `signals` lazy dentro de `try`; com a fachada, `moments.api` importa `signals`→`numpy`/`core.audio` já no topo (`pyproject.toml` lista `numpy` como dependência obrigatória; `core.audio:8` já importa numpy). Decisão proposta: aceitar (medido: `pool` hoje não carrega numpy; passa a carregar, sem mudança de saída e com numpy garantido no projeto). Alternativa: excluir `signals` de `moments/api.py` e manter `evidence.py:66` como exceção nomeada (mais uma exceção). Controller escolhe; se aceitar, registrar o fato no progresso.
- **D3 — Ordem e guarda genérica.** A Fase 4 só pode ser mergeada depois das Fases 1-3 (a genérica varre `vision`, `moments`, `motion` também). Se o controller decidir cortar a Fase 4, as guardas específicas 1-3 continuam valendo, mas `campaign`/`transcribe` ficam profundos e sem genérica.
- **D4 — Custo de import da Fase 1.** `edit/graph.py`, `edit/camera_plan.py` e `edit/faceplace.py` (topo) passam a carregar `vision.api` → `vision.track`/`face`/`autocam`. Medido que `import factories.edit.api` já carrega numpy; `vision.face` mantém MediaPipe lazy (`face.py:22-30`); `markdown_it`, PIL e `motion.interludes` seguem fora. Sem mudança de saída.
- **D5 — Fora de escopo com débito.** `transcribe/repair.py:100 → stages.units` (estágio importando estágio), `sources.llc` sem fachada (biblioteca), `from factories import stages` (13 sites), usos privados cross-factory (`llm._clean_overlay` em `pool.py:410`; `TrackDocument._from_dict_allow_empty` em `render.py:784`) e a limitação de `from factories import <alvo>` nas guardas. Ficam como são; ver seção 9.
- **D6 — `edit/api.py` docstring** ainda diz "hoje: o swarm e o cli de assets" (linha 1), desatualizada já no PR #48. Cosmético; não faz parte do aceite (não alterar evita churn no arquivo mais sensível).

## 9. Débitos e observações (regra DT-019)

Regra do ciclo: todo Minor/Important não bloqueante da revisão entra em `docs/debitos/README.md` **no mesmo ciclo** (linhas 11-12; DT-019 na linha 56), com origem, impacto, severidade (A/B/C), evidência e gatilho; itens resolvidos vão para **Pagos**. O ledger é editado pelo implementador/controller na fase em que o ponto surgir, não só anotado em `.superpowers/sdd/`.

Candidatos já vistos neste desenho (registrar se o controller confirmar que ficam fora):
- **B/C — `transcribe/repair.py:100` importa `factories.stages.units`** (`DEFAULTS`, `build_units`): estágio importando estágio (princípio 1, `06-principios-e-portas.md`). Gatilho: próxima mudança em `build_units`/unidades ou ao criar estágio novo que reaproveite a função; pagar movendo `DEFAULTS`/`build_units` para `core` (exige ajustar registro/testes de `stages`).
- **C — `motion/interludes` fora da fachada por efeito de import** (`interludes.py:36-42` carrega catálogo/`ai_templates`; exceção nas guardas). Gatilho: se outro módulo precisar de `interludes` ou se a carga no import virar custo perceptível; pagar tornando a carga do catálogo lazy (cuidado: comportamento de import).
- **C — `factories/sources` (biblioteca) importada profunda** por `eval/cli.py:11` e `moments/cli.py:20` (`llc`). Gatilho: se a regra "toda factory tem api" for estendida a bibliotecas; hoje `sources` é explicitamente biblioteca sem `factory.json`.
- **C — usos privados cross-factory**: `moments.llm._clean_overlay` em `agents/swarm/agentes/pool.py:410`; `vision.trackdoc.TrackDocument._from_dict_allow_empty` em `edit/render.py:784`. Gatilho: ao mexer nessas funções/contrato de `trackdoc`/`llm`; pagar expondo versão pública ou mantendo contrato documentado.
- **C — guardas aceitam `from factories import <alvo>` sem terceiro segmento** (mesma limitação de `test_factories_exceto_edit_...`): 0 ocorrências hoje; gatilho: primeira ocorrência real (aí trocar por análise por instrução AST).
- **C — `edit/api.py:1` docstring desatualizada** (D6); gatilho: próxima edição de `edit/api.py`.
