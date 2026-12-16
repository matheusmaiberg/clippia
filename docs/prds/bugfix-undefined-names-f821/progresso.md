# Progresso - bugfix-undefined-names-f821

- [x] Fase única - corrigir 8 F821 / 3 NameErrors reais (commit `3919dec`).
- [x] Verificação final (ruff, testes, smoke) e registro.

## Fase única
Completa (commit `3919dec`). Implementador: DONE; revisor: spec OK + qualidade APROVADO, 0 achados.
Correções:
- `app/factories/agents/swarm/agentes/creator.py`: import local `from factories.edit.api import cards as cards_mod` em `clean_titles()` (respeita guarda swarm->edit.api).
- `app/factories/edit/api.py`: re-export puro de `cards` (+ `__all__`), sem lógica.
- `app/factories/effects/cli.py`: `iter_clip_folders` no import de topo (`core.cliplayout`) e `avaliar_linha_base_com_candidatos` no import de `factories.effects.core.eval`.
- `app/core/llm_setup.py`: `from pathlib import Path`.
- `app/core/campaign_cfg.py` / `app/core/llm_client.py`: `TYPE_CHECKING` + import guardado para `CampaignPolicy` / `RateLimiter` (runtime preservado).
- `app/factories/edit/render.py`: `TYPE_CHECKING` + `from factories.vision.api import TrackDocument` (via `vision.api`, compatível com guarda AST).

## Verificação final (controller, fresca - 2026-12-16)
- `py -3.12 -m ruff check app --select F821 --output-format=concise` -> `All checks passed!`
- Reprodução pós-fix (PYTHONPATH=app): `creator.clean_titles(['He said "can we please have him"'], env)` -> `(['He said "can we please have him"'], [])` (sem NameError).
- Smoke: `factories.effects.cli` expõe `iter_clip_folders` e `avaliar_linha_base_com_candidatos` (namespace True/True); módulos tocados importam OK.
- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` -> **36 passed**.
- `py -3.12 -m pytest app/tests/test_effects_eval.py app/tests/test_effects_intent_eval.py app/tests/test_scorecard_cards.py app/tests/test_editing.py -q` -> **91 passed, 2 subtests, 5 warnings** (warnings pré-existentes de alias de receita).
- Sem mudança em settings/receitas/bruto/.llc. Não rodei clip-review/gatilhos-approve/render. Sem push/PR.

## Observações / riscos
- `edit/api.py` ampliou superfície com re-export puro `cards` (compatível com guardas de fachada/arquitetura).
- Import local redundante de `iter_clip_folders` permanece em `effects/cli.py:_coletar_revisoes` (inofensivo; não bloqueante; sem DT novo).
