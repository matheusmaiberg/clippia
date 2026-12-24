# PRD — Swarm: banda curta 12–25s no padrão Double Coverage Cuts (achar e julgar momentos curtos)

**Arquivo:** `docs/prds/swarm-banda-curta-double-coverage/prd.md`
**Status:** rascunho, aguardando OK
**Data:** 2026-12-22
**Origem:** elicitação sobre o diagnóstico `docs/planejamento/03_estilo/raio-x-double-coverage-cuts.md` (§§3–5), métodos na §7.4. Sem código neste PRD.
**Documentos irmãos:** nenhum separado — plano 80/20 na §7.3; critérios de aceite na §5.3.
**Relação com PRDs anteriores:** continua a medida `loop` já mergeada (origin/main `86def8f`, PR #77: fecha honesto, spoiler textual, tempo sub-unidade — `agentes/medidas/loop.py:1-7`) dando consequência a ela no desempate (RF6). Integra o sistema de reações já existente do `signals-swarm/prd.md` (concluído): motor `factories/moments/signals.py` + consumo atual no pool — este PRD não constrói detector novo, só promove o sinal à nota/ordenação (RF4). Não substitui `momentos-promessa-viewer/prd.md`: o contrato `context_ok` dele continua; este PRD adiciona um eixo separado de universalidade (RF3) e não mexe no gate de reserva. Dead-air trim na *montagem* continua dono de `corte-qualidade-dead-air-fillers/prd.md`; aqui a descoberta só sinaliza (RF5).

Legenda: **[V]** verificado no repositório (arquivo:linha conferido em 2026-12-22 na worktree `loop-fix@2ecf68f`, conteúdo equivalente ao origin/main `86def8f`) · **[H]** hipótese a confirmar na implementação.

---

## 1. Problema

O swarm precisa achar e julgar bem momentos no padrão do canal Double Coverage Cuts: clipes curtos de 12–25s, cold-open no meio da frase, arco fechado, tema universal sem lore prévio, reação do host no meio e ritmo alto. Hoje o sistema pune esse formato em três camadas antes da nota, mede o gancho pela unidade inteira, não enxerga universalidade nem falante, e a medida `loop` só anota sem mover ranking — então um momento tipo Briggs (14s, arco completo) nasce rebaixado.

### 1.1 Padrão alvo (5 clipes, raio-x §3)

| Padrão | Evidência no canal [V, raio-x §§1–4] |
|---|---|
| Duração 12–25s, arco fechado | 14s, 25s, 12s, 16s, 16s; os 2 maiores (470k, 271k) têm início/conflito/resolução fechados dentro do clipe (§4) |
| Cold-open no meio da frase | Briggs abre sem contexto: *"How hard did he hit? He hit me so hard at one point..."* (§2.1) |
| WPM 210–248, zero ar morto | 248/220/240/210/213 WPM; respiração >0,15s cortada (§§1, 3.3) |
| Reação do host 1–2s em 00:03–00:08 | 4/5 clipes, corte para o rosto de Mystic Zach (§3.4) |
| B-roll literal por palavra-chave | substantivo dito → clipe em <0,3s: *"16oz gloves"*, *"knocked me out"* (§3.5) |
| Título: pergunta Title Case + 1–2 palavras CAPS + `?!` + 2 emojis | fórmula fixa dos 5 títulos (§3.6) |

Fator que separa 470k/271k de 24k–42k (§4 do raio-x): **universalidade** (não exige conhecer lore) + **arco completo vs fragmento**.

### 1.2 Defeitos (evidências re-verificadas)

| # | Defeito | Evidência [V] |
|---|---|---|
| P1 | Banda 25–60s/alvo 60 punindo 12–25s em 3 camadas: geração só dentro da banda (`windows.py:15-25`, `heuristic.py:173,188,198` com `dur_pref` monotônico até o alvo); prompt da nota com teto 4 fora da banda (`nota_v4.md:32`); ordenação com camada `duracao_fora` antes da nota (`nota.py:125-146`, `ordenar` linha 146). Não some, fica embaixo. `fit` estica curto até piso/alvo (`fit.py:241-269`, `swarm.json:35-42` stretch_to 58). | `core/contracts.py:20-21,24-44`; `prompts/nota_v4.md:32`; `agentes/nota.py:125-146`; `agentes/fit.py:199-269` |
| P2 | Cold-open premiado no conceito, punido na forma: prompts permitem frase do meio (`fichas_v3.md:25`, `hook_words` [i,j]), mas o hook é a unidade inteira (caption até 20s, `captions.py:36`) ≤3,5s+0,6s (`contracts.py:107-108`); `hook_words` recorta texto, não duração (`hook.py:14-21,48-62,81`); estourou → `hook_longo` e o pool arranca o cold-open (`pool.py:366-382`, `_sem_cold_open` 313-339). Âncora da nota manda 0–2 para "começa no meio da frase" (`nota_v4.md:23,29`). | `agentes/hook.py:10-11,48-62,81`; `agentes/pool.py:313-339,366-382` |
| P3 | Loop só anota: "nunca filtra nem reordena" (`medidas/loop.py:7`; regime em `medidas/__init__.py:1-3`), entra como 1 linha-resumo com caveat de proxy (`loop.py:14-16`, `nota.py:80-81`), não é desempate (`swarm.json:16-19` = retention, heat). Não mede semântica/surpresa (declarado). `loop_vao_min_s=8` é hipótese (`loop.py:6,13`) — impossível num clipe de 12s. | `medidas/loop.py:6-7,13-16`; `medidas/__init__.py:1-3,11`; `swarm.json:13,16-20` |
| P4 | Universalidade não existe: só `context_ok` binário de compreensão (`nota_v4.md:43-45`); fallback sem LLM marca `true` (`viewer_promise.py:275-288`, linha 283). `context_missing` da ficha (`fichas_v3.md:21`) nem entra no candidato da nota (`nota.py:75-90`). O'Malley compreensível ≈ Briggs sem contexto — o eixo que separa 470k de 24k é invisível. | `prompts/nota_v4.md:21,40-45`; `agentes/nota.py:75-90`; `core/viewer_promise.py:283` |
| P5 | Reação existe mas não move a nota: o motor acústico já mede `reacao/grito/excitacao` por unidade (`signals.py:88-126`), porém é opt-in por campanha (`sinais.ativado` default false, `signals.py:146-156`), anônimo no mix mono e agregado por unidade (sem onset sub-unidade). Consumidores hoje: bônus na geração heurística (`heuristic.py:201-205`) e, só com `sinais.usar_no_pool`, desempate no pool após retenção com gate de hook/contexto (`pool.py:606-660,818-827,1294-1295`); as tags `{reacao}/{pico +NdB}` até chegam ao roteiro da nota (`evidence.py:63-79`, `nota.py:90`), mas o prompt as rebaixa a "energia, nada além" (`nota_v4.md:54`), a retenção não as consome e o desempate da nota as ignora (`swarm.json:16-19`). Falante no roteiro também não existe (`common.py:96-105`); a trilha visual de falantes é reusável (`speakers.py:32-58`). | `factories/moments/signals.py:88-126,146-176`; `agentes/pool.py:501-557,563-660,818-827,1249,1294-1315`; `agentes/evidence.py:63-79`; `agentes/common.py:96-105`; `prompts/nota_v4.md:54` |
| P6 | Ritmo desalinhado: pace 210–248 WPM vale 0,20–0,58 (rampa 190→290, `retention.py:13,64`: (210−190)/100=0,2; (248−190)/100=0,58); payoff zera sem parte payoff (`retention.py:57-68`); `{pausa Ns}` visível só ≥1,5s (`evidence.py:20,86-87`), embora os gaps por palavra já sejam medidos (`retention.py:40-49`) e o detail exista (`retention.py:70-71`) mas não chegue à nota (só components, `nota.py:77`). Ar morto intra-unidade (até 20s) nunca é cortado na descoberta — unidade inteira ou nada. | `agentes/retention.py:13,37-49,57-71`; `agentes/nota.py:75-79` |
| P7 | B-roll e título são pós-seleção: descoberta não pontua substantivo visualizável; nota não vê título (vê hook+overlay, `nota.py:78`); fórmula Title Case+CAPS+`?!`+🥊: 0 matches em `app/prompts` [V grep]. B-roll/layout/legenda nascem na receita de render (raio-x §5a). | `agentes/nota.py:75-79`; grep `Title Case\|🥊` em `app/prompts` = 0 |

Mecanismo que já existe e muda o desenho: a banda é **por campanha** e já fia ponta a ponta — `campaign_cfg.banda_dur` (`campaign_cfg.py:96-132`, valida lo<alvo≤hi), runner injeta `dur_band` (`pool.py:487-493`), `fit` deriva alvos da banda (`fit.py:42-50,53-84`), heurístico gera janelas [min,max] (`windows.py:15-25`). Declarar banda curta na campanha piloto é config, não refactor (Red/Blue, §7.4).

---

## 2. Objetivos

| ID | Objetivo | Medida (detalhe §5.3/§8) |
|---|---|---|
| O1 | Banda curta 12–25s é faixa legítima de primeira classe na campanha que a declara, sem as 3 punições de P1 | Replay §8: candidatos 12–25s gerados, sem `duracao_fora`/teto 4 dentro da banda; default global (25,60,60) byte-idêntico |
| O2 | Cold-open de meio de frase julgado pelo que entrega, não punido pela forma | Âncora corrigida (fase 1); hook sub-unidade ≤3,5s sem `hook_longo` destrutivo (fase 2, RF2) |
| O3 | Nota enxerga universalidade, falante/reação, ritmo e contexto que hoje são invisíveis | Campos no candidato + no JSON `nota/1`; exposição no `moments.md` (§5.3) |
| O4 | Loop, b-roll-abilidade e título entram na etapa certa com consequência proporcional | Loop vira desempate (RF6); b-roll só anota (RF7); fórmula de título na postagem (RF8); nenhum vira gate (RF9) |

## 3. Não-objetivos (YAGNI explícito)

- **Mudar o default global 25–60s** (`contracts.py:20`): banda é por campanha [V `campaign_cfg.py:96-106`]. Default curto quebraria replay/campanhas 25–60 sem evidência (Red Team).
- **Loop como gate/filtro**: é proxy regex EN com caveat declarado (`loop.py:14-16`). Consequência máxima dele = desempate entre notas iguais (RF6).
- **Medição semântica dedicada de surpresa/fechamento** (novo LLM/juiz): a nota já lê o roteiro e julga semanticamente; juiz extra custa requisição sem evidência de ganho (Challenge/YAGNI).
- **Layout 50/50 e legenda na linha 50% neste PRD**: são receita de edição/render (receita `dividido` já existe), não descoberta. Dono: etapa de receita/apoio-ao-editor, não o swarm.
- **Detector novo de reação/risada (áudio, facial ou diarização)**: o motor `signals.py` já existe e é integrado pelo RF4. As limitações dele (anônimo, por unidade) viram RF condicionado e riscos (§9), não projeto paralelo.
- **Trilha paralela de candidatos 8–25s nem mexer na cota de fichas** (2–4/janela 240–360s, `swarm.json:8-9`) na fase 1: só se o replay pós-banda mostrar pool sem curtos (§8, passo 9 condicional).
- **Coleta automática de views/retention**: fora da implementação. Este PRD só especifica o dado que falta para calibrar limiares (§8). O campo `views` existe e é manual (`campaign/models.py:36`, `tracking.py:326-346`) e `PlatformPost` não tem campo de retenção [V `models.py:28-40`]; não inventar pipeline agora.
- **Score composto opaco de "viralidade"**: sinais separados e expostos; ordenação continua nota + desempate (`nota.py:136-146`).
- **Fórmula de título julgada pela nota**: título é embalagem pós-seleção (RF8 decide a etapa).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário editor | Ver no `moments.md` banda, loop, lore_dep, WPM/pausa, reação e b-roll hits lado a lado; escolher ids como hoje | Ser surpreendido por gate novo removendo candidato |
| Modelo da nota (`critic_cold_viewer`) | Roteiro com falante, contexto que falta, detail de retenção; âncoras coerentes com o gesto vencedor | Inventar falante/lore sem evidência no roteiro |
| Agente executor futuro | Passos P/M/G com arquivo provável (§7.3) e aceites binários (§5.3) | Mudar default global nem golden sem registro |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito | Origem |
|---|---|---|
| RF1 | **Banda curta de primeira classe por campanha.** Campanha pode declarar banda 12–25s (`dur_min/dur_max/dur_alvo` via `campaign_cfg.banda_dur`, `campaign_cfg.py:96-132`). Dentro da banda declarada: geração em [12,25] (janelas já parametrizadas, `windows.py:15-25`), `fit` sem stretch obrigatório para cima (`fit.cfg_banda`, `fit.py:42-50`), `dur_rule` coerente com a banda (sem exigir 25–60), teto 4 da nota **não** se aplica dentro da banda (`nota_v4.md:32` lê `{DUR_RULE}`), e a camada `duracao_fora` em `ordenar` (`nota.py:125-146`) só marca quem está fora da banda **declarada**. Sem declaração, contrato global (25,60,60) intacto. O piso é 12 (mínimo observado nos 5 clipes); 8–11s continua fora da banda mas na lista, como hoje. | P1 · Red/Blue + Tree (caminho certo: config) |
| RF2 | **Cold-open de meio de frase.** Fase 1: âncora 0–2 da nota deixa de ser "começa no meio da frase" e passa a punir frase truncada sem entrega ("começa truncado e nunca entrega o payoff" / "não se entende sozinho") — meio de frase com entrega continua elegível a 9–10 (`nota_v4.md:23,29` corrigidos). Fase 2: hook sub-unidade de verdade — parte `hook` pode declarar `w_start/w_end` (palavras dentro da unidade); duração medida pelos timestamps das words; `hook_longo` só dispara se o trecho ≤3,5s+0,6s (`contracts.py:107-108`) não existir nem com trim; guarda de spoiler mantida (`pool.py:362-364`); sem words alinhadas, fallback = comportamento atual (unidade inteira). Propaga para `parts_duration`/retenção/loop/render ou o RF2-fase2 não declara feito. | P2 · Tree (âncora certa/P; trim provável/G; subir HOOK_MAX descartado) |
| RF3 | **Sinal de universalidade na nota.** Novo campo `lore_dep` 0–2 no JSON da nota ("0 = circula sem conhecer ninguém; 2 = só importa para quem já conhece personagem/lore"), **separado** de `context_ok` (compreensão). Sem teto automático por este campo na fase 1 — ele informa a nota via texto da âncora e a exposição (a intensidade desse rebaixamento é a Q2 §11). O `context_missing` da ficha (`fichas_v3.md:21`) entra no texto do candidato. Exposto no `moments.md`. Fase 1: **não** é gate nem reserva — o gate de `viewer_promise` fica como está. | P4 · Red/Blue (transparência, não censura anti-nicho) |
| RF4 | **Reação existente integrada (sem detector novo).** (a) O motor `factories/moments/signals.py` (RMS/ZCR em janelas de 25ms, limiares relativos ao episódio, `signals.py:88-126`) já produz por unidade `reacao/grito/excitacao/pico_db`, cacheado por episódio com chave sha1(wav+params+unidades) (`signals.py:159-176`); as tags `{reacao}/{grito}/{pico +NdB}` já chegam ao roteiro da nota via `evidence.tags` (`evidence.py:63-79`, `nota.py:90`) **quando** `sinais.ativado=true` na campanha (default false, `signals.py:146-156`) e há wav local (`signals.py:162-166`). (b) Promove-se o consumo, sem tocar no motor: a âncora da nota trata `{reacao}/{grito}` acústico e `{risada}` textual (`heuristic.py:39,54` — canais distintos) concentrados nos primeiros ~8s do clipe como evidência positiva de beat de reação, desde que o hook/contexto esteja ok (mesma ideia do gate do pool, `pool.py:606-620`) — substituindo o rebaixamento `nota_v4.md:54`; e `reacao` entra no desempate da nota após o loop (`[retention, loop, reacao, heat]`) usando `excitacao_max/n_reacao` que o pool já calcula por candidato (`pool.py:563-597`, preservados em `nota.py:250`). Sem `sinais` ativados/disponíveis, ordem e prompt idênticos aos atuais. (c) Falante é eixo separado e condicionado: etiqueta de `speakers.speaker_track` (câmera, passo 3b) é o que permite dizer "host reagiu"; o motor acústico **não distingue host de convidado** (wav mono único do mix, `signals.py:129-135`) nem localiza o início dentro da unidade (stats agregadas, `_d` descartado, `signals.py:76-85,112-120`). Logo o sistema sustenta "reação acústica na janela inicial", **não** prova um cutaway de 1–2s em 00:03–00:08 — esse continua decisão de montagem. Nenhum texto novo afirma dono da reação quando só há marca acústica. | P5 · adenda sinais (integração certa/P; atribuição condicionada) |
| RF5 | **Ritmo.** (a) O detail da retenção (WPM, maior pausa intra, `retention.py:70-71`) entra no texto do candidato — hoje só components (`nota.py:77`). (b) Saturação de pace na faixa do padrão: `pace_hi` efetivo 250 no piloto (210→0,33; 248→0,97 pela fórmula `retention.py:64` com `pace_lo=190`), via params/cfg; default global só muda após replay §8 sem dano às demais campanhas. (c) Ar morto intra-unidade: fase 1 só **sinaliza** (maior pausa entre palavras já medida, `retention.py:40-49`); o trim intra-unidade na descoberta depende do mesmo contrato sub-unidade de RF2-fase2 — na montagem, dead-air por palavra já existe (PRD irmão). | P6 · Red/Blue (pace certo; trim impossível sem RF2) |
| RF6 | **Loop como desempate ponderado, sem gate.** `medir` ganha `score` 0–1 honesto: fechou com marcador = 1; fechou só estrutural (`fecha_tipo="payoff"`, `loop.py:4`) = 0,5; não fechou/spoiler = 0. `swarm.json` desempate vira `[retention, loop, reacao, heat]` (reacao = RF4, só com sinais) (`nota.py:140-146` já aceita chave genérica). Vão mínimo efetivo proporcional: `min(loop_vao_min_s, 0,35 × dur)` — clip de 12s não nasce zerado por uma constante de 8s (`swarm.json:13`, hipótese declarada `loop.py:6`). Caveat de proxy mantido na íntegra (`loop.py:14-16`). Regime "só código, 0 requisição" preservado (`medidas/__init__.py:1-3`). | P3 · Tree (desempate provável/P-M; gate descartado) |
| RF7 | **B-roll-abilidade na descoberta, só anotando.** Medida nova no regime `medidas` (`medidas/__init__.py:11` REGISTRO): conta âncoras do léxico de B-roll **da campanha** (gatilhos/léxico existentes, nunca lista global em código) no trecho tocado; grava hits em `medidas.json`, expõe no `moments.md`. Sem léxico na campanha = medida ausente. Fase 1 não entra no desempate nem na nota como peso — premia na escolha do editor, não vira portão. | P7 · Red/Blue (só-anota vence; peso descartado na fase 1) |
| RF8 | **Fórmula de título na postagem, fora da nota (decisão explícita).** A fórmula "[pergunta Title Case] + [1–2 palavras CAPS] + `?!` + [emoji de rosto + 🥊]" entra no prompt/elo de postagem-SEO (onde o título nasce hoje, pós-seleção), validada lá. A nota continua julgando o momento assistível; o título **não** entra no sinal da nota. O candidato inclui `title`/`overlay` no texto só quando existirem (hoje `nota.py:78` já inclui overlay; título não). | P7 · Challenge/YAGNI (etapa certa) |
| RF9 | **Nenhum sinal novo remove, filtra ou reserva candidato.** Princípio atual preservado ("nada é removido ou bloqueado", `nota.py:3`): lore_dep, loop, b-roll, falante e pace informam nota/desempate/exposição; saída continua com todos os candidatos do pool. | P1–P7 · Pre-mortem |

### 5.2 Não funcionais

| ID | Requisito |
|---|---|
| RNF1 | Medidas novas e scores = só código, 0 requisição (`loop.py:1`, `medidas/__init__.py:1`); campos novos da nota vão no mesmo JSON existente — nenhuma chamada LLM extra na fase 1. |
| RNF2 | Fallback honesto sempre: sem vídeo/câmeras → script sem falante (`speakers.py:4`); sem words → hook por unidade; sem léxico → sem medida b-roll; sem fase `medidas` → nota e moments.md como hoje (`medidas/__init__.py:3`). |
| RNF3 | Banda só por config da campanha (`campaign_cfg.banda_dur`) — nenhuma flag de CLI muda duração; caminhos travados em `settings/*.yaml` (regra do repo). |
| RNF4 | Determinismo: mesmos inputs (replay congelado) → mesma ordenação; golden do replay só muda de propósito, com diff registrado (§8). |
| RNF5 | Sem rede/LLM para testar os aceites (§5.3 usa replay sintético e transporte congelado existente). |

### 5.3 Critérios de aceite testáveis por RF

| RF | Aceite (observável, sem "melhorar a nota") |
|---|---|
| RF1 | (a) Campanha sintética com banda (12,25,25): pool gera ≥1 candidato 12–25s a partir do fixture; nenhum candidato dentro de [12,25] carrega risco `duracao_fora`; `{DUR_RULE}` renderizado cita a banda declarada, não 25–60. (b) Com banda default, replay funil inalterado vs golden atual (23 momentos, camadas gate>`duracao_fora`>nota — `test_swarm_replay.py:1-4,47`). |
| RF2 | Fase 1: `nota_v4` renderizado **não** contém "começa no meio da frase" como âncora 0–2 e contém a âncora nova de truncamento sem entrega (asserção textual no teste). Fase 2: unidade de ~12s com `hook_words` cobrindo 2,8s por timestamps → `fit_hook` aceita com `hook_s≈2,8` (sem `hook_longo`, sem `_sem_cold_open`); `parts_duration` exclui as palavras fora do trecho; fixture sem words → resultado idêntico ao atual. |
| RF3 | Transporte de nota sintético devolvendo `lore_dep` → campo preservado no item/`moments.md`; `candidate_text` contém o `context_missing` da ficha quando presente e não contém quando ausente; candidato com `lore_dep=2` e nota 9 sintética continua no lote (não reservado por este campo). |
| RF4 | Com fixture `signals/1` de marks sintéticas: (a) `candidate_text` contém `{reacao}`/`{pico +NdB}` na unidade marcada (via `evidence.tags`, `evidence.py:63-79`); (b) dois candidatos de mesma nota/retenção/loop → maior `sinais.excitacao_max` (campo do pool, `pool.py:590-597`) ordena primeiro; (c) `sinais.ativado=false` ou wav ausente (`signals.py:162-166`) → ordem e prompt idênticos aos atuais; (d) falante: `script_lines(..., speakers={uid:"ZACH"})` etiqueta e, sem trilha, saída byte-idêntica; com só marca acústica, o texto do candidato não atribui dono à reação. |
| RF5 | Fixture 248 WPM com `pace_hi=250` → `components.pace ≥ 0,9` (hoje ≈0,58); `candidate_text` contém WPM e maior pausa do detail; com cfg default, components idênticos aos atuais. |
| RF6 | Dois candidatos mesma nota/retenção: maior `loop.score` primeiro; clip sintético 14s fechado com marcador → score 1 e vão ≥ vão_min efetivo (0,35×14≈4,9 ≤ vão); clip com spoiler → score 0; sem fase `medidas`, ordem idêntica à atual. |
| RF7 | Trecho com 2+ âncoras do léxico da campanha (ex.: "16oz gloves") → medida presente com hits≥2 em `medidas.json`/`moments.md`; campanha sem léxico → medida ausente (nunca inventa). |
| RF8 | Prompt de postagem renderizado contém a fórmula (Title Case + CAPS + `?!` + 🥊); prompt da nota **não** exige título; validação existente de título na postagem continua passando. |
| RF9 | Replay: `n_candidatos` de saída == entrada do pool em todos os fixtures, inclusive com todos os sinais novos zerados/ausentes. |

## 6. Alternativas e escolha

| Critério | A. Config por campanha + sinais nas etapas certas (escolhida, faseada) | B. Default global 12–60 em `contracts.py:20` | C. Trilha paralela dedicada 8–25s | D. Só trocar a âncora da nota |
|---|---|---|---|---|
| Resolve P1 sem quebrar quem não quer curta | **Sim** (banda já é por campanha [V]) | Não — muda todo mundo | Sim, mas duplica funil | Parcial (3 camadas continuam) |
| Esforço | **P na fase 1** | P | G | P |
| Risco de inundar de fragmento | Baixo (RF6/RF9 + nota pune sem payoff) | Alto | Médio | Alto |
| Reversível | **Sim** (config) | Sim | Não | Sim |

**Escolha: A**, faseada §7.3. B cai pelo Red Team (não-quebra vs ganho nenhum sobre A, já que `banda_dur` existe). C fica condicional (§8/passos). D é subconjunto da fase 1 de A — sozinha não destrava geração nem ordenação.

## 7. Solução escolhida

### 7.1 Fluxo

campanha declara banda 12–25 (config) → pool gera em [12,25] e `fit` deriva alvos → fase `medidas` (loop com score + b-roll só-anota); tags `{reacao}` do motor `signals.py` já fluem pelo `evidence.tags` quando `sinais.ativado` → nota lê roteiro com tags de reação (e falante quando houver trilha visual), `context_missing`, detail de ritmo e medidas; devolve nota + `lore_dep` → `ordenar`: gate → `duracao_fora` (só fora da banda declarada) → nota → desempate retention → **loop** → **reacao** (só com sinais) → heat → `moments.md` expõe tudo → título nasce na postagem com a fórmula (RF8).

### 7.2 Contrato (campos novos, todos opcionais/compatíveis)

- Nota: `lore_dep: 0|1|2` (ausente = não avaliado, nunca presumir 0). `context_ok` intacto.
- Medida loop: `score: 0|0.5|1` derivado de `fecha_tipo`/spoiler (campos atuais `loop.py:4`); `vao_min_efetivo` registrado no output da medida.
- Medida broll: `{hits: int, ancoras: [str]}` ou ausente.
- Parte `hook` (fase 2): `w_start/w_end` opcionais — ausentes = unidade inteira, contrato atual válido.

### 7.3 Plano 80/20 (ordenado; P ≤ meia sessão, M 1 sessão, G 2+ sessões)

| # | Passo | RF | Esforço | Arquivo provável | Método que originou |
|---|---|---|---|---|---|
| 0 | Baseline no replay congelado (contagem de candidatos 12–25s no pool/topo) + declarar banda (12,25,25) na campanha piloto + conferir fiação `dur_band`/`pace_hi`/dono do prompt de título | RF1 | P | `campanha.json` da piloto (docs da campanha); leitura em `pool.py:487-493`, `campaign_cfg.py:96-132` | Pre-mortem ("se ao menos medir antes") |
| 1 | Âncora 0–2 corrigida + `lore_dep` no contrato da nota | RF2-f1, RF3 | P | `app/prompts/nota_v4.md:23,29,43-45` | Tree (caminho certo) |
| 2 | `candidate_text`: `context_missing`, detail de retenção (WPM/maior pausa), title quando existir | RF3, RF5a, RF8 | P | `agentes/nota.py:71-91` | Escape Room (mínimo visível) |
| 3 | Integrar a reação **existente**: âncora de reação na nota + `reacao` no desempate reusando `sinais.excitacao_max/n_reacao` do pool — sem detector novo e sem tocar em `signals.py`; tags já fluem via `evidence.tags` | RF4 | **P** | `app/prompts/nota_v4.md:54`, `agentes/nota.py:136-146` (val() p/ sinais; campos já em `pool.py:590-597`, preservados `nota.py:250`), `swarm.json:16-19` | Adenda sinais (integração certa) |
| 3b | Falante no roteiro da nota via `speaker_track` (é o que atribui host/convidado), fallback sem etiqueta — opcional, enriquece a leitura do RF4 | RF4 | M | `agentes/common.py:96-105`, `agentes/nota.py:90` (reusa `agentes/speakers.py:32-58`) | Tree (provável/condicional) |
| 4 | `loop.score` + vão proporcional + `loop` no desempate | RF6 | P–M | `agentes/medidas/loop.py`, `agentes/nota.py:136-146`, `swarm.json:13,16-19` | Red/Blue (desempate, não gate) |
| 5 | `pace_hi=250` efetivo no piloto via params; registrar delta no replay | RF5b | P | `swarm.json:23-34` / cfg de retenção (`retention.py:13,32`) [H fiação no passo 0] | Red/Blue |
| 6 | Medida b-roll só-anota (léxico da campanha) + coluna no moments.md | RF7 | M | novo `agentes/medidas/broll.py`; `agentes/medidas/__init__.py:11` | Challenge (só-anota, não peso) |
| 7 | Fórmula de título no elo de postagem/SEO | RF8 | P | prompt de postagem (`creator_v4.md` / `seo.py`) [H dono no passo 0] | Challenge/YAGNI |
| 8 | Fase 2: hook sub-unidade ponta a ponta (`w_start/w_end`, durações, retenção, loop, render) + trim de ar morto intra-unidade na descoberta | RF2-f2, RF5c | G | `core/contracts.py:112-129`, `agentes/hook.py:48-62,81`, `agentes/pool.py:313-382`, consumidores de render [H mapear] | Tree (provável, não certo) |
| 9 | Condicional: se §8 mostrar pool sem curtos, trilha paralela/cota de fichas | RF1-ext | G | `swarm.json:7-13`, `prompts/fichas_v3.md:16-17,23` | Pre-mortem |

### 7.4 Elicitação aplicada (método → o que revelou)

- **Red Team vs Blue Team** sobre "banda curta 12–25": Blue provou que o mecanismo já existe por campanha (`campaign_cfg.py:96-132`, `fit.py:42-50`) — logo nada de default global. Red derrubou: score de lore como gate (viés anti-nicho), loop como gate (proxy), pace alto recompensando fragmento rápido, e título dentro da nota. Resultado: RF1/RF3/RF6/RF8 nas formas limitadas acima.
- **Hindsight/Pre-mortem** ("se em 2027 continuou sem achar curta, foi porque..."): banda declarada mas geração sem candidatos curtos; vão_min=8 zerando loop de clipe de 12s; campos novos ignorados pelo modelo. Daí: baseline obrigatória (passo 0), vão proporcional (RF6), exposição no moments.md independente da nota (RF3/RF7) e passo 9 condicional.
- **Tree of Thoughts** por correção, classificado certo/provável/impossível: config de banda = certo; âncora = certa; reação acústica = certa como integração (motor `signals.py` já existe — adenda do usuário), mas atribuição host/convidado a partir do áudio = impossível no motor (mix mono anônimo, sem onset persistido) → falante só via câmera/cache existente = provável/condicional (passo 3b); hook sub-unidade sem mexer no contrato de parts = impossível honesto (duração medida ≠ tocada) → fase 2/G; lore por regex = impossível confiável → campo do LLM; trim intra-unidade na descoberta sem contrato sub-unidade = impossível → só sinaliza (RF5c).
- **Challenge from Critical Perspective/YAGNI**: cortou juiz semântico de surpresa, layout 50/50/legenda (receita), trilha paralela imediata, coleta automática de métricas e score opaco — cada corte justificado na §3.
- **Escape Room**: sob a restrição "mudar o resultado numa campanha piloto sem refactor de contrato", o mínimo é passos 0–4 (config + prompts + candidato + sinais existentes + desempates) — é a fase 1 do plano; todo o resto é fase 2/condicional.

## 8. Métricas de sucesso e validação

- **Replay antes/depois** (mesma campanha/episódio, respostas congeladas — `test_swarm_replay.py:1-4`): golden só muda de propósito com diff registrado; default (25,60,60) byte-idêntico.
- **Taxa de curtos**: % de candidatos 12–25s no pool e no top-10 antes/depois na piloto. Alvo numérico é registrado no passo 0 a partir do baseline — não inventar número antes de medir.
- **Aceites §5.3** um por RF, em teste sintético/replay, sem rede.
- **Views/retenção por clipe: hoje não há série utilizável.** [V] `PlatformPost` tem `views` manual (`models.py:36`) atualizado via CLI (`tracking.py:326-346`), vínculo clipe→momento existe (`models.py:48`), mas **não há campo de retenção** (stayed-to-watch/hold 3s) no schema [V `models.py:28-40`] e a população de `views` não é automática comprovada [H]. Para calibrar `vao_min`, `pace_hi` e peso de `lore_dep`, coletar por clipe publicado: views, retenção 3s/stayed, likes/views, junto de `clip_id + momento id + banda/sinais do run`. Até lá, limiares novos ficam declarados como hipóteses (mesmo regime de `loop.py:6`), não como verdades medidas.

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Banda curta infla momento trivial/fragmento no topo | 4 | 3 | 12 | RF9 (sem gate novo mas nota pune sem payoff, âncoras `nota_v4.md:20-23` intactas); métrica de curtos no §8 | H |
| R2 | Cold-open/trim (RF2-f2) corta contexto necessário (referente, nome) | 4 | 3 | 12 | `nao_cortar` protegido (`fichas_v3.md:24`); fallback unidade inteira sem words; guarda de spoiler mantida | V mecanismo / H impacto |
| R3 | `lore_dep` vira viés contra nicho que a campanha quer | 3 | 3 | 9 | Não-gate na fase 1 (RF3); exposto para o editor decidir; Q2 §11 | H |
| R4 | Loop desempate recompensa regex EN em campanha PT/sem marcador | 2 | 3 | 6 | Só desempate entre notas iguais; score 0,5 para fecho estrutural; caveat mantido | V (EN-only é premissa do módulo) |
| R5 | Pace recompensa fala rápida confusa/fragmento | 3 | 2 | 6 | Pace é 1 componente (peso 0,15, `swarm.json:27`) via retention; piloto primeiro (passo 5) | H |
| R6 | Erro de câmera em `speaker_track` etiqueta falante errado e polui a nota | 3 | 2 | 6 | Fallback sem etiqueta (`speakers.py:4,37`); cache existente; `WIDE/AD` já excluídos (`speakers.py:10`) | V |
| R7 | Hits de b-roll recompensam name-drop vazio | 2 | 3 | 6 | Só anota na fase 1 (RF7), fora de nota e desempate | H |
| R8 | Prompt da nota inchado → modelo ignora/inventa os campos novos | 3 | 3 | 9 | Campos opcionais com fallback (RNF2); aceites §5.3 checam presença no candidate_text e preservação no JSON | H |
| R9 | Reação acústica anônima atribuída ao host sem prova (convidado exaltado na própria punchline vira `grito/reacao` no mix) | 3 | 4 | 12 | RF4 proíbe afirmar dono sem trilha visual; texto diz "reação acústica" sem falante; atribuição só via `speakers.py` (passo 3b) | V (limitação do motor: wav mono único, `signals.py:129-135`) |
| R10 | Limiar relativo por episódio marca ênfase comum como reação (top ~5%, `signals.py:42-43,105`) e unidade longa (até 20s, `captions.py:36`) dilui onde a reação ocorreu | 2 | 3 | 6 | Piso absoluto de 5dB junto ao percentil; consequência só desempate após retention/loop; nunca afirma posição 00:03–00:08 dentro da unidade | V |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Banda curta por declaração da campanha (12–25) | Default global 12–60 em `contracts.py:20` (B, §6) | Mecanismo por campanha já existe e fia ponta a ponta [V]; default global quebra replay de quem não pediu curta |
| D2 | Loop = desempate `[retention, loop, reacao, heat]`, score marcador=1/payoff=0,5 | Loop como gate, filtro ou peso na nota | Proxy declarado (`loop.py:14-16`); desempate é a consequência proporcional |
| D3 | Universalidade = `lore_dep` separado de `context_ok`, sem gate na fase 1 | Fundir em `context_ok` ou regex de lore | Compreensão ≠ importar-se (P4); regex de lore é impossível confiável (Tree) |
| D4 | Reação: integrar o `signals.py` existente (tags já fluem + desempate), sem detector novo; falante só via `speaker_track` com fallback silencioso | Detector novo de risada/reação; exigir `sinais` sempre; inferir falante do prompt ou do áudio | Motor já mede por unidade com cache [V `signals.py:88-126,159-176`] e o pool já calcula `sinais` por candidato (`pool.py:590-597`); o áudio mono não atribui dono — atribuição é da câmera (`speakers.py:32-58`) ou não se afirma |
| D5 | Título: fórmula na postagem; nota não julga título | Fórmula no prompt da nota | Título é pós-seleção hoje (P7); julgar vazio atual polui a nota |
| D6 | B-roll-abilidade só anota (medidas), léxico da campanha | Peso no desempate/nota na fase 1; léxico global em código | R7; dado de campanha não mora em código (contrato do repo) |
| D7 | Hook sub-unidade é fase 2 (contrato de parts) | Medir por words e tocar unidade inteira; subir `HOOK_MAX_S` | Medido ≠ tocado seria mentir a duração; hook longo sem trim troca o defeito de lugar |
| D8 | Nenhuma decisão delegada nesta revisão | — | Pendências viram perguntas §11, não decisões silenciosas |

## 11. Perguntas em aberto (de verdade)

1. Campanha piloto é a `shannon-briggs` e a banda declarada é (12, 25, alvo 25)? Alguma campanha real do repo deve nascer já com a banda curta declarada?
2. `lore_dep=2` apenas exposto no `moments.md` (proposta) ou a âncora da nota já deve rebaixar esses momentos (faixa 5–6) além do texto? Nenhum gate na fase 1 — ok?
3. `pace_hi=250` só nos runs da campanha piloto (params do run) ou novo default de retenção após o replay mostrar zero dano nas demais?
4. Confirma RF8: fórmula de título só na postagem e nota fora disso — ou o overlay/título do momento deve nascer na descoberta em algum caso?
5. Quem vai preencher views + retenção por clipe (§8) no futuro — manual no tracking ou coleta automática (Postiz/YouTube)? Este PRD não implementa coleta; precisa de um dono para os limiares saírem de hipótese.
