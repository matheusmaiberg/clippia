# PRD - Bugfix: nomes indefinidos (F821) / NameError em runtime

## 1. Contexto

Ca?a de bugs ap?s o ciclo `desacoplamento-fachadas-restantes` (branch local `feat/desacoplamento-ciclo2`, base p?s `a4cc8ad`).
Varredura est?tica: `py -3.12 -m ruff check app --select F821 --output-format=concise` reportou 8 nomes indefinidos.
Confirma??o em runtime (`PYTHONPATH=app`, Python 3.12, worktree):

- `factories.agents.swarm.agentes.creator.clean_titles(['He said "can we please have him"'], env)` levanta `NameError: name 'cards_mod' is not defined` (caminho de t?tulo com cita??o). Caminho sem cita??o funciona.
- `factories.effects.cli` importa, mas n?o exp?e `iter_clip_folders` nem `avaliar_linha_base_com_candidatos` em `__dict__`; `_candidatos_detetores_por_clip` chama `iter_clip_folders()` sem import no escopo da fun??o; `cmd_eval` chama `avaliar_linha_base_com_candidatos()` mas o s?mbolo n?o foi importado do bloco `factories.effects.core.eval`.
- Os outros 5 F821 s?o anota??es com `from __future__ import annotations` (postergadas) e n?o quebram import/execu??o hoje, mas s?o erros de lint reais e ru?do de manuten??o.

Evid?ncia bruta: `.superpowers/sdd/desacoplamento-ciclo2/bughunt-evidence.txt`.

## 2. Objetivo

Eliminar os 8 F821 e os 3 NameErrors reais, sem mudan?a de comportamento funcional fora da corre??o do bug.

## 3. Escopo

### Fase ?nica (bugfix)

Arquivos-alvo (mudan?a m?nima):

- `app/factories/agents/swarm/agentes/creator.py` ? importar `cards_mod` de forma compat?vel com a guarda de arquitetura (`agents/swarm` s? importa `factories.edit` via `api`): `from factories.edit.api import cards as cards_mod`.
- `app/factories/edit/api.py` ? re-exportar `cards` (necess?rio para o import acima). Mant?m contrato "s? re-exports, sem l?gica" (adiciona apenas import + nome em `__all__`).
- `app/factories/effects/cli.py` ? (a) adicionar `avaliar_linha_base_com_candidatos` ao import de `factories.effects.core.eval`; (b) tornar `iter_clip_folders` dispon?vel para `_candidatos_detetores_por_clip` (import local na fun??o, consistente com `_coletar_revisoes`, ou import de m?dulo; preferir local na fun??o para n?o mexer no topo desnecessariamente).
- `app/core/campaign_cfg.py` ? tornar `CampaignPolicy` resolv?vel para an?lise est?tica sem import circular em runtime (`from typing import TYPE_CHECKING` + import sob TYPE_CHECKING).
- `app/core/llm_setup.py` ? importar `Path` (`from pathlib import Path`), pois a anota??o usa `Path`.
- `app/core/llm_client.py` ? tornar `RateLimiter` resolv?vel para an?lise est?tica (j? importado dentro de `__init__`; adicionar import sob TYPE_CHECKING).
- `app/factories/edit/render.py` ? tornar `TrackDocument` resolv?vel para an?lise est?tica (anota??o string postergada j? existe; adicionar import sob TYPE_CHECKING de `factories.vision.api` / s?mbolo `TrackDocument`).

Fora de escopo (n?o tocar): `except Exception: return/pass` silenciosos (risco comportamental; se houver achado de revis?o, vira d?bito DT), assinaturas p?blicas, receitas, `settings/*.yaml`, `bruto/`, `.llc`, render/clip-review/gatilhos-approve.

## 4. Crit?rios de aceite

- `py -3.12 -m ruff check app --select F821 --output-format=concise` => sem erros.
- Reprodu??o do bug do creator deixa de levantar `NameError` e retorna resultado v?lido para o caso com cita??o literal.
- `factories.effects.cli` passa a resolver `iter_clip_folders` e `avaliar_linha_base_com_candidatos` (inspe??o de globals/source/import + smoke controlado).
- `py -3.12 -m pytest app/tests/test_arquitetura.py -q` verde (guarda swarm->edit.api preservada; `edit/api.py` continua sem l?gica).
- Su?tes relevantes verdes: `app/tests/test_effects_eval.py app/tests/test_effects_intent_eval.py app/tests/test_scorecard_cards.py app/tests/test_editing.py -q` (ampliar se tocar ?rea coberta).
- Sem mudan?a de settings/receitas/docs fora deste PRD/progresso.

## 5. Riscos

- Adicionar `cards` ao `edit/api.py` amplia a superf?cie da fachada: re-export puro, consistente com uso interno do edit; guarda de "s? re-exports" permanece v?lida.
- `creator.py` n?o tem usos diretos encontrados por busca est?tica, mas pode ser usado por fluxos din?micos; corre??o ? defensiva e compat?vel.
- Imports `TYPE_CHECKING` n?o mudam runtime.
- Em `effects/cli.py`, `iter_clip_folders` j? ? importado localmente em `_coletar_revisoes` (linha ~881); adicionar import local tamb?m em `_candidatos_detetores_por_clip` ? m?nimo e expl?cito.

## 6. Evid?ncias exigidas do implementador

- diff do patch
- sa?da do ruff F821
- reprodu??o p?s-fix (ou prova equivalente) dos 3 NameErrors
- sa?da dos testes
- confirmar que `edit/api.py` continua sem l?gica (apenas import/`__all__`)
