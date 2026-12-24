# PRD — Montagem de momento pela IA (keep_ranges + nao_cortar), fit vira aparador

**Arquivo:** `docs/prds/montagem-ia-momentos/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-19
**Documentos irmãos:** `plano-implementacao.md` (a escrever antes de codar), elicitação de 2026-12-19 consolidada nesta conversa (2 lentes: Narrativa/Qualidade + Custo/Operação)
**Relação com PRDs anteriores:** continua `docs/prds/swarm-simplificacao/prd.md` (fichas em 2 estágios) e `docs/prds/momentos-promessa-viewer/prd.md` (gate de promessa); não substitui nenhum. O fit determinístico (`agentes/fit.py`) **não é removido** — vira aparador fino + fallback.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

Momentos bons nascem longos: a ficha da IA propõe histórias de até ~110s (§1.1), mas a campanha quer clipes de 15–25s (alvo 20s) com **hook → desenvolvimento → payoff**. Hoje quem enxuga é um `fit` determinístico que não entende a história: conta palavras fortes, nomes próprios e repetições (`fit.py:91-110`) e corta do menor valor ao maior. Resultado medido no run real do ep001 (`20261219-185538_swarm`, 2026-12-19): **19 dos 42 momentos fora da banda** (`duracao_fora`), e os mais longos (47–103s) ainda receberam notas 8–8,5 — ou seja, a lista promove clipe que não cabe no formato.

A tese do usuário, testada na elicitação: *decisão narrativa (qual unidade pode sair sem quebrar início/meio/fim) deve ser da LLM, que já leu a janela inteira ao montar a ficha; o código valida e mede.* As duas lentes concordaram com ressalvas: sem corrigir span e sem validação por código, IA decidindo drops esbarra no mesmo teto.

### 1.1 Estado atual

| Peça | Onde mora | Evidência |
|---|---|---|
| Unidades (frases com ID) | `factories/stages/units.py:21-43` — quebra por fim de frase/pausa ≥0,7s/teto 12s; `min_words=4` cola curta à seguinte | [V] |
| Fichas da IA (estágio 2) | `agentes/episode_map.py:291-344` — 1 chamada/janela (240–360s), 2–4 fichas; devolve `u_start/u_end/payoff_uid/hook_options/why/referents` | [V] |
| Span da ficha | prompt pede ≤100s de fala (`prompts/fichas_v1.md:17`); código corta em 110s em volta do payoff (`episode_map.py:23,37-57`) | [V] |
| Montagem em parts | `agentes/pool.py:61-80` — sem `payoff_uid`, história inteira vira `payoff`; setup = `u_start..payoff-1` | [V] |
| Fit determinístico | `agentes/fit.py:147-170` — corta ≤6 unidades (`max_drops=6`, linha 20), nunca hook/payoff, protege negação/ressalva e 1ª citação de pessoa (`fit.py:117-131`); só atua com `parts` (`fit.py:270`) | [V] |
| Duração/promotion | `objective_risks` anota `duracao_fora` sem remover (`pool.py:350-360`); `ordenar` ignora duração (`nota.py:118-128`); `dur_rule` proíbe penalizar segundos (`dur_rule_v2.md:8`) | [V] |
| Banda da campanha | `campaign_cfg.banda_dur` (`dur_min/dur_max/dur_alvo` em `campanha.json`); jake-paul = 15/25/20 | [V] |
| Contrato de parts | `core/contracts.py:112-129` — `part_indices` com `drop[]`; `parts_duration` soma duração tocada; render via `resolve.py:98-105` | [V] |
| Run real ep001 | `.clippia/runs/20261219-185538_swarm/` — 42 momentos, 19 `duracao_fora`, nota 8,5 em momento de 24s e 8,0 em 47s/54s | [V] |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Span × banda impossível: ficha de 100–110s vs banda de 25s; fit corta ≤6 unidades (teto ~72s teóricos) → `nao_coube`, momento segue longo e é promovido pela nota | [V] `fichas_v1.md:17`, `episode_map.py:23`, `fit.py:20,156,167-169`, `nota.py:128` |
| P2 | Sem `payoff_uid` válido, tudo vira `payoff` e drop é proibido em `payoff` → zero candidatos; heurístico/contíguo sem `parts` nem entra no fit | [V] `pool.py:74-78`, `fit.py:156,270-271` |
| P3 | `keep_value` é léxico (muleta, repetição vizinha, nome/dígito) — não sabe o que o payoff retoma; queda de retenção vira só aviso | [V] `fit.py:91-110,295-297` |
| P4 | `referents`/`context_missing` coletados na ficha são descartados pelo pool — antecedente de pronome se perde | [V] `episode_map.py:339-344` vs `pool.py:79-80` |
| P5 | Cold-open pode ser o próprio payoff (spoiler) e nada barra: `loop` detecta mas “nunca filtra” | [V] `hook.py:66-76`, `loop.py:7,69` |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | IA propõe a montagem enxuta (ranges do corpo + unidades intocáveis) na mesma chamada que já paga | ficha com `montagem`/`nao_cortar` válidos em ≥80% das fichas aceitas |
| O2 | Fichas longas (100–120s) entregues enxutas com início/meio/fim legíveis, mirando o **corpo tocado dentro da banda da campanha** (`{DUR_MIN}`–`{DUR_MAX}` no prompt) — meta de montagem + sinalização, **sem banda dura como gate**: curta natural fica como está e histórias bem contadas acima da banda valem mais que mutilar para caber | % das fichas longas entregues **na banda** (`na_banda=True`) **e** % da montagem original→resultado (encurtamento médio); `montagem_longa` = acima do teto `dur_max` da banda (relativo, nunca fixo); 0 `pronome_sem_referente` **novo** vs baseline |
| O3 | Fora da banda nunca passa dentro no ranking só por nota | `ordenar` com camada `duracao_fora` (0 tokens) |
| O4 | Custo extra ~zero em produção | 0 requisições extras/episódio (montagem na ficha); piloto opcional +1/janela só para medir |

## 3. Não-objetivos (YAGNI explícito)

- Fase `fit_ia` dedicada **em produção** — só como piloto de medição (passo 3 do plano), se a montagem na ficha não bastar.
- 1 chamada de IA por momento (42×) ou por janela em produção: dobra custo/latência.
- Pedir segundos/duração calculada à IA — regra do sistema: IA só devolve IDs (`common.py:1`); quem soma é `parts_duration`.
- Mexer no `dur_rule` compartilhado (4 agentes) para forçar enxugamento: cache-bust em tudo.
- Aumentar `max_drops` para 20 ou empilhar regex no `keep_value`: alonga o corte sem entender a história.
- Transformar a nota em editora: ela só vê o roteiro tocado, não as unidades dropadas (não pode restaurar antecedente).
- `keep_uids` unidade a unidade: saída longa, ID errado; ranges contíguos bastam (formato `parts` já os consome).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Editor (usuário) | lista de momentos 15–25s prontos para `swarm make`, com hook/desenvolvimento/payoff legíveis | perder contexto (pronome órfão, pergunta sem resposta) por corte burro |
| IA de fichas | instrução curta e output estruturado enxuto | ser cobrada por segundos (não sabe somar) |
| Código (pool/fit) | validar tudo sem LLM: IDs, span, duração, emenda, retenção | confiar em uid inventado (rotina: contadores em `episode_map.py:324,332`) |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Prompt `fichas_v1` passa a pedir, por ficha: `montagem` = lista ordenada de ranges do corpo `[{role: setup\|tension\|payoff, u_start, u_end}]` (payoff estreito: do `payoff_uid` + no máximo 2 unidades, espelhando `STORY_TAIL`) e `nao_cortar` = 2–5 uids que introduzem pessoa/lugar/pergunta retomados depois. Sem amarrar ao hook (cold-open continua intercambiável). |
| RF2 | `episode_map.run` valida item a item (padrão `episode_map.py:240-241,320-332`): range dentro do span aparado, uids existentes, payoff dentro; inválido descarta o item (conta em `descartes`), nunca a ficha inteira. |
| RF3 | `pool._story_raw` usa `montagem` quando válida (em vez de `setup = u_start..payoff-1`); sem montagem válida, comportamento atual intacto (fallback). |
| RF4 | `fit._protected` funde `nao_cortar` ao conjunto protegido (hoje: hook/payoff + negação + 1ª citação). |
| RF5 | Aceite da montagem = **(a)** estruturalmente válida (IDs dentro do span, ordem, sem sobreposição, payoff estreito, costuras em frase completa (`_clean`, `fit.py:139-144`), sem `pronome_sem_referente` novo — rechecados também **depois** do fit fino) **e (b) estritamente mais curta** que o original (empatar = rejeitar). **(c) Meta de enxugamento = banda da campanha NO PROMPT** (corpo tocado mirando `{DUR_MIN}`–`{DUR_MAX}`s via placeholders do `prompt_store`, relógio `[uID | segundo]` da entrada como evidência, sem escrever segundos na saída e sem literal fixo de segundos; se o arco não cabe, a história mais enxuta possível assim mesmo) + sinalização no código **relativa à banda**, **sem banda dura como gate** (decisão do usuário, 2026-12-19, corrigida pelo verificador): resultado acima do teto `dur_max` da banda (ex.: 105s de 110s numa banda 15–25s) é **aceite parcial não suficiente** — fonte `montagem` sinalizada `montagem_longa` (`dur > hi_banda`), telemetria `na_banda`; o fit fino pode aparar e `duracao_fora` segue informativo. Curta natural fica como está; histórias bem contadas acima da banda valem mais que mutilar para caber. Registrar fonte (montagem/fit/original)/dur antes-depois/Δ retenção/sinal/motivo por momento (espelho de `acoes`, `fit.py:164-166`). |
| RF6 | `nota.ordenar` ganha camada `duracao_fora` (risco presente no item → reserva, depois do gate e antes da nota). 0 tokens. |
| RF7 | Spoiler de cold-open: se `hook_options[0]` está dentro da faixa do payoff (medida `loop`), tentar o próximo; nenhum prestar → momento contíguo sem cold-open (fallback existente `pool.py:88-92`). |
| RF8 | Fingerprint/versionamento: bumpar `pool.VERSION` (e `fit.VERSION` se mudar comportamento) — mexer no fit sem bumpar é stale silencioso (P6 da elicitação). Mudança de prompt invalida só `episode_map`+`pool`+downstream (esperado, 1×). |

### 5.2 Não funcionais

- **Custo:** 0 requisições extras/episódio em produção (montagem na chamada de fichas já paga); saída +~40 tok/ficha. Piloto opcional (desenho B da elicitação) fora do escopo inicial.
- **Determinismo do código:** validação, soma de duração, demote e fallback são código puro, 0 rede; a IA só propõe IDs.
- **Cache:** o cache de LLM por chamada (`llm_client.py:292`) salva estágio 1 (mapa) quando só o prompt de fichas muda.
- **Compat:** runs antigos sem `montagem` seguem válidos (fallback = comportamento atual byte a byte); `moments.json` antigo não quebra.
- **Camadas:** `cli -> factories -> core`; paths em `settings/*.yaml`; escrita atômica nos artefatos do run (já existe).

## 6. Alternativas e escolha

| Desenho | Req extra/ep | Tokens extra/ep | Isola a variável? | Veredito |
|---|---|---|---|---|
| **A. Montagem na ficha** (+0) | 0 | ~+1–2k in, +1,2k out | Não (muda seleção+fit juntos) | **Escolhido para produção** — contexto já pago; custo ~zero |
| **B. Fase `fit_ia` por janela** | +~11–14 | +~19k in | Sim (fichas congeladas) | Piloto opcional passo 3, se A não bastar; produção volta a A |
| **C. +1 chamada/momento fora** | +19 | +~19k in | Parcial | Descartado: pior custo/latência, age tarde demais (retenção/pregate já calculados sobre a versão errada) |
| D. Só demote no ranking (sem montagem) | 0 | 0 | Sim | Insuficiente sozinho: lista ordena, mas continua sem momentos enxutos para escolher |

Critérios pesados: custo por episódio (peso alto), qualidade narrativa da montagem, risco de invalidar cache do run inteiro, reversibilidade.

## 7. Solução escolhida

### 7.1 Contrato da ficha (novo campo, retrocompatível)

```json
{
  "u_start": "u0100", "u_end": "u0118", "payoff_uid": "u0110",
  "hook_options": ["u0100", "u0104"],
  "montagem": [
    {"role": "setup",   "u_start": "u0102", "u_end": "u0106"},
    {"role": "tension", "u_start": "u0107", "u_end": "u0109"},
    {"role": "payoff",  "u_start": "u0110", "u_end": "u0111"}
  ],
  "nao_cortar": ["u0102", "u0105"],
  "why": "...", "kind": "historia"
}
```

Regras: ranges ordenados, sem sobreposição, dentro de `[u_start, u_end]`; payoff começa no `payoff_uid` e tem ≤3 unidades; a montagem **mira o corpo tocado (setup+tension+payoff) dentro da banda da campanha** (`{DUR_MIN}`–`{DUR_MAX}`s por placeholder no prompt `fichas_v2`; relógio `[uID | segundo]` como evidência, sem escrever segundos — corte setup repetitivo, pergunta-resposta redundante e detalhe que o payoff não retoma; se não cabe, a mais enxuta possível), sem banda dura como gate no código; o código aceita só se válida e **estritamente mais curta** que o original (empatar = rejeitar), e sinaliza `montagem_longa` quando o resultado segue **acima do teto da banda** (`dur > dur_max`).

### 7.2 Fluxo

```
fichas (IA) ──montagem/nao_cortar──> episode_map valida item a item ──> pool._story_raw usa ranges
                                                                              │
fit fino (código): protege nao_cortar; apara emenda limpa se ainda longa; > teto da banda sinaliza montagem_longa ───┘
                                                                              │
nota.ordenar: gate > duracao_fora > nota > retenção ──> moments.md
```

### 7.3 Peças

1. `prompts/fichas_v1.md` — instrução de montagem (curta; sem.seconds).
2. `agentes/episode_map.py` — validação RF2 + passthrough em `stories.append` (linha 341).
3. `agentes/pool.py` — `_story_raw` honra montagem (RF3) + spoiler guard (RF7); bumpar `VERSION`.
4. `agentes/fit.py` — `nao_cortar` no protegido (RF4); aceite RF5 com telemetria.
5. `agentes/nota.py` — camada `duracao_fora` em `ordenar` (RF6).

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Fichas com montagem válida | ≥80% das aceitas | `episode_map` (`descartes`) |
| Fichas LONGAS (original acima da banda) entregues enxutas pela montagem (válida + estritamente mais curta) | % na banda reportada + encurtamento médio (meta, sem banda dura como gate); acima do teto = parcial sinalizado `montagem_longa` — bem contados contam como parciais, sem penalidade se for o melhor possível | `episode_map`/`pool`/`moments.json` (flags.montagem, `na_banda`) |
| `pronome_sem_referente` novo atribuível à montagem | 0 | `pregate` no aceite |
| Requisições extras/episódio | 0 | log do run |
| Testes | suíte dos módulos tocados verde + teste novo por RF | pytest |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | IA devolve range/uid inválido em massa | 3 | 4 | 12 | Validação item a item + fallback total ao comportamento atual (RF2/RF3) | V |
| R2 | Montagem corta antecedente → pronome órfão | 4 | 3 | 12 | `nao_cortar` + `pregate` sem `pronome` novo no aceite (RF4/RF5) | V |
| R3 | Mudança de prompt invalida fichas do run (custo 1× ~14 req) | 2 | 5 | 10 | Cache salva mapa; aceitar custo único; não iterar prompt em loop | V |
| R4 | Toque no fit sem bumpar versão = stale silencioso | 4 | 2 | 8 | RF8 (bumpar `pool.VERSION`/`fit.VERSION`) | V |
| R5 | Dano narrativo concreto por momento (impacto de P3) | 3 | 3 | 9 | Medir no piloto: pré-voo em lote comparando montagem × fit atual | H |

## 10. Decisões e alternativas descartadas

| Decisão | Descartado | Por quê |
|---|---|---|
| Montagem como ranges contíguos do corpo | `drop_uids` solto unidade a unidade | Saída longa, ID errado; `parts` já consome ranges |
| Montagem só do corpo, sem hook | Montagem por hook (2–3 variantes) | Hook troca depois (`fit_hook`/`pregate`); YAGNI |
| Demote `duracao_fora` no ranking | Penalizar nota por segundos | `dur_rule` proíbe; demote é camada separada, 0 tokens |
| Fit determinístico permanece | Substituir por IA sem fallback | Uid inventado é rotina; 1 reparo de JSON não salva saída estrutural |
| Montagem só vale se encurtar: duração tocada **estritamente menor** que a do original, sem banda fixa de segundos | Aceitar ≤ original (empatar) ou forçar a banda 15–25s | Decisão do usuário (2026-12-19, correção de critério): o trabalho do clipper é entregar versão mais curta sem forçar banda — 40s enxutados de 90s é sucesso, empatar não enxugou; `duracao_fora` segue informativo e o demote segue como camada |
| Meta tocados como **alvo de prompt (banda da campanha) + sinalização relativa à banda** (`montagem_longa` quando `dur > dur_max`), sem banda dura | Qualquer encurtamento como sucesso (105s de 110s basta) ou banda dura como gate; limiar fixo de 35s | Decisão do usuário (2026-12-19, segunda correção + decisão de prompts): ficha/janela de 100–120s deve sair enxuta mirando a banda da campanha; acima do teto é aceite parcial sinalizado (fit fino apara, `duracao_fora` informativo); curta natural fica como está e bem contados acima da banda valem mais que mutilar para caber. Limiar corrigido pelo verificador (B3): nunca literal fixo, sempre relativo à banda |
| **Meta de tamanho no prompt = banda da campanha** (`fichas_v2`: corpo tocado mirando `{DUR_MIN}`–`{DUR_MAX}`s; v1 congelada intacta) | Literal fixo 20-30s no prompt ou editar a `fichas_v1` | Decisão do usuário (2026-12-19, prompts — substitui o alvo literal anterior): a banda entra por placeholder global do `prompt_store` (jake-paul renderiza 15–25s), o relógio `[uID \| segundo]` é a evidência sem escrever segundos na saída; o aceite no código continua estrutura válida + estritamente mais curta + sinalização `montagem_longa` (banda é meta de prompt, não gate duro) |

## 11. Perguntas em aberto (de verdade)

- Nenhuma bloqueante para o passo 1 (demote) + passo 2 (montagem na ficha). Piloto B (fase `fit_ia`) só se “momentos dentro da banda” ficar < 70% após a montagem — decisão delegada à medição do §8.
