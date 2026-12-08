# PRD — <Título curto>

**Arquivo:** `docs/prds/<pasta>/prd.md`
**Status:** proposto, aguardando OK
**Data:** AAAA-MM-DD
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`[, `elicitacao-log.md`]
**Relação com PRDs anteriores:** <!-- o que este PRD continua, substitui ou contradiz; cite arquivo e seção. "Nenhuma" se não houver. -->

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

<!-- Se o PRD for revisado com respostas do usuário, acrescente aqui a tabela "Mudanças da revisão N": pergunta | resposta | onde entrou. -->

---

## 1. Problema

<!-- 2-4 frases: o que o usuário quer e por que hoje não dá. -->

### 1.1 Estado atual
<!-- Tabela do que existe: onde mora, como é usado, evidência [V]. Mapeie ANTES de propor (graphify query + leitura dirigida). -->

### 1.2 Defeitos
| # | Defeito | Evidência |
|---|---|---|
| P1 | <!-- concreto, com número --> | <!-- [V] arquivo:linha --> |

## 2. Objetivos
| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | | |

## 3. Não-objetivos (YAGNI explícito)
<!-- O que fica de fora e por quê. Inclua alternativas que alguém vai sugerir de novo. -->

## 4. Personas
| Persona | Precisa de | Não pode |
|---|---|---|

## 5. Requisitos
### 5.1 Funcionais
| ID | Requisito |
|---|---|
| RF1 | |
### 5.2 Não funcionais
<!-- dependências, camadas (cli -> factories -> core), desempenho (CPU de 4 núcleos), determinismo, escrita atômica, caminhos em settings/*.yaml -->

## 6. Alternativas e escolha
<!-- ≥ 2 alternativas numa tabela de critérios com peso. Diga qual foi escolhida e por que as outras caíram. -->

## 7. Solução escolhida
<!-- Layout de pastas, contratos (com exemplo JSON válido completo), fluxo. Uma subseção por peça. -->

<!-- Se o PRD move dados do usuário, inclua uma seção "Migração" com: estado atual [V], layout alvo, mapa antigo -> novo, dry-run, confirmação, diário/rollback, verificação por sha1, órfãos, prazo do leitor duplo. -->

## 8. Métricas de sucesso
| Métrica | Alvo | Fase |
|---|---|---|

## 9. Riscos (S e P de 1 a 5)
| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|

## 10. Decisões e alternativas descartadas
| # | Decisão | Descartado | Por quê |
|---|---|---|---|
<!-- Decisões que o usuário delegou: diga que foram delegadas e dê a justificativa em 1-2 linhas. -->

## 11. Perguntas em aberto (de verdade)
<!-- Só o que depende do usuário. Pergunta respondida sai daqui e vira decisão. -->
