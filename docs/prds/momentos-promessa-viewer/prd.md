# PRD ? Momentos por promessa/efeito no viewer (poucos, por?m bons)

Status: em andamento (Fase 0/1 implementada e validada em A/B mike-tyson ep001 pos-T5: 14/33 lote, 0 contrato_invalido, casos críticos preservados; calibração fina pendente). Fase 3 clip-variants alinhada em código (contrato completo quando declarado + `--init` template do spec vigente). Prioridade 1 do pipeline. Calibracao fina do gate implementada (ancora forte no texto percebido para context_ok placeholder; replay benavidez 4/22 antes/depois sem mudanca); A/B real mike-tyson 33 pendente de dados no repo.
Data: 2026-12-18.
Base: elicita??o em sess?o (Hindsight/Pre-mortem, Red Team vs Blue Team, Tree of Thoughts, Escape Room) + diagn?stico 62% stayed-to-watch + an?lise LLEO 500M views.

## Refer?ncias

- `docs/referencias/lleo-500m-views/analise.md` (hook/1?s decide; hits game; stakes/curiosidade).
- `docs/prds/clip-variants/prd.md` (A/B de hook/1?s, mesmo payoff).
- `docs/prds/signals-swarm/prd.md` (sinais = payoff/energia, n?o clareza do 1?s; conclu?do).
- `docs/prds/avisos-regras-desacoplamento/prd.md` (gates/regras desacoplados).
- Evid?ncia de c?digo: `app/factories/agents/swarm/agentes/{pool,retention,nota,hook}.py`, `app/factories/edit/preflight.py`, run real `mike-tyson` 2026-12-16 (33 momentos, 62% stayed-to-watch reportado).

## 1. Problema

- Sele??o atual privilegia mec?nica (WPM/pausas/muletas/hook_size/payoff textual) e ordem de ficha; n?o mede promessa percebida no 1? segundo nem compreens?o do espectador frio.
- `nota_viral` ? reordena??o (n?o gate) e comprimida (6?8); riscos ficam anotados.
- Resultado observado: ganchos gen?ricos/sem sujeito/contexto ("This is something they could do...", "his coach..." sem referente), clipes "quentes por?m confusos" ou mornos.
- Neg?cio: canal ~62% stayed-to-watch; prioridade ? acertar momentos (poucos, por?m bons) antes de escalar volume.

## 2. Objetivo

Selecionar/montar menos clipes, por?m com promessa clara no 1? segundo e payoff que cumpre, otimizando para **efeito percebido pelo viewer** (n?o "viralidade" abstrata).

## 3. N?o-objetivos

- N?o otimizar por score de viralidade opaco.
- N?o depender de emo??o facial/voz como seletor principal.
- N?o reduzir diversidade a zero (hits game): reprovar os ruins; manter reserva.
- N?o auto-render/auto-approve/auto-postar.
- N?o recompor segments/parts por LLM livre.

## 4. Princ?pios

- **Promessa verific?vel > r?tulo vago.** "Emo??o" s? vale se virar mecanismo chec?vel.
- **Viewer, n?o falante.** O campo descreve o que o espectador entende/sente no 1?s.
- **Gate de clareza antes de volume.** Poucos que passam gate > muitos mornos.
- **Reserva, n?o descarte cego.** Itens abaixo do gate ficam reserva (preserva hits game).
- **Determin?stico onde der; humano no gate final.**

## 5. Contrato operacional (n?cleo)

Campos por momento/variante (curtos):

| Campo | Tipo | Obrigat?rio | Regra |
|---|---|---:|---|
| `viewer_effect` | enum | sim | 1 valor: `curiosidade`, `tensao`, `surpresa`, `admiracao`, `indignacao`, `empatia`, `alivio` |
| `promise_1s` | string | sim | o que o viewer entende/espera nos 0-3s (concreto: sujeito+a??o/conflito) |
| `payoff_proof` | string/ts | sim | trecho/timestamp onde a promessa se cumpre |
| `context_ok` | bool + nota | sim | espectador frio entende sem conhecimento externo? se n?o, o que falta |

Regra de gate (sele??o/publica??o): passa quando `promise_1s` ? concreta **e** `payoff_proof` existe **e** `context_ok` ok. Falha -> reserva (n?o promovido ao lote).

Heur?sticas m?nimas de "promessa concreta" (determin?sticas, aviso/ERRO conforme calibra??o): sem pronome ?rf?o no 1?s; sem "this/they" sem referente; sem sauda??o/CTA/abertura de host; tem entidade/a??o/conflito; hook text alinha com payoff.

