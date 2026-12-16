# PRD — Planejador único de B-roll (pontos determinísticos + textos de IA desacoplados do formato)

**Arquivo:** `docs/prds/broll-planejador/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-15
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`
**Relação com PRDs anteriores:** PRD-2 da família `../broll-biblioteca/prd.md` (§1.3) → este → `../broll-integracao/prd.md`. Consome o contrato de candidatos do PRD-1; entrega o plano que o PRD-3 integra. Continua `swarm-simplificacao` §7.6 (plano de B-roll `broll.md`) e `broll-momentos-prd.md` (slots); não muda o formato do `broll.md`.
**Origem:** elicitação 2026-12-15, 2 lentes independentes (Red/Blue+Fluxo; Pre-mortem+Round Table).

Legenda: **[V]** verificado · **[H]** hipótese.

---

## 1. Problema

A etapa 1 do fluxo ("IA lista brolls para baixar, ~1 a cada 6 s de fala") hoje é servida por **dois planejadores com semânticas diferentes** e um orquestrador que conhece tudo ao mesmo tempo. Fundi-los sem caracterizar muda a saída dos dois caminhos (plano gravado e sugestão do pré-voo) em silêncio.

### 1.1 Estado atual

| Peça | Onde | Estado |
|---|---|---|
| Formato do plano | `edit/broll_plan.py:1-151` | **[V]** puro: `parse_doc/render/carregar/to_items`; 9 colunas; status `pendente/ok/sem_material` |
| Planejador A (`pontos`) | `broll_plan.py:179-238` | **[V]** gancho sequencial por cadência; inclui `phases[hook]` (cold open) com clamp; aceita âncora fraca com aviso; ignora `spec.broll` existente e `density_cap_s` |
| Planejador B (`slots.plan/select`) | `edit/broll_slots.py:131-183` | **[V]** cobertura-primeiro sobre lacunas + bônus; sem candidato vira sentinela `lacuna`; `existing` do spec conta na cobertura; aplica `density_cap_s`/`repeat_penalty` |
| Primitivos comuns | `broll_slots.py:39-128` | **[V]** `params/fit/zones/candidates/played_words` — já compartilhados |
| Textos IA | `broll_plan.py:284-316` | **[V]** 1 chamada monolítica/clipe (todos os pontos), `_check_plano` exige todos os ids; `BudgetExceeded` relançado derruba o clipe (`make.py:586`) em vez de degradar |
| Orquestração | `broll_plan.py:319-361` (`montar_plano_broll`) | **[V]** conhece `Campaign`, gatilhos, `people.registro_efetivo`, `Timeline`, biblioteca e escrita ao mesmo tempo |
| Identidade do plano | `broll_plan.py:263-268,335` | **[V]** sha(segmentos+speed) casado por substring no cabeçalho livre — **cego à receita e aos gatilhos** |
| Preservação | `broll_plan.py:254-260` (`mesclar`) | **[V]** linha `ok` sobrevive por palavra + início ±0,05s, ignorando `fim` e validade do arquivo |
| Saída p/ spec | `broll_plan.py:116-126` (`to_items`) | **[V]** emite 5 campos; perde `t_palavra/tipo/consulta` previstos no schema `clip/1` (`clip-1.schema.json:226-259`) |
| Consumidor B | `helpers.py:225-228` | **[V]** pré-voo sugere slots via planejador B, não via A |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Duas semânticas de planejamento disputam o mesmo conceito ("onde cabe B-roll"); o golden cobre só o caminho A | tabela acima; `test_broll_plano_golden.py` **[V]** |
| P2 | Trocar receita (`cada_s` 5→17), `max_s`, hook ou gatilhos mantém plano e cabeçalho velhos | `broll_plan.py:335,342,355` **[V]** |
| P3 | Reexecução após mudança de planner pode devolver brolls `ok` já baixados para `pendente` (início deslocou >0,05s) → re-download/re-trabalho | `broll_plan.py:254-260` **[V]** |
| P4 | Falha de orçamento da IA derruba o clipe inteiro; clipe longo num único `ask` pode truncar ids (teto 3000 tokens) | `broll_plan.py:306-308`; `routing.json:92-105` **[V]**; truncamento **[H]** |
| P5 | `montar_plano_broll` não testável por partes: testar o formato exige `Campaign`, gatilhos e biblioteca no ar | `broll_plan.py:324-353` **[V]** |
| P6 | Achado `broll_desalinhado` morto para itens vindos do plano (sem `t_palavra`) | `broll_plan.py:116-126` vs `preflight.py:716-720` **[V]** |

