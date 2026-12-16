# Desacoplamento — fundações seguras (PR, escopo escolhido pelo usuário)

Status: **desenho para revisão por subagente antes de implementar.** Nenhum código alterado ainda.
Data: 2026-12-16 · Branch: `feat/desacoplamento-fundacoes` (worktree isolada, base `cb2b86b`) · Diagnóstico: método 1 (SCC + direção/fronteira + profundo/privado, conferido em código).

## 1. Objetivo

Eliminar, sem mudar comportamento, os três acoplamentos de fronteira mais seguros do diagnóstico:
(1) `edit → effects.core.*` profundo sem fachada; (2) dependência reversa `vision → edit.camera.frame_rgb` sustentada por import lazy anti-ciclo; (3) bypasses de `factories/edit/api.py` por factories fora do swarm.

## 2. Não-objetivos (follow-up explícito)

- SCCs internos: swarm (7 arquivos), `edit/helpers↔render`, `moments heuristic↔features`, `assets manifest↔meta↔catalog`.
- Imports sem `api.py` no alvo fora deste escopo: `swarm → moments`, `edit/swarm → motion`, registro `from factories import stages`.
- Imports dinâmicos/`importlib`, subprocess entre comandos, `desktop/` e `docs/`.
- Qualquer mudança de comportamento, output, `settings/*.yaml` ou render de clipe.

## 3. Restrições duras (AGENTS.md)

- `bruto/` e `.llc` somente leitura; nenhuma flag de CLI muda diretório de saída.
- Swarm continua importando `edit` só por `factories/edit/api.py` (hoje limpo, 17/17).
- `core/` não importa `factories/` nem `cli/` (guarda existente em `tests/test_arquitetura.py:114`).

## 4. Partes (agrupadas por contexto/similaridade; ordem = dependência)

### Parte 1 — Contexto effects/edit: fachada `effects/api.py`
- Criar `app/factories/effects/api.py` só com re-exports (espelhar `edit/api.py:1-6`): `Registry`, `get_registry`, `reset_registry`, `EffectContext`, `Fmt`, `AssetView`, `FxOut`, `mesclar_achados`, `validar_conflitos`, `ativos_do_clip`, `carregar_gatilhos`. Sem lógica (0 def/class). Incluir as três funções de `conflicts` é obrigatório: `helpers.py:22,26-27` usa `CF.validar_conflitos`, `CF.ativos_do_clip` e `CF.mesclar_achados` — fachada só com `mesclar_achados` estoura `NameError` lazy em runtime (apontado na revisão do PRD, C1).
- Trocar os 10 imports profundos do edit para a fachada: `edit/graph.py:11-13`, `edit/render.py:31`, `edit/helpers.py:22-23,176,204` (reescrever `helpers.py:26-27` com as três funções re-exportadas, sem alias de módulo), `edit/broll_plan.py:326`, `edit/people.py:61`. Os três call sites lazy de `carregar_gatilhos` (`helpers.py:176`, `broll_plan.py:326`, `people.py:61`) continuam lazy, importando da fachada dentro da função; aceitar que `graph.py`/`render.py` (top-level) passam a carregar `triggers` no import — `effects/core/triggers.py:14-39` só tem stdlib/`core.texttokens`/constantes (revisão I3).
- Guardas novas em `tests/test_arquitetura.py`: (a) `factories/edit` não importa `factories.effects.core.*`; (b) `test_effects_api_sem_logica` espelhado de `test_edit_api_sem_logica:156-161` (≤40 linhas, 0 def/class) para a nova fachada (revisão M1).
- Aceite: `grep factories.effects.core` em `app/factories/edit` = 0; testes de arquitetura + effects relevantes passam.

