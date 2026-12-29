# PRD — Pendências pós-make (fechar o que o `swarm make --ids` deixa mecânico)

- **Status:** em andamento (Fase 1 implementada 2026-12-18; Fase 2 implementada 2026-12-18; Fase 3 implementada 2026-12-18)
- **Data:** 2026-12-18
- **Prioridade:** alta (velocidade/fricção)
- **Escopo:** pós-`swarm make --ids` (montagem simple-plus + broll.md + preflight [+ score/render quando pedido]). Não muda seleção de momento nem render.

## 1. Contexto e problema

`swarm make --ids` (`app/factories/agents/swarm/make.py::make_ids`) já faz, por momento: monta spec `podcasts/cheio/limpa` por código (`montar_spec`), grava `_fontes/<v>/clip.yaml`, gera `_fontes/<v>/broll.md` (`broll_plan.montar_plano_broll`), roda preflight e (se `--render`) render+score. Estado fica em `runs/<run>/make_ids/<ep>__<mid>.json`.

Mesmo assim, depois do make sobram pendências mecânicas antes da revisão humana/postagem:
- **B-roll pendente / asset faltando.** `broll_plan.carregar()` acusa `broll_pendente` para linha `pendente` ou `ok` cujo arquivo não existe; `sem_material` não acusa (mas deixa lacuna). O preflight também acusa `broll_obrigatorio`/`broll_lacuna`/`broll_ausente`/`broll_ia`/`broll_nao_revisado` (`app/factories/edit/preflight.py`, `app/factories/edit/helpers.py::_preflight`).
- **Decisão de câmera ausente.** Com refs faltantes e sem janelas, `_preflight` emite `camera_refs_faltantes` (AVISO) e **bloqueia o render** a menos que `spec.no_camera` / `spec.camera_decision == "no_camera"`. `make_ids` só grava `camera_decision="no_camera"` quando `--no-camera` e ainda não há versão entregue.
- **Hook sem lastro no payoff.** `preflight.hook_payoff_findings` emite `hook_sem_payoff` (AVISO): hook de tela sem palavra de conteúdo em comum com o payoff (phases `payoff` ou última fala).
- **Erros de preflight.** O próprio `preflight.md` concentra ERRO/AVISO (também broll, câmera, narrativa, emenda etc.); `make_ids` marca `reprovado_no_preflight` quando há ERRO.
- **Post stale.** `post_io.ensure()` compara post.yaml existente com o spec via `post.stale()`; `campaign/postsend._carregar_post()` lê `post.yaml` canônico e bloqueia com `post_stale ... (rode clippia post-build --campaign <c> --clip <C##> ou ajuste o post.yaml)` quando o texto mudou no spec vigente.

Hoje não existe um artefato único que liste "o que falta neste clipe" nem um passo determinístico que feche só o mecânico.

## 2. Objetivo

Tornar explícito e fechável, por versão, o que falta após o make para o clipe chegar em **"pronto pra revisão humana"** — sem mexer em corte/conteúdo criativo e sem render automático.


### Princ?pio de opera??o (IA-first)

- **Agrupar comandos determin?sticos** em um fluxo ?nico por inten??o; granular s? debug.
- **IA decide o m?ximo** (resolver pend?ncias mec?nicas, preencher defaults dos arquivos, executar pr?ximos passos seguros).
- **Humano entra s? em 3 pontos:** (1) selecionar clipe/momento, (2) aprovar clipe (review/preflight/qualidade), (3) IA em d?vida real (ambiguidade/risco/decis?o de produto).
## 3. Não-objetivos

- Não recompor `segments`/`parts` por LLM (YAGNI; risco de drift do corte).
- Não criar `clip-brief` como 3ª fonte de verdade.
- Não mudar seleção de momentos, receita, paths (`settings/*.yaml`) nem promoção de versão.
- Não renderizar sem OK humano; não rodar `clip-review` nem `gatilhos-approve` (ação humana).
- Não "consertar" ERROs narrativos/editoriais automaticamente (ex.: reescrever hook além do ajuste mínimo permitido abaixo).

## 4. Solução proposta

### 4.1 Artefato `PENDENCIAS.md` (determinístico, por versão)

Gerar `_fontes/<v>/PENDENCIAS.md` (derivado, re-gerável) a partir de fontes já existentes:
- spec efetivo da versão (`_fontes/<v>/clip.yaml` + resolução de broll efetivo, mesma noção de `broll_plan`/`spec_efetivo`);
- `_fontes/<v>/broll.md` (`broll_plan.carregar`);
- achados de preflight (`preflight.md`/achados estruturados do `_preflight`; reaproveitar códigos existentes);
- estado de receita/campanha (ex.: `recipe.broll.enabled`, necessidade de câmera refs).

Conteúdo mínimo (seções fixas): `status`, `erros_preflight` (códigos+msg curtas), `broll` (pendentes/ok/sem_material; arquivo esperado), `camera` (decisão explícita? refs faltantes?), `hook_payoff` (aviso presente?), `post` (post.yaml existe? stale? versão base), `proxima_acao` determinística.

Regras:
- Derivado: pode ser reescrito a qualquer momento a partir das fontes; não é fonte de verdade.
- Sem dependência de LLM.
- Caminho dentro de `_fontes/<v>/` (não muda raiz de output; sem flag de dir).

### 4.2 "1 passada" mecânica (subagente/rotina limitada)