## 2. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | **Um** planejador determinístico; pré-voo e plano consomem o mesmo | `slots.plan` removido como semântica; 1 golden cobre os dois caminhos |
| O2 | Cada eixo de divergência A×B resolvido por decisão explícita e testada | Matriz da §7.2 com teste por linha |
| O3 | Identidade do plano cobre receita+hook+gatilhos, não só segmentos | Trocar `cada_s` invalida o plano antigo (teste) |
| O4 | Falha de IA degrada por lote, nunca derruba o clipe | `BudgetExceeded`/erro por lote → `sem_ia` do lote |
| O5 | Formato `broll.md` e golden atuais byte-idênticos ao sair da F1 | `test_broll_plano_golden` verde sem regenerar |

## 3. Não-objetivos (YAGNI explícito)

- Nenhuma mudança no formato/colunas/status do `broll.md` nem nos códigos de achado.
- IA **não** busca URL, não baixa, não escreve segundos (regra existente, `broll_plan.py:300`).
- Não criar factory `factories/broll/` neste PRD: primeiro os primitivos puros e o serviço injetado dentro de `edit`; a factory física é fase final **condicionada** a existir 2º consumidor fora de edit/swarm (decisão D3).
- Não mover `Timeline` para `core` nem tocar `tracking`/`camera`.
- Não mudar a precedência spec×plano (PRD-3) nem o cache de render (PRD-3).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Operador | Plano estável: o que aprovou/baixou não some na reexecução | Ser surpreendido por pontos novos sem aviso |
| Agente swarm | Textos por lote com degradação parcial; custo de IA visível por clipe | Gastar orçamento sem teto por lote |
| Dev/QA | Planejador puro testável sem `Campaign`/fs | Dois algoritmos para o mesmo conceito |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | **Planejador único** `planejar(...)` puro sobre primitivos: entrada = palavras em tempo final + zonas + `params(recipe)` + registry + léxico/gatilhos (objeto) + `existing` (janelas já no spec) + fases do spec; saída = pontos `{inicio, fim, palavra, t, contexto, busca_codigo, tipo, t_palavra}` + avisos. Sem importar `Timeline`/`people` (conversões ficam no adapter de `edit`) |
| RF2 | Semântica escolhida eixo a eixo (§7.2), cada um com teste nomeado |
| RF3 | Identidade do plano = sha(segmentos + speed + params relevantes da receita + hash dos gatilhos + hook efetivo), gravada no cabeçalho; divergiu → plano antigo não é reaproveitado como `igual` |
| RF4 | `mesclar` só preserva linha `ok/sem_material` cujo `fim` confere (±tol) **e** cujo arquivo ainda valida pela porta do PRD-1; resto volta a `pendente` **com aviso nomeado no cabeçalho** |
| RF5 | `textos_do_plano` em lotes (teto de pontos/tokens por lote); erro/`BudgetExceeded` de um lote degrada só aquele lote para `[sem_ia]`; custo reportado soma lotes |
| RF6 | `to_items` emite também `t_palavra`, `tipo`, `consulta` quando o ponto os tem (compat: consumidores antigos ignoram campos novos) |
| RF7 | Serviço `montar_plano_broll` recebe dependências injetadas: índice do PRD-1, `textos_fn`, gatilhos **objeto**, registro de pessoas — assinatura atual preservada para o swarm na F1; fs/escrita ficam no adapter |
| RF8 | Linha `pendente` carrega ordem de serviço completa no cabeçalho/`busca`: busca EN + query do código; candidatos da biblioteca (PRD-1) são anexados ao **retorno** do serviço (não ao `.md`), para o pré-voo/operador mostrar sem poluir o formato |

### 5.2 Não funcionais

- Determinismo: mesma entrada → mesmos pontos (o `textos_fn` é a única fonte não-determinística e é injetada).
- Prompt/routing da task `broll_plan` permanecem em `factories/agents/` (não mudam de dono).
- 52 testes importam `broll_*` hoje: shims de re-export mantidos até PR próprio de limpeza (fora do escopo).

## 6. Alternativas e escolha

| Alternativa | Prós | Contras | Decisão |
|---|---|---|---|
| **A. Um planejador (base A + guardas de B), pré-voo consome o mesmo** | Uma semântica; golden único; `slots` vira primitivo | Exige caracterizar 5 eixos e regenerar golden do pré-voo com revisão | ✅ |
| B. Manter os dois, só documentar a diferença | Diff zero | P1-P3 permanentes; qualquer fix precisa ser feito 2× | ❌ |
| C. Factory `broll` nova já nesta etapa | Endereço bonito | Ciclo com `Timeline`/`people` (P6 do PRD-3) e big-bang de 52 testes sem ganho de contrato | ❌ adiada (D3) |

