# PRD — B-roll integrado ao fluxo (asset → slot → preflight limpo)

- **Status:** em andamento (Fase 1 implementada 2026-12-18: diagn?stico determin?stico por slot + integra??o PENDENCIAS; Fase 2/3 pendentes)
- **Data:** 2026-12-18
- **Prioridade:** média (desbloqueia pendência mecânica recorrente)
- **Escopo:** fechar o fluxo operacional de B-roll já existente (`broll.md` + manifesto de episódio + preflight). Não cria detector novo de logo/IA.

## 1. Contexto e problema

O planejamento de B-roll existe, mas o encaixe ainda é manual e frágil:
- `swarm make --ids` gera `_fontes/<v>/broll.md` por código (`app/factories/edit/broll_plan.py::montar_plano_broll`): pontos/tempos determinísticos, texto IA opcional, reuso de biblioteca (`broll_reuse`) só leitura. Linhas ficam `pendente|ok|sem_material`.
- `download-asset` (`app/factories/download/asset.py`) baixa o trecho em `assets/<ep>/broll/`, gera folha `_manifest/*.frames.jpg`, descreve por visão (preenche `visual` + `read_by`; falha de visão = aviso, item segue com visual vazio), marca `ai_generated=False` por default (download é footage real) e grava/atualiza o manifesto do episódio (`episode-assets/2`) + registra uso. **Não há detector automático de logo** (docstring do módulo); dedupe por fonte+trecho já descrito.
- O preflight acusa o estado real: `broll_plan.carregar()` (`broll_pendente`/`broll_plano_invalido`), `preflight.broll_findings()` (obrigatório/lacuna/longo/gancho/emenda/próximo/desalinhado/receita sem suporte) e `broll_source_findings()` (`broll_ausente`, `broll_sem_manifesto`, `broll_ia`, `broll_nao_revisado`, `broll_sensivel`). B-roll em falta/pendente cai na `BROLL_TRAVA` (só `--ignore-broll` libera).
- `make_ids` já considera o material broll resolvido na chave de render/cache (`_material_broll_render`), mas não fecha o ciclo "baixou → encaixou → preflight limpo".

Resultado: plano existe, mas o operador precisa caçar manualmente qual asset serve, baixar, conferir manifesto, editar `broll.md` e re-rodar preflight.

## 2. Objetivo

Fechar o fluxo determinístico de B-roll para um slot: **asset encontrado/baixado → validado → encaixado no slot → preflight broll limpo**, com pendência explícita quando faltar evidência.

## 3. Não-objetivos

- Não criar detector automático de logo/IA/marca d'água (não existe hoje; revisão visual continua humana).
- Não baixar asset "no chute" sem fonte/trecho definido pelo plano/operador.
- Não auto-aprovar asset sensível (`visual.sensitive`) ou não revisado.
- Não mudar receita/paths; não renderizar sem gate humano.

## 4. Solução proposta

### 4.1 Fluxo por slot (fechado)

Para cada linha do `broll.md`:
1. **Resolver candidato** (determinístico): reuso de biblioteca (`broll_reuse`/índice) ou asset já baixado no episódio/manifesto; senão fica `pendente` com busca sugerida.
2. **Baixar (quando escolhido).** `clippia download-asset ...` grava asset+frames+manifesto. Visão preenche `visual/read_by` (ou aviso se falhar).
3. **Validar (gate de encaixe).** Encaxe automático só se: arquivo existe; manifesto/item presente; `visual.read_by` preenchido (revisado); `ai_generated` não é `true`; `visual.sensitive` vazio/ausente; duração/src_start coerentes. `frames.jpg` existe como evidência para revisão humana. **Logo/terceiros:** checklist humano (não automático) — o fluxo expõe o `frames.jpg` e o `credit`; não marca "limpo de logo" sozinho.
4. **Encaixar no slot.** Atualizar linha `broll.md` (`arquivo`, `src_start`, `status=ok`) só quando o gate de encaixe passar; caso contrário manter `pendente` com motivo nomeado.
5. **Preflight broll limpo.** Re-rodar preflight: sem `broll_pendente`/`broll_plano_invalido`/`broll_ausente`/`broll_ia`/erros de lacuna para a receita ativa; avisos de revisão sensível permanecem visíveis.

