# PRD — Busca total: palavra → interna + externa em paralelo

**Arquivo:** `docs/prds/busca-total/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-20
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`; irmão direto `docs/prds/busca-rapida/prd.md`
**Relação com PRDs anteriores:** Depende de `busca-rapida` (fontes). Estende `docs/prds/montagem-ia-momentos/prd.md` (momentos por IA) com pesquisa externa e `editing/research.md` (a criar).

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

Buscar uma palavra hoje retorna só o banco local. O usuário quer **busca total**: uma palavra dispara, ao mesmo tempo, (a) a varredura interna (units/SRT/assets) e (b) a pesquisa externa (YouTube/Shorts/Gemini), para encontrar micro-momentos de 3–5 s que os clippers **não estão usando** e misturá-los a momentos dos episódios. Hoje esse cruzamento é manual (grep descartável + Gemini no browser).

### 1.1 Estado atual

| Peça | Onde mora | Uso hoje |
|---|---|---|
| Grep local de units/SRT | manual (script descartável) | varredura por palavra executada em 2026-12-20 [V] |
| Pesquisa externa | Gemini no browser do usuário (skill `browse`) | dossiê com links/views/timestamps [V] conversa 0234f8980b6ae23a |
| `find --method phrases` | factories de momentos | ranking local, sem fonte externa [V] `clippia find --help` |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Sem gatilho único palavra→interna+externa; cada lado é manual | [V] fluxo 2026-12-20 (grep + browse separados) |
| P2 | Sem marcação do que os clippers já usam vs. não usam | [V] pesquisa do Gemini precisou ser pedida à mão |
| P3 | Micro-momentos de 3–5 s não têm representação no pipeline (mínimo ~15 s) | [V] `moments.md` (banda 15–25 s) |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | `clippia search <PALAVRA>` dispara interna + externa em paralelo | um comando, dois blocos de hits |
| O2 | Subagente dedicado à pesquisa externa (Gemini/YouTube) sem bloquear a interna | relatório externo com link/view/timestamp/fato vs rumor |
| O3 | Cruzamento marcado: usado × não usado pelos clippers | coluna `usado_por_clippers` por hit |
| O4 | Micro-momentos 3–5 s como candidatos de **emenda** (gancho/ponte/payoff) | hits externos com `funcao_sugerida` |

## 3. Não-objetivos (YAGNI explícito)

- Não automatizar postagem nem engajamento (só pesquisa).
- Não prometer timestamp externo inventado: sem vídeo achado, declarar “não encontrado”.
- Não substituir o julgamento humano do clipe final (pré-voo continua obrigatório).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Agente/editor | palavra → mapa completo (banco + mercado) | caçar em duas ferramentas à mão |
| Clipper | saber o que ninguém está cortando | republicar o mesmo trecho saturado |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | `clippia search <PALAVRA>` roda busca interna (reusa `busca-rapida`) e dispara subagente de pesquisa externa em paralelo |
| RF2 | Subagente externo retorna, por hit: link, views, canal, título, timestamp exato, frase em inglês, fato vs rumor, `usado_por_clippers` (sim/não + evidência) |
| RF3 | Saída consolidada em `dados`: bloco interno + bloco externo + pares sugeridos (micro-momento externo + momento interno que conversa) |
| RF4 | Modo `--internal` / `--external` roda só um lado (eficiência quando um lado basta) |
| RF5 | Processo documentado em `editing/research.md` (prompt do subagente, critérios 3–5 s, formato de saída) — fonte única do desenho |

### 5.2 Não funcionais

- Interno determinístico e sem rede; externo isolado em subagente (falha externa não derruba a interna).
- `bruto/` somente leitura; nada é baixado por padrão (só `download-asset` explícito baixa).
- IA externa via provedor padrão do projeto (NVIDIA direto); regra anti-alucinação: timestamp sem fonte = “não encontrado”.

## 6. Alternativas e escolha

| Critério (peso) | A: comando + subagente | B: só prompt/processo | C: só comando local |
|---|---|---|---|
| Completude (3) | 5 | 3 | 2 |
| Esforço de tokens (2) | 4 | 5 | 5 |
| Reprodutibilidade (2) | 5 | 2 | 4 |
| Risco de alucinação (2) | 3 | 3 | 5 |
| **Total** | **39** | 29 | 34 |

**Escolha: A** — comando + subagente (decidido pelo usuário, 2026-12-20).

## 7. Solução escolhida

### 7.1 Fluxo

```
clippia search Opetaia
  ├─ (paralelo) interna: busca-rapida (units/SRT/assets) → hits internos
  └─ (paralelo) subagente: Gemini/YouTube → hits externos 3-5s + usado/não usado
→ relatório consolidado: internos | externos | pares sugeridos (gancho/ponte/payoff)
```

### 7.2 `editing/research.md` (fonte do processo)

- Prompt-mestre do subagente (mesmo formato do dossiê Doumbé já provado).
- Critérios do micro-momento: 3–5 s, nomeável sem contexto, função no Short.
- Regra anti-alucinação e marcação fato vs rumor.
- Tabela final: palavra → hits internos × externos × par sugerido.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Um comando | `clippia search <palavra>` retorna os dois lados | 1 |
| Cruzamento | todo hit externo marcado usado/não usado | 2 |
| Processo vivo | `editing/research.md` referenciado pelo subagente | 2 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Externo inventa timestamp | 4 | 3 | 12 | “não encontrado” explícito; conferência só com link | [H] |
| R2 | Duplicar trecho já saturado | 3 | 3 | 9 | coluna usado/não usado obrigatória | [H] |
| R3 | Custo/latência do subagente | 2 | 3 | 6 | modo `--internal` pula o externo | [H] |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Comando + subagente em paralelo | Só prompt manual | Decisão do usuário (2026-12-20) |
| D2 | Micro-momento como emenda, não clipe solo | Tratar 3–5 s como Short completo | Banda atual é 15–25 s [V] |

## 11. Perguntas em aberto (de verdade)

- Nenhuma bloqueante. Quais provedores externos além de Gemini/YouTube entram na v1 é ajuste do implementador (registrar no `research.md`).