Uma passada opcional, só sobre pendências permitidas, com escrita atômica e relatório:
- **B-roll:** preencher linha do `broll.md` apenas quando o asset já existe/localizado (ex.: item já baixado em `assets/<ep>/broll/`/manifesto, ou arquivo já presente) — atualiza `arquivo`/`src_start`/`status=ok`. Não baixa, não escolhe fonte nova, não inventa `visual/read_by`.
- **Câmera:** gravar `camera_decision="no_camera"` (+ `no_camera`/`camera_refs_faltantes` coerentes) no spec **somente** quando essa decisão já foi explicitamente tomada (flag/registro de decisão humana). Nunca decidir sozinho.
- **Hook payoff:** ajuste mínimo de texto de hook para satisfazer o lastro de payoff **apenas** quando for reescrita textual do overlay/hook já autorizada pelo fluxo e sem tocar `segments`/`parts`/timing/receita/paths. Se não houver evidência segura, fica pendente.

Proibido na 1 passada: mexer em `segments`/`parts`/timing, receita, paths, nomes canônicos; baixar asset "no chute"; renderizar; rodar `clip-review`/`gatilhos-approve`; alterar post sem comando de post.

### 4.3 Gate "pronto pra revisão humana"

Um clipe só é "pronto pra revisão humana" quando:
- preflight sem ERRO (bloqueadores zerados; avisos podem permanecer, explicitados);
- sem B-roll pendente bloqueante para a receita ativa (nenhum `broll_pendente`/`broll_obrigatorio`/`broll_lacuna`; `sem_material` segue visível);
- decisão de câmera explícita quando aplicável (`camera_decision=no_camera` ou refs válidas/janelas ok; nunca estado ambíguo que bloqueia render);
- post não-stale quando for postar (post.yaml ausente = ok para montagem; post.yaml existente stale = pendência de post).

O gate é um checklist determinístico derivado do `PENDENCIAS.md`; não aprova conteúdo, só libera revisão humana.


### 4.4 Crit?rio de interface (IA-first)

- Interface padr?o: `workflow` (poucos comandos por inten??o; ex.: criar clipe). Comandos granulares (`clip`/`render`/`broll-*` etc.) ficam como debug/avan?o manual.
- Zero flag quando o valor j? existe em arquivo resolvido (campanha/epis?dio/spec/broll.md/preflight/receita). A IA n?o deve ?adivinhar? flag.
- Sa?da sempre determin?stica: o que falta, onde est? (arquivo), e o pr?ximo passo ?nico.
## 5. Fases

### Fase 1 — Artefato determinístico (sem automação)
- Definir formato de `PENDENCIAS.md` e gerador puro (leitura de spec/broll.md/preflight/recipe/campanha).
- Plugar a geração no fim de `make_ids` (e comando avulso para regenerar). Sem subagente.
- **Aceite:** para um clipe com broll pendente + camera_refs_faltantes + hook_sem_payoff, o arquivo lista as 3 pendências com códigos/fonte.

### Fase 2 — 1 passada mecânica permitida
- Executor limitado às 3 ações permitidas, com dry-run/listagem antes de escrever.
- **Aceite:** preenche só o que tem evidência (ex.: linha broll com asset existente); não toca segments/parts/receita/paths; relatórios de antes/depois.

### Fase 3 — Integração com workflow
- `clippia workflow status`/saída do make apontar para `PENDENCIAS.md` e para o gate.
- **Aceite:** operador vê "pronto pra revisão humana: sim/não + motivo" sem abrir vários arquivos.

## 6. Riscos e mitigação

| Risco | Impacto | Mitigação |
|---|---|---|
| "1 passada" mexer em conteúdo criativo | drift editorial | whitelist de campos/arquivos; diff permitido só broll.md (linhas permitidas) e decisão de câmera explícita no spec |
| Marcar pronto com aviso grave escondido | revisão humana cega | gate separa ERRO (bloqueia) de AVISO (mostra); `hook_sem_payoff` e sensível continuam visíveis |
| Divergir do preflight real | duas verdades | PENDENCIAS deriva dos mesmos achados/códigos; sem regra nova paralela |
| Câmera "no_camera" gravada sem decisão | muda intenção do render | só gravar com decisão explícita registrada; default = pendente |
| Post stale ignorado | publicar texto divergente | gate inclui `post_stale` quando houver post.yaml |

## 7. Critérios de aceite

- Existe spec de `PENDENCIAS.md` por versão (`_fontes/<v>/PENDENCIAS.md`) com campos/seções fixas e origem determinística.
- O gerador não usa LLM e não altera spec/segments/parts/receita/paths.
- Gate "pronto pra revisão humana" é calculável: preflight sem ERRO + sem broll pendente bloqueante + decisão de câmera explícita quando aplicável + post não-stale quando for postar.
- A "1 passada" só executa ações whitelisted e produz relatório; sem render/review/gatilhos-approve.
- Casos cobertos por teste: broll pendente, ok-sem-arquivo, camera refs faltantes sem decisão, hook_sem_payoff, post_stale.

## 8. Relação com outros PRDs

- `docs/prds/broll-integracao-fluxo/prd.md`: fecha o fluxo de asset/slot que alimenta a pendência de B-roll.
- `docs/prds/postagem-cola-automacao/prd.md`: consome o sinal `post não-stale` / post pronto.
- `docs/prds/avisos-regras-desacoplamento/prd.md`: fonte futura para classificar/gatear achados sem duplicar regra no gerador.
- `docs/prds/momentos-promessa-viewer/prd.md` / `clip-variants/`: upstream da qualidade do momento; este PRD só fecha mecânica pós-make.
- `docs/prds/signals-swarm/prd.md`: concluído; não interfere.