## 6. Onde entra no pipeline

- **Pool/sele??o:** calcular/propagar clareza do 1?s; gate antes de lote.
- **Nota/LLM:** preencher contrato (viewer_effect/promise_1s/payoff_proof/context_ok) em vez de "nota viral" solta; LLM n?o ? gate final.
- **Preflight:** pergunta operacional (entendi em 3s? promessa? cumpre? contexto?). Reusar checks existentes (pronome/contexto/hook).
- **clip-variants:** `goal` evolui para `viewer_effect + promise_1s` (A/B = duas promessas, mesmo payoff).
- **Moments.md:** mostrar campos do contrato; separar "lote (passou gate)" de "reserva".

## 7. Fases

### Fase 0 ? Baseline
- Medir lote atual: % com sujeito claro no 1?s, % com contexto_ok, % promessa cumpre payoff (amostra manual).
- Crit?rio: baseline registrado.

### Fase 1 ? Contrato + gate manual (sem modelo novo)
- Adicionar campos ao output de momentos/variants (schema compat?vel).
- Checklist/preflight operacional de 3 perguntas.
- Pol?tica "poucos por?m bons": lote s? com gate ok; demais em reserva.
- Crit?rio: pr?ximo lote montado com contrato preenchido.

### Fase 2 ? Gate determin?stico de clareza 1?s
- Regras determin?sticas para pronome/referente/abertura gen?rica/CTA/sauda??o + alinhamento hook?payoff.
- Integrar como ERRO/AVISO (via sistema de regras desacoplado quando dispon?vel).
- Crit?rio: reduz falso positivo de "gancho bom" gen?rico.

### Fase 3 ? Integra??o com clip-variants
- A/B por promessa (mesmo payoff), usando contrato.
- Crit?rio: cada variante declara promessa distinta e payoff igual.

### Fase 4 ? Calibra??o com resultado real
- Comparar stayed-to-watch / 3s hold dos clipes que passaram gate vs reserva.
- Ajustar regras; n?o overfit.

## 8. M?tricas

- % candidatos com `context_ok=true` e `promise_1s` concreta.
- % lote que passa gate.
- stayed-to-watch / reten??o 3s (principal).
- n? de comandos/interven??es manuais por clipe aprovado (secund?ria).

## 9. Riscos

| Risco | Mitiga??o |
|---|---|
| "Emo??o" vira r?tulo vago | contrato exige `promise_1s + payoff_proof + context_ok`; r?tulo ? secund?rio |
| Gate r?gido demais reduz hits game | reprova vai para reserva; lote pequeno mas com reserva |
| Subjetividade do LLM | gate determin?stico para clareza; humano confirma; LLM preenche, n?o decide |
| Clickbait/imagem negativa | regras de campanha + preflight + proibi??o de distor??o |

## 10. O que n?o fazer

- N?o substituir evid?ncia por "nota viral".
- N?o gerar score de emo??o opaco.
- N?o automatizar publica??o/aprova??o.
- N?o recompor segments por LLM.

## 11. Crit?rios de aceite (v1)

- PRD aprovado com contrato de campos e gate.
- Fase 1 execut?vel no pr?ximo lote sem mudar render/paths.
- Moments/variants conseguem carregar `viewer_effect/promise_1s/payoff_proof/context_ok`.


## 12. D?bitos t?cnicos / follow-ups

- [ ] Calibra??o fina do gate: p?s-T5 replay deu 14/33 (meta ~8-12/33); 12/14 passes dependem de `context_ok=false` sem nota LLM (softening). Ajustar ramo 1a pessoa/curiosidade para exigir ?ncora forte quando contexto ? placeholder.
- [ ] Bordas fracas no lote: `m651/m831/m186` (hook/promise vagos, confessional 1a pessoa) ? revisar heur?stica/contrato.
- [ ] `context_ok=false` sem nota LLM: sem?ntica rebaixada para evid?ncia fraca (deliberado); validar no pr?ximo A/B real.
- [ ] Prompt `nota_v4` duplicou instru??o final "Responda apenas com JSON..." (ru?do menor).
- [ ] `pool.viewer_promise()` n?o adiciona reason humano quando `context_ok=false` expl?cito sem ERRO.
- [ ] Dead param `hook_text` em `infer_viewer_effect` (n?o usado).
- [x] Cobrir com teste: caso misto (avaliado + legado sem gate) no moments_md (test_swarm_viewer_promise) e propagacao top-level no `run()`; propaga??o top-level no `run()`.
- [ ] Repetir A/B real ap?s calibra??o e registrar compara??o.
