# PRD — Biblioteca de mídia consultável para B-roll (projeção do catálogo, gate único de proveniência)

**Arquivo:** `docs/prds/broll-biblioteca/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-15
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`
**Relação com PRDs anteriores:** estende `asset-library-catalog/prd.md` (catálogo por sha1, fechado) sem o substituir; prepara o contrato consumido por `../broll-planejador/prd.md` (PRD-2 do desacoplamento de broll) e é pré-requisito dele. Resumo da família: §1.3.
**Origem:** elicitação 2026-12-15 com 2 subagentes independentes (Red/Blue+Fluxo+Riscos; Pre-mortem+Round Table+YAGNI) — ambos convergiram neste PRD como o primeiro da cadeia.

Legenda: **[V]** verificado no repositório (arquivo:linha) · **[H]** hipótese a confirmar.

---

## 1. Problema

O fluxo desejado tem uma "biblioteca reusável com tags" (etapas 2–3: brolls guardados e reuso automático de "bons o suficiente"). Essa biblioteca **já existe** como catálogo global por sha1 — mas o reuso de B-roll não a consulta, e promove a `ok` assets que a própria biblioteca não considera utilizáveis.

### 1.1 Estado atual

| Peça | Onde | Estado |
|---|---|---|
| Catálogo global | `factories/assets/catalog.py` (PRD `asset-library-catalog`, F1–F4) | **[V]** `build/check/load_index/resolve_path`; itens `asset/1` com `type=video`, `domains/tags/not_for`; índice derivado por sha1 |
| Índice do catálogo | `catalog.py:54` (`_INDEX_KEYS`) | **[V]** **não tem `duration_s`** — campo de que o `rank` do reuso depende (`broll_reuse.py:149`) |
| Reuso de B-roll | `edit/broll_reuse.py:63-126` (`build_index`) | **[V]** varre só `assets/<ep>/_manifest/` da campanha + sidecars legados de `cortes/*/assets`; nunca lê o catálogo nem `roots.biblioteca` |
| Resolução na renderização | `core/cliplayout.py:860-883` (`resolve_asset`) | **[V]** resolve episódio → outros episódios → biblioteca global: **universo resolvível ⊃ ranqueável** |
| Ingestão | `factories/download/asset.py:207-285` (`download_asset`) | **[V]** escreve só no manifesto do episódio; nunca alimenta o catálogo |
| Gate da biblioteca | `factories/assets/manifest.py:138-148` (`usable()`) | **[V]** bloqueia `ai_generated=None` e licença `unknown` |
| Gate do reuso | `broll_reuse.py:51-52` (`_item`) | **[V]** exclui só `ai_generated is True` e arquivo ausente; descarta licença/`read_by` do índice (`:60`) |
| 3º ranker | `factories/assets/meta.py:86-150` (`score/find`) | **[V]** só para imagens (`type_of == "image"`, `:133`); exclui sensitive/bloqueados (`:137-147`) |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Dois catálogos divergentes: o índice do reuso ignora o catálogo global e a biblioteca; asset resolvível na renderização pode ser invisível ao planejador | `broll_reuse.py:84-126` vs `cliplayout.py:860-883` **[V]** |
| P2 | Manifesto do episódio lido por 4 caminhos (`cliplayout.load_episode_manifest`, `preflight.broll_meta` com JSON cru, `catalog._coletar`, `broll_reuse._jl`) | `preflight.py:724-747`; `broll_reuse.py:30-35` **[V]** |
| P3 | Promoção automática a `ok` sem gate de revisão: `ai_generated=None`, `read_by` vazio e `visual.sensitive` passam; download cuja visão falhou (`visual` vazio, `download/asset.py:245-254`) rankeia por nome/nota | `broll_reuse.py:51-52,164-176` **[V]** |
| P4 | Score mistura `mostrar` (PT) com `visual` (EN) e `tokens()` descarta dígitos — "luta de 2012" ≈ "luta de 2024" no ranking | `broll_reuse.py:18,27,146-159` **[V]**; efeito prático **[H]** |
| P5 | Trocar a fonte do índice ingenuamente quebra o filtro de duração (índice do catálogo sem `duration_s`) | `catalog.py:54` vs `broll_reuse.py:149` **[V]** |