## 7. Solução escolhida

### 7.1 Contrato do planejador (exemplo)

```json
{"pontos": [{"inicio": 12.40, "fim": 14.40, "palavra": "Ali",
             "t": 12.60, "t_palavra": 12.60, "contexto": "...",
             "busca_codigo": "Muhammad Ali boxing", "tipo": "pessoa"}],
 "avisos": ["âncora fraca em 31.0s ..."], "gancho_s": 3.5}
```

### 7.2 Matriz de divergências A×B (decisão por eixo — RF2)

| Eixo | A (`pontos`) | B (`slots.select`) | **Escolha** |
|---|---|---|---|
| Algoritmo | gancho janela a janela | cobertura de lacunas + bônus | **A** (é a cadência da receita: `cada_s`) |
| Âncora fraca | palavra mais longa + aviso | sentinela `lacuna`, para | **A** (plano precisa de ponto p/ operador; pré-voo acusa a lacuna) |
| Gancho/hook | inclui `phases[hook]` (cold open) + clamp | só `hook_end(recipe)` | **A** (cold open é zona proibida real) |
| Espaçamento | fim→início ≥ `spacing_s` | início→início ≥ `max_s+spacing_s` | **A** |
| `existing` no spec | ignora | conta na cobertura | **B** (não planejar por cima de broll já posto) |
| `density_cap_s`/`repeat_penalty` | ignora | aplica | **B como teto duro** configurável (default mantido) |

### 7.3 Peças (dentro de `edit`, F1–F2)

1. `edit/broll_plan.py` → só formato (`parse/render/carregar/to_items` com RF6).
2. `edit/broll_slots.py` → só primitivos (`params/fit/zones/candidates/played_words`); `plan/select` sai, consumidores migram.
3. `edit/broll_planner.py` (novo) → planejador único (RF1/RF2) puro sobre primitivos.
4. `edit/broll_texts.py` (novo) → lotes + degradação (RF5); assinatura `textos_do_plano(ask, pts)` preservada, lote interno é detalhe.
5. Serviço → `montar_plano_broll` continua exportado por `edit/api.py`, com RF3/RF4/RF7/RF8.
6. `helpers.py` (pré-voo): sugestão de slots passa a chamar o planejador único.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Divergências A×B sem teste | 0 (matriz §7.2 toda coberta) | F1 |
| Golden `broll.md` (swarm) | byte-idêntico até a F2; na F2, diff revisado linha a linha | F1/F2 |
| Lotes de IA degradados virando falha de clipe | 0 | F3 |

## 9. Riscos

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Fusão muda saída e invalida planos `ok` do usuário (P3) | 4 | 3 | 12 | Matriz de caracterização **antes**; RF4 com aviso; golden revisado | V |
| R2 | Hipótese `overrides`: reexecução carrega receita com overrides (`make.py:517`), caminho novo sem (`:532`) ⇒ `broll.enabled` efetivo pode diferir | 3 | 2 | 6 | Teste de caracterização na F0 confirma ou refuta; se confirmar, vira defeito nomeado no PRD-3 | H |
| R3 | Lote de IA grande demais continua truncando ids | 3 | 3 | 9 | Teto por lote conservador + ids por lote (teste com clipe sintético longo) | H |
| R4 | Ciclo `edit↔broll` se antecipar a factory física | 4 | 2 | 8 | D3: factory só no fim, se houver 2º consumidor; primitivos puros sem `Timeline` | V |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Semântica base = `pontos` (A), com `existing` + `density_cap` de B (§7.2) | Manter A e B | Um conceito, um algoritmo |
| D2 | Identidade do plano inclui receita+gatilhos | Só segmentos+speed | Trocar cadência não pode reaproveitar plano velho calado |
| D3 | Factory física adiada e condicionada | `factories/broll` já | Sem 2º consumidor, é cerimônia + risco de ciclo |

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Default assumido |
|---|---|---|
| Q1 | Na matriz §7.2, algum eixo deve vencer B em vez de A? (só mexer com teste novo) | Tabela como está |
| Q2 | Teto do lote de IA: pontos ou tokens estimados, e qual valor? | 8 pontos/lote [E], ajustar na F3 com o routing atual |
| Q3 | Confirma a hipótese R2 (`overrides` na reexecução)? | Tratar como defeito do PRD-3 se confirmar na F0 |