### 4.2 Integração com PENDENCIAS

- O gerador de `PENDENCIAS.md` (PRD workflow-pendencias-pos-make) lê o estado do `broll.md` + achados de preflight broll e lista: slot pendente, asset sem manifesto, não revisado, IA, sensível, sem logo conferido (quando aplicável).
- A "1 passada" mecânica só preenche `broll.md` quando o asset já existe e passa no gate de encaixe (sem baixar/escolher fonte).

### 4.3 Evidência / manifesto

- Fonte de verdade do asset: manifesto do episódio (`assets/<ep>/_manifest/manifesto.json`) + arquivo em `assets/<ep>/broll/`.
- `frames.jpg` é a evidência de revisão rápida (humana/visão). Nenhum campo é inventado.

## 5. Fases

### Fase 1 — Diagnóstico determinístico
- Comando/rotina que, para um clipe, cruza `broll.md` x manifesto/arquivo x preflight e classifica cada slot (`ok_limpo | pendente | asset_faltando | nao_revisado | ia | sensivel | logo_nao_conferido`).
- **Aceite:** lista reproduzível por slot, sem LLM.

### Fase 2 — Encaixe assistido
- Dado um asset já baixado (ou candidato de reuso), aplicar gate e preencher `broll.md` atomicamente; recusar com motivo nomeado.
- **Aceite:** não promove asset não revisado/IA/sensível; atualiza só a linha do slot.

### Fase 3 — Fechamento no make/workflow
- `make_ids`/workflow mostra pendências broll e o próximo comando (`download-asset`/revisão). Preflight broll limpo vira condição do gate "pronto pra revisão humana".
- **Aceite:** clipe com todos slots ok validados passa no critério de broll; os demais ficam bloqueados com motivo.

## 6. Riscos e mitigação

| Risco | Impacto | Mitigação |
|---|---|---|
| Asset com logo/terceiro indevido entra | risco legal/editorial | sem detector automático: exigir revisão humana pelo `frames.jpg`/`credit`; não auto-marcar logo como ok |
| Visão erra `visual`/tags | encaixe ruim | `read_by`/frames ficam como evidência; humano revisa; erro de visão não bloqueia download mas bloqueia encaixe automático |
| `ai_generated=False` por default mascara caso errado | violar regra "sem IA" | preflight barra `broll_ia`; encaixe automático exige não-IA + revisão |
| Reuso pega asset errado | B-roll fora de contexto | reuso só por match determinístico (sha/arquivo/termo) já existente; motivo registrado |
| Mexer em timing do slot | dessincronia | encaixe não altera `início/fim/t_palavra`; só `arquivo/src_start/status` |

## 7. Critérios de aceite

- Para cada slot de `broll.md`, o fluxo classifica estado com motivo determinístico.
- "Encaixado" só ocorre quando: arquivo existe + manifesto presente + `read_by` preenchido + `ai_generated!=true` + sem `visual.sensitive` + src/duração coerentes.
- Sem logo conferido não vira "aprovado automático"; evidência (`frames.jpg`/credit) é apontada.
- Preflight broll sem ERRO de broll para slots preenchidos; pendências restantes aparecem no `PENDENCIAS.md`.
- Nenhum passo muda paths/receita/segments; escrita atômica.

## 8. Relação com outros PRDs

- `docs/prds/workflow-pendencias-pos-make/prd.md`: consome o estado de B-roll como pendência/gate.
- `docs/prds/avisos-regras-desacoplamento/prd.md`: padroniza códigos/níveis dos achados de broll.
- `docs/prds/momentos-promessa-viewer/prd.md`: B-roll não compensa hook/payoff ruim; upstream separado.