### 1.3 A família de 3 PRDs (ordem de dependência)

| PRD | Etapas do fluxo | Contrato que entrega |
|---|---|---|
| **1 (este)** Biblioteca de mídia | 2–3 (guardar/reusar) | Candidatos ranqueados e elegíveis |
| 2 `../broll-planejador/prd.md` | 1 (planejar) | Plano `broll.md` + pontos |
| 3 `../broll-integracao/prd.md` | 4–5 (spec/camada) | Itens validados → slot V20 |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Universo ranqueável = universo resolvível | Reuso enxerga catálogo global + biblioteca + episódios da campanha |
| O2 | Nenhum `ok` automático sem proveniência revisada | `preencher` só promove `usable()` + revisado + não-sensível |
| O3 | Filtro de duração preservado sobre a nova fonte | Índice com `duration_s`; teste de regressão do `rank` |
| O4 | Uma leitura do manifesto por caminho de produto | `broll_meta`/`_jl` viram consumidores da porta única de `assets` |

## 3. Não-objetivos (YAGNI explícito)

- Nenhum índice/banco/storage novo para B-roll; nenhuma movimentação de arquivos do usuário (sem migração).
- Não unificar o `meta.score` de imagens neste PRD (3º ranker fica onde está).
- Não automatizar busca de URL/download pela IA; a linha `pendente` continua sendo a fila (contrato de adapter mora no PRD-2).
- Não tornar nenhum asset "revisado" automaticamente: revisão é ato humano no manifesto.
- Não tocar no planejador, no pré-voo nem no graph (PRDs 2 e 3).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Operador | Reuso que sugere o melhor asset existente, com proveniência visível | Confiar em `ok` automático de asset não revisado |
| Agente swarm/IA | Candidatos com score/origem estáveis, sem custo novo de LLM | Promover asset (escrita) por conta própria |
| Dev/QA | Uma fonte de verdade de metadados | Manter segundo catálogo divergente |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | O índice consultável pelo reuso é **projeção do catálogo existente** (`assets.api`), incluindo `duration_s` por item; `build_index` de `broll_reuse` vira adapter fino sobre essa projeção, mantendo assinatura atual `(campaign_root, domain=None)` |
| RF2 | Candidato = `{arquivo: "asset:<sha12>", src_start, score, origem, flags: {revisado, sensitive, ai_generated, licenca}}`; `rank` continua puro e recebe o índice projetado |
| RF3 | Promoção a `ok` (em `preencher`) exige: `usable()` vazio **e** `ai_generated is False` **e** `read_by` preenchido **e** `visual.sensitive` vazio. Fora isso, o candidato aparece como sugestão na linha `pendente` (score/origem anexados no retorno, não gravados no `.md`) |
| RF4 | Query do score usa `busca` (EN) + palavra-âncora; `mostrar` (PT) sai do score. Dígitos deixam de ser descartados quando parte de nome próprio/ano (regra no `tokens`, com teste) |
| RF5 | `download_asset`, ao concluir, dispara a atualização da projeção pela porta existente do catálogo; nenhum arquivo muda de lugar |
| RF6 | `preflight.broll_meta` e `broll_reuse._jl` passam a ler manifesto pela porta de `assets` (uma leitura); sidecar legado de `cortes/*/assets` continua lido **pelo adapter**, sem migração |

### 5.2 Não funcionais

- Sem LLM novo, sem rede nova; projeção é leitura de JSONs já gerados.
- `factories/broll` **não** é criada aqui: o adapter vive em `edit/broll_reuse.py` até o PRD-2 decidir a factory física.
- Caminho travado em `settings/*.yaml` (regra do repo); nenhuma flag de diretório.

