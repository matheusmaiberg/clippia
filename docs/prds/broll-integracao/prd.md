# PRD — Integração spec × plano × camada de B-roll (precedência única, resolve em dois modos, fim do cache cego)

**Arquivo:** `docs/prds/broll-integracao/prd.md`
**Status:** proposto, aguardando OK (Q1 é decisão do usuário — ver §11)
**Data:** 2026-12-15
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`
**Relação com PRDs anteriores:** PRD-3 da família `../broll-biblioteca/prd.md` (§1.3) — consome a biblioteca (PRD-1) e o plano (PRD-2). Toca os goldens de filtro ffmpeg, por isso é PRD próprio e não fase do PRD-2.
**Origem:** elicitação 2026-12-15 (pre-mortem achou o cache cego; logical-flow achou os três resolvedores).

Legenda: **[V]** verificado · **[H]** hipótese.

---

## 1. Problema

As etapas 4–5 do fluxo ("brolls entram no YAML do vídeo" → "entram na camada") hoje têm **três resolvedores, duas semânticas de erro, uma regra de precedência não escrita e um cache que não sabe que o plano existe**. Cada consumidor reimplementa a integração à sua maneira.

### 1.1 Estado atual

| Peça | Onde | Estado |
|---|---|---|
| Preservação no spec | `edit/montar.py:254-261` | **[V]** `montar_spec` preserva `broll[]` do clip anterior no spec novo |
| Resolvedor do pré-voo | `edit/helpers.py:30-50` (`_plano_broll`) | **[V]** converte tudo em **achados**: manual vence com AVISO `broll_plano_ignorado`; `asset:` ausente vira ERRO `broll_pendente` via `except SystemExit` |
| Resolvedor do render | `edit/render.py:804-852` (`resolve_extras`) | **[V]** **levanta** `SystemExit` (plano inválido/arquivo ausente/fora do vídeo); teto `2.0+0.05` hardcoded (`:833`); quantiza ao grid, valida overlap, injeta swoosh |
| Validação | `edit/preflight.py:661-830` | **[V]** `broll_cadencia` (defaults próprios 15/2/4), `broll_findings`, `broll_source_findings`; teto vem de `recipe.broll.max_s` (`:665,704`) |
| Cache do make | `swarm/make.py:543,547,560-565` | **[V]** `render_key`=sha(spec+receita+versão) calculado **antes** do plano; spec persistido também é pré-plano |
| Desenho | `graph.py:327-431` (`_broll_layer`) + `:434-469` (`_broll_inline`) | **[V]** delega ao efeito `video.broll.fullscreen`; fallback inline dispara em silêncio quando o efeito devolve <2 filtros (`:415-423`); `AssetView` recebe paths já absolutos (`graph.py:958` via `render.py:837`) |
| Efeito | `effects/lib/video/broll/fullscreen/build.py:62-75`; `effect.json:28-47` | **[V]** resolve `asset:` via `ctx.assets.get_path` (split em `:`); density/anchor com números próprios (15/2,0) |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | **Cache cego ao plano**: editar `broll.md`/baixar asset novo não muda `render_key` → 2ª execução devolve MP4 velho como `renderizado` | `make.py:543-565` **[V]**; nenhum teste muta o plano entre execuções **[V]** |
| P2 | Precedência sem dono: broll manual **preservado do spec anterior** trunfa plano novo perpetuamente (helpers/render ignoram o `.md` com só AVISO) | `montar.py:254-261` + `helpers.py:47-50` + `render.py:809` **[V]** |
| P3 | Três resolvedores: helpers (achados), render (raise+quantiza+swoosh), efeito (`get_path` com split `:`) — unificar sem separar os modos quebra um deles | **[V]** linhas acima |
| P4 | `max_s` com três donos e um literal: hoje todas as receitas usam 2,0 (latente); `max_s:3` planeja e o pré-voo aprova, o render rejeita | `render.py:833` vs `preflight.py:665` **[V]** |
| P5 | Contrato com o graph implícito: se chegar `asset:<sha12>` cru ao efeito, o split em `:` e paths Windows (`C:/...`) quebram; nada testa esse contrato | `fullscreen/build.py:62-75` **[V]** |
| P6 | Cadência em 5 lugares (slots defaults, preflight, render literal, `effect.json`, `download/asset.py:32` com comentário stale p/ `BROLL_MAX_S`) | **[V]** |

## 2. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | Cache enxerga o plano resolvido | Mudar `arquivo`/`status` no `broll.md` ⇒ re-renderiza (teste) |
| O2 | Uma regra de precedência, um lugar só | `spec_efetivo()` único; `montar` não preserva broll legado calado |
| O3 | Um `params(recipe)` para planner/pré-voo/render; `effect.json` consistente por teste | Receita com `max_s≠2` planeja, aprova e renderiza com o mesmo teto |
| O4 | Resolve em dois modos explícitos (findings × raise) | Contrato testado: ao graph só chega `file` absoluto |
| O5 | Um caminho de desenho (efeito), fallback inline removido com paridade provada | Goldens de filtro + teste de paridade de frames |

## 3. Não-objetivos (YAGNI explícito)

- Não gerar o `density`/`anchor` do `effect.json` a partir da receita — só testar consistência.
- Não unificar a *semântica de erro*: pré-voo continua achados, render continua raise (D2).
- Não remover `_broll_inline` antes da paridade (é a última fase, não quick-win).
- Não mudar formato do `broll.md`, códigos de achado (`--ignore-broll`) nem o schema `clip/1`.
- Não absorver `download`/`assets` (são fronteiras do PRD-1).
- Não tocar nas receitas `janela-*` do WIP atual da árvore.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Operador | O que ele baixou/aprovou no plano aparece no próximo render | Receber MP4 cacheado sem os brolls novos |
| Dev | Um lugar para a regra spec×plano | Caçar divergência entre pré-voo e render |
| QA | Contrato graph testado (path absoluto) | Quebra silenciosa por fallback inline |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | `render_key` inclui sha dos itens resolvidos do plano **e** sha1 de cada arquivo resolvido; teste muta `arquivo` entre execuções e exige re-render |
| RF2 | `spec_efetivo(spec, plano_items, *, origem)` único, consumido por helpers e render; regra de precedência conforme Q1; `montar_spec` deixa de preservar `broll[]` anterior **sem origem autoral declarada** (legado preservado não conta como manual) |
| RF3 | `params(recipe)` único (do PRD-2) lido por planner, `broll_findings` e `resolve_extras`; literal `2.0` do render sai; `effect.json` ganha teste de consistência contra esses params |
| RF4 | Resolve com dois modos: `resolver(...) -> (items, findings)`; pré-voo consome findings, render decide raise/quantizar/overlap/swoosh (essas etapas ficam no chamador) |
| RF5 | Contrato do graph: erro nomeado se item chegar com `asset:` não resolvido ou path relativo; teste cobre path Windows `C:/...` |
| RF6 | `_broll_inline` removido **só após** paridade efeito×inline nos goldens (`test_graph_broll_music`, `test_effects_broll*`) e teste de frames; efeito com <2 filtros vira ERRO nomeado, não fallback silencioso — **fechado (issue #42)**: paridade filtros/inputs verde (golden `speed115` revisado) e inline removido |

### 5.2 Não funcionais

- Goldens de filtro ffmpeg são o juiz da F3; qualquer diff exige revisão humana item a item.
- Nenhum comando novo; nenhuma flag de caminho (`settings/*.yaml` manda).
- Compat: spec manual autoral continua funcionando em qualquer cenário de Q1 (só muda quem vence sem declaração).

## 6. Alternativas e escolha

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| **A. PRD próprio, quick-wins primeiro (cache+params), camada por último** | Risco fatiado; P1 sai cedo com teste pequeno | Três frentes no mesmo PRD (mitigado pelas fases) | ✅ |
| B. Fase final do PRD-2 | Um PRD a menos | Mistura golden de markdown com golden de filtro ffmpeg no mesmo gate | ❌ |
| C. Só o cache (P1) e nada mais | Menor esforço | P2–P6 ficam; o próximo bug é o mesmo defeito com outro nome | ❌ |

## 7. Solução escolhida

### 7.1 Precedência (RF2 — depende de Q1)

Até a decisão, vale o default conservador: **manual autoral na versão ativa vence** (comportamento atual), com duas correções que valem em qualquer resposta a Q1: (a) broll **preservado** pelo `montar` de spec anterior não é "manual" — sem origem declarada, o plano manda; (b) a regra vive num lugar só. Se Q1 escolher "plano manda", `spec.broll` manual só vale com campo de origem/`overrides` explícito — a troca é de 1 função + testes.

### 7.2 Peças

1. `edit/broll_resolve.py` (novo): `params` re-exportado do PRD-2, `spec_efetivo`, `resolver` (dois modos, RF4), `resolve_broll_file` (sai do `render.py`).
2. `swarm/make.py`: `render_key` com plano resolvido (RF1) — quick-win F0.
3. `edit/render.py`: `resolve_extras` consome RF4 + `max_s` de params (RF3) — quick-win F0 no teto.
4. `edit/helpers.py`: `_plano_broll` vira consumidor de `spec_efetivo` (findings).
5. `edit/graph.py`: contrato RF5; `_broll_inline` sai na F3 com paridade; fallback vira ERRO nomeado.
6. `effects/.../fullscreen/effect.json`: teste de consistência (RF3), sem regeneração.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Execução com plano mutado devolvendo MP4 cacheado | 0 (teste RF1) | F0 |
| Fontes do teto `max_s` | 1 (`params`) + 1 teste de consistência do `effect.json` | F0/F1 |
| Caminhos de desenho silenciosos | 0 (fallback = ERRO nomeado ou removido) | F3 |

## 9. Riscos

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Mudar precedência invalida specs manuais existentes | 4 | 2 | 8 | Default conservador (§7.1); Q1 antes da F1; golden de precedência | V |
| R2 | Paridade efeito×inline falsa (frames diferem sutilmente) | 4 | 2 | 8 | Teste de frames nos casos settle/blur/alpha/fit; inline só sai com paridade total | V — filtros+inputs idênticos na matriz (issue #42); inline removido |
| R3 | `render_key` novo invalida caches de todos os clipes (1 re-render) | 2 | 5 | 10 | Aceito e nomeado: é o conserto de P1; chave inclui versão do formato | V |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Quick-wins (cache, teto) na F0, antes da camada | Deixar tudo para o fim | P1 morde operação hoje |
| D2 | Unificar a **função**, não a semântica de erro | Raise único nos dois modos | Pré-voo precisa de achados; render precisa abortar |
| D3 | PRD próprio (alternativa A) | Fase do PRD-2 | Gates de risco distintos (markdown × filtro ffmpeg) |

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Default assumido |
|---|---|---|
| Q1 | Precedência: (a) manual autoral vence [atual], ou (b) plano manda e manual exige origem declarada? | (a) + correções (a)/(b) de §7.1 |
| Q2 | `montar_spec` deve marcar origem no broll preservado ou simplesmente não preservar? | Não preservar sem origem (plano regenera) |
| Q3 | Paridade para remover o inline: filtro byte-idêntico basta ou exige frames iguais? | Frames iguais nos casos settle/blur/fit (conservador) |