### Parte 2 — Contexto vision/camera: `frame_rgb` (e `scene_cuts`) saem do edit
- Mover `frame_rgb` (`edit/camera.py:108-116`) **e `scene_cuts`** (`edit/camera.py:179-183`, corpo idêntico dos dois) para módulo novo em `core/` (`app/core/frame.py`), importável sem `factories`. Decisão da revisão (C2): mover os dois em vez de exceção na guarda — `vision/track.py:453` importa `scene_cuts_for` de `camera.scene_cuts` (chamado em `track.py:490`); só `frame_rgb` sairia deixando o aceite "zero import de `edit.camera` em `vision/`" falso.
- `edit/camera.py` re-exporta `frame_rgb` e `scene_cuts` de `core.frame` (compat: consumidores internos do edit e via `api.camera` não mudam).
- `vision/face.py:87-88` passa a importar `frame_rgb` de `core.frame`; `vision/track.py:453` passa a importar `scene_cuts` de `core.frame` e `:534,541` passam a usar `frame_rgb` de `core.frame`, removendo os imports lazy anti-ciclo de `factories.edit.camera`.
- Guarda nova: `factories/vision` não importa `factories.edit.camera`.
- Aceite: zero import de `edit.camera` em `vision/`; suíte relevante (vision/camera/face/track) passa — reutilizar testes existentes de `frame_rgb` se houver, senão registrar o gap no progresso.

### Parte 3 — Contexto fronteira do edit: completar `api.py` e fechar bypasses
- `edit/api.py`: acrescentar o módulo `review` aos imports/`__all__` (hoje ausente; só re-export, guarda de ≤40 linhas/0 def continua válida).
- Trocar bypasses para a porta pública, mantendo aliases locais (`post as P`, `recipe as R` etc.):
  - `campaign/postsend.py:298,314` (`edit.post`)
  - `audit/cli.py:15,101` (`edit.recipe`, `edit.helpers`, `edit.resolve`)
  - `status/cli.py:55` (`edit.review`)
  - `vision/track.py:35` (`edit.recipe.deep_merge`), `vision/cli.py:32,114,115` (`edit.recipe`/`edit.render`/`edit.timeline.Timeline`) (revisão M3: listar os três)
- Cada import trocado fica **no mesmo ponto onde já está** (lazy onde já é lazy; só `audit/cli.py:15` permanece top-level) — subir import de `vision` para o topo recria risco de ciclo `vision ↔ edit.api` (revisão I2). Os lazy inversos (`edit/render.py:766`, `edit/montar.py:162,194` → vision) não são tocados neste PR.
- Guarda nova em `tests/test_arquitetura.py`: generalizar `test_swarm_so_importa_do_edit_pela_api` para **todas as factories exceto `edit`** — qualquer import de `factories.edit.*` com terceiro segmento ≠ `api` é violação, exceções = lista vazia nomeada. Cobre inclusive quem já está conforme (`assets/cli.py:62`, `agents/swarm`) sem precisar enumerar pastas (revisão I1).
- Aceite: guarda AST verde com exceções vazias. Não usar `grep "factories.edit"` como aceite — apanha docstring/comentário (`effects/cli.py:605`, `effects/lib/audio/sfx/cue/build.py:15`); a guarda via `imports_of` ignora strings (revisão M2).

## 5. Orquestração (como o usuário pediu)

Por parte, nesta ordem: subagente implementador → subagente revisor (spec + qualidade, contra este plano) → eu julgo os pontos do revisor → se houver divergência material, volta ao implementador; havendo acordo, **eu faço o merge/commit da parte** na branch do PR e só então a próxima parte começa. Nunca dois implementadores em paralelo. Evidência por parte: diff, comandos de teste rodados e saída resumida.

## 6. Verificação final do PR

- `test_arquitetura.py` inteiro verde; suítes tocadas por parte verdes.
- `grep` dos três alvos zerado (items 4.1–4.3).
- `graphify update .` após o merge final (regra do repo) — só AST, sem commitar grafo se não for o padrão vigente; registrar no progresso.
- Relatório final: feito / falhou / pulado / risco. Push e abertura de PR no remoto só com OK explícito.

## 7. Riscos

- A branch de origem do usuário (`fix/cr-cdp-attach`, checkout principal) tem `app/factories/edit/graph.py` modificado não commitado; este PR parte de `cb2b86b` — o merge final nessa branch pode conflitar nessa linha de import. Nada do checkout principal é tocado aqui.
- `helpers.py` usa `conflicts as CF` (módulo) em 3 funções (`helpers.py:26-27`); a fachada precisa re-exportar as três (`mesclar_achados`, `validar_conflitos`, `ativos_do_clip`) ou o erro só aparece em runtime lazy — ver C1 da revisão.
- `reset_registry` é re-exportado "para testes" (`graph.py:11`) — manter na fachada.