## 6. Alternativas e escolha

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| **A. Projeção do catálogo (escolhida)** | Uma fonte de verdade; reuso enxerga a biblioteca; custo = adapter + `duration_s` no índice | Exige estender `_INDEX_KEYS` com regressão no catálogo | ✅ |
| B. Índice próprio em `factories/broll` | Desenho limpo no papel | Duplica catálogo já fechado e auditado (P1 perpetuado com outro nome) | ❌ |
| C. Manter varredura atual + incluir `roots.biblioteca` na mão | Menor diff | Mantém 4 leitores do manifesto e o gate frouxo (P2/P3) | ❌ |

## 7. Solução escolhida

### 7.1 Contrato de saída (candidatos)

```json
{"arquivo": "asset:9f2c1ab04e77", "src_start": 3.5, "score": 6.0,
 "origem": "biblioteca", "nome": "ali-tyson-1990.mp4",
 "flags": {"revisado": true, "sensitive": false, "ai_generated": false, "licenca": "CC0"}}
```

### 7.2 Peças

1. **`factories/assets/catalog.py`**: `duration_s` entra no índice projetado (fonte `asset/1`/manifesto, sem mudar schema persistido se já existir o campo; se não existir, projeção em memória — ver Q1).
2. **`factories/assets/api.py`**: exporta a projeção consumível (`load_index`/itens de vídeo com flags de `usable()`), sem lógica nova no chamador.
3. **`edit/broll_reuse.py`**: `build_index` consome a projeção (catálogo + episódios da campanha + sidecars legados de `cortes/`), monta `termos` como hoje; `_item` carrega `flags`; `preencher` aplica RF3.
4. **`factories/download/asset.py`**: ao final do download bem-sucedido, chama a porta de atualização da projeção (sem mover arquivo).
5. **`edit/preflight.py`**: `broll_meta` passa a delegar à porta de `assets` (RF6) — a *validação* continua no PRD-3.

### 7.3 Migração

Nenhuma. Nenhum arquivo do usuário é criado além da projeção derivada já existente do catálogo; sidecars legados seguem lidos. Rollback = reverter o adapter (a varredura antiga volta sem perda).

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Assets da biblioteca global visíveis ao `rank` | 100% dos `type=video` do catálogo (teste com fixture) | F2 |
| Promoções automáticas indevidas | 0 (teste: não-revisado/sensitive/`ai_generated=None` nunca vira `ok`) | F1 |
| Regressão de ranking/duração | `test_broll_reuse.py` verde sem afrouxar asserts | F0–F2 |

## 9. Riscos

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | `duration_s` ausente em parte do catálogo ⇒ filtro de duração aceita tudo | 3 | 3 | 9 | Item sem duração só entra com flag `dur_desconhecida`; `rank` trata como hoje (aceita), mas o teste de regressão cobre o caso com duração | V/H |
| R2 | Projeção do catálogo ficar stale após download | 3 | 2 | 6 | Update disparado no download (RF5) + rebuild é leitura barata; fase F3 mede | H |
| R3 | Estender `_INDEX_KEYS` quebra consumidores do índice (assets-find/pick) | 4 | 2 | 8 | Chave nova é aditiva; suíte de `assets` roda inteira no gate | V |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Projeção do catálogo existente (alternativa A) | Índice novo em factory broll | O catálogo já é o sistema de mídias; falta só o reuso consultá-lo |
| D2 | Não-revisado/sensitive **não** é descartado: vira sugestão visível | Excluir do índice | Operador decide; exclusão silenciosa esconde material bom |
| D3 | Nenhuma factory nova neste PRD | `factories/broll` desde já | Factory física é decisão do PRD-2, condicionada a 2º consumidor |

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Default assumido se não responder |
|---|---|---|
| Q1 | `duration_s` já existe no `asset/1` persistido ou só em manifesto de episódio? (define se o índice muda no disco ou só em memória) | Só em memória (projeção), sem tocar o schema persistido |
| Q2 | "Revisado" para auto-`ok` = `read_by` + `ai_generated is False` basta, ou exige `license` conhecida também? | Exige os quatro de RF3 (incl. licença via `usable()`) |
