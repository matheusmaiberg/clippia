# Plano de implementação — PRD Integração spec × plano × camada

**PRD:** `prd.md` · **Pré-requisitos:** Q1 respondida (§11 do PRD); PRD-2 (planejador) fechado para a F1 completa — a **F0 é independente** e pode ir antes. **Status:** proposto, aguardando OK.

## F0 — Quick-wins (independentes, antes de tudo)

- [ ] **RF1 cache**: `render_key` += sha(itens do plano resolvido) + sha1 dos arquivos. Teste: mutar `arquivo` no `broll.md` entre 2 execuções ⇒ 2ª re-renderiza (hoje falha).
- [ ] **RF3 (parte render)**: `resolve_extras` lê `max_s` de `broll_cadencia(recipe)`; literal `2.0` removido. Teste: receita com `max_s: 3.0` (fixture) planeja/aprova/renderiza.

**Arquivos:** `app/factories/agents/swarm/make.py`, `app/factories/edit/render.py`, `app/tests/test_workflow_eficiencia.py` (cache), `app/tests/test_broll_trava.py`.
**Rollback:** reverter cada arquivo (são independentes). Nota R3: a chave nova invalida caches existentes uma vez — aceito e nomeado.

## F1 — Contrato único de integração (RF2, RF4, RF5)

- [ ] `edit/broll_resolve.py`: `spec_efetivo` (regra Q1), `resolver(items) -> (items, findings)`, `resolve_broll_file` migrado do render.
- [ ] `helpers._plano_broll` e `render.resolve_extras` consomem a função única (findings × raise conforme modo).
- [ ] `montar_spec`: não preserva `broll[]` anterior sem origem (Q2).
- [ ] Contrato do graph (RF5): item sem path absoluto ⇒ ERRO nomeado; teste com `C:/...` e com `asset:` cru.

**Arquivos:** `app/factories/edit/broll_resolve.py` (novo), `helpers.py`, `render.py`, `montar.py`, `graph.py` (só a guarda), testes `test_broll_*.py`/`test_preflight*`.
**Rollback:** `spec_efetivo` desligável por flag interna até a suíte fechar; regras antigas voltam por revert.

## F2 — Params único ponta a ponta (RF3)

- [ ] Planner (PRD-2), `broll_findings` e render leem o mesmo `params(recipe)`.
- [ ] Teste de consistência: `effect.json` (anchor/density) × receita default — falha se divergir.
- [ ] Comentário stale de `download/asset.py:32` corrigido (só o comentário; `DUR_MAX_S=20` de download é outra coisa).

**Arquivos:** `app/factories/edit/preflight.py`, `app/factories/effects/lib/video/broll/fullscreen/effect.json` (só se o teste exigir correção), testes de efeitos.
**Rollback:** defaults locais voltam; nenhum formato persiste.

## F3 — Um caminho de desenho (RF6) — FECHADO (issue #42)

- [x] Paridade efeito × inline: goldens de filtro + paridade filtros/inputs nos casos base/settle/blur/alpha/`fit`/box/speed/item speed/blur-alpha sem `in_s` (comando ffmpeg idêntico ⇒ frames idênticos).
- [x] Filtro do efeito com <2 filtros ⇒ ERRO nomeado (fim do fallback silencioso); efeito ausente no Registry ⇒ ERRO nomeado.
- [x] `_broll_inline` removido; `test_graph_broll_music`/`test_effects_broll*` verdes.

**Arquivos:** `app/factories/edit/graph.py`, `app/tests/golden/recipes/*broll*` (diff revisado).
**Rollback:** restaurar `_broll_inline` do commit anterior (a remoção é o último commit da fase, isolado).

## Fora deste plano

Biblioteca (PRD-1), planejador/textos (PRD-2), qualquer escrita em `Cortes/` real, receitas `janela-*` do WIP atual.
