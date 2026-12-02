# Elicitação: critério de seleção e cards do swarm (2026-12-01, revisor Opus)

Artefato: prompts `app/prompts/*_v2` + `interlude_planner_v1`, agentes em `app/factories/agents/swarm/agentes/`, runs Briggs `20261130-215519/230743/234201_swarm` e Caleb `20261201-015406_swarm`, gabaritos em `avaliacao/`, `benchmark-swarm.md`, `interludios-swarm-C24.md`.
Objetivo: (a) selecionar melhor para retenção na janela 25–60 s; (b) cards com menos requisições e descartes. Métodos: Hindsight (o que já se perdeu), Red Team nos prompts, Self-Consistency (votos), YAGNI.
[V] = medido em arquivo; [H] = hipótese. Campanhas analisadas em separado; Caleb não tem gabarito (`avaliacao/` vazio).

## 1. Que critério os votantes usaram de fato
- **Os 3 votantes são da mesma família** (nemotron super-vl, ultra-550b, lightning) em todos os runs [V `moment_finder.json.voters`]. "Consenso" entre modelos correlacionados vale menos do que parece.
- **O que ganha é o voto, não a retenção:** `rank_eff = votos (inteiro) + bônus de duração (≤0,5) + 0,4·heat` (`moment_finder.py:159`). Um clipe de 60 s com 1 voto nunca passa um de 26 s com 2 votos. Briggs run3: k001/k002 (3/3) têm 27 s e 26 s; Caleb: 20 de 21 clusters entre 25 e 39 s, só 1 em 50–60 s [V].
- **O finder copia as faixas das fichas do mapa.** Erros de validação "história > 120 s" repetem exatamente a ficha: Briggs u0286–u0365 (ficha u0286–u0369, 212 s), u0625–u0677; Caleb u0853–u0943 (302 s), u1028–u1072 (196 s) [V]. O mapa gera fichas de até 302 s apesar de o prompt pedir 20–120 s (`episode_map_v2.md:21`) e o código não corta. É o **maior motivo de descarte** em run3 (6 de 10 inválidos Briggs; 5 de 7 Caleb).
- **O critério "evite imagem_negativa" matou o melhor corte.** O mapa v2 marcou "jumped by ten guys" (u0746–u0787) como `imagem_negativa` e o finder v2 obedece (`moment_finder_v2.md:66`). Resultado: `ten_vs_one` (C03, 574 views, "melhor corte" da prata) aparece no run1 (k001, 3/3, aprovado) e **some nos runs 2 e 3** [V benchmark]. Ironia: o risco foi pedido na elicitação anterior (`elicitacao-swarm-utilidade.md` §3).
- **Caleb: o mesmo critério virou ruído.** 9 de 14 fichas marcadas `imagem_negativa` (o formato do programa é auditoria dura) e os finders escolheram assim mesmo (k001 3/3 "Disney/DoorDash", k004 Audi) [V]. O critério certo da campanha é "unfairly ... beyond what was shared" + "Caleb in a relevant way" (REGRAS.md:15-33); nenhum prompt ou código checa a presença do Caleb [V; `speaker_aliases` só tem Briggs/Zach em `swarm.json`].
- **Ganchos:** o código troca/recorta bem (run3: 0 descartes por gancho Briggs; Caleb 3 `hook_longo`), mas `hook_words` gera rótulos de 1 palavra ("He", "You", "So") e `hook_size` dá 1,0 para isso (`retention.py:84`) [V]. Gancho com "he" foi o motivo de rejeitar k002 UFC (3/3; rótulo do usuário nota 2 em 1627–1652) [V].
- **Categorias:** quase tudo `historia` (Briggs 13/18; Caleb 18/21) [V]: o campo não discrimina nada.

## 2. Onde o prompt induz erro ou desperdício
| # | problema | evidência |
|---|---|---|
| P1 | Prompts de sistema dizem "podcast de boxe"/Foreman/kickboxing; para Caleb o código cola um prefixo "ignore boxe" no user (`common.py:53`): instrução contraditória sistema x usuário | `episode_map_v2:10`, `moment_finder_v2:10`, `critic_v2:10`, `arbiter_v2:10`, `creator_v2:13,46` [V] |
| P2 | Exemplo do creator é o clipe real do Briggs (counter "took her the third" 3→5, map-hop USA→JAPAN) e saiu copiado no k004 | `creator_v2.md:48-49`, `creator.json k004` [V] |
| P3 | `t_min: 434` (região de exemplos do Briggs) é global em `swarm.json`; vale também para Caleb, que perde os primeiros 7 min sem motivo | `swarm.json params.t_min` [V] |
| P4 | `exclusoes.json` só filtra o votante heurístico; os LLMs recebem o episódio inteiro e 3 dos 8 primeiros clusters do Caleb (k001, k004, k008, um deles **aprovado**) estão em 4285–5100 s (barra de logos de bancos) | `evidence.py:91`, `moment_finder.py:102` [V] |
| P5 | `build_input(..., cuts=[], examples=None)`: o gancho para few-shot já existe e não é usado | `llm.py:28-40`, `moment_finder.py:102` [V] |
| P6 | Árbitro pede ajuste impossível ("substituir 'he' por 'Joshua'" na fala) ou inventa fala ("That right hand still haunts me"); `fit` não aplica nada (ajustados 0) | `critic.json` k001, k007, k009; `fit.json` [V] |
| P7 | Crítico e árbitro concordam em 10/12 (Briggs run3) e 10/12 (Caleb): o árbitro (modelo mais caro, 1 req, ~150 s) mudou 2 vereditos | `critic.json` critic_verdict x verdict_do_arbitro [V] |
| P8 | Regra de âncora diverge: creator "2 a 6 palavras", interlude_planner "3 a 8" | `creator_v2:18`, `interlude_planner_v1:23` [V] |
| P9 | Riscos que o código já detecta (pronome, referente, logo na camiseta) só aparecem DEPOIS de critic+creator: rules_reviewer bloqueou 6/6 pacotes (3 por pronome, 3 por `logo_no_quadro` DraftKings) | `rules_reviewer.json` [V] |
| P10 | Fala de abertura/CTA do host entra no payoff ("It's Mystic Zach here...", Caleb u0945 link) | `critic.json` k001 Briggs, k010 Caleb [V] |
Custo: seleção é barata (Briggs run2: 10 req; Caleb: map 2 + finder 5 + critic 3 = 10 req, ~23 min). **85% das requisições estão nos interlúdios** (67 no último run do C24, 21 só no designer) [V].

## 3. Acerto contra gabarito (Briggs; Caleb sem dados)
- Prata avaliável 3: swarm acha 1/3 em cada run (run1 ten_vs_one; run2/3 tyson_street). **Método C antigo (`_llm`) achou 2/3** [V benchmark]. `foreman_punch` nunca: a ficha Foreman tem 212 s e os votos foram descartados por span/duração [V].
- Publicados: hits = C01 Tyson (30 s, 607 views) e C03 10 contra 1 (41 s, 574); fracasso = cachorro contado pelo Zach (44 s, 2 views). Rótulos nota 2: 1362–1387, 1536–1566 (Japão/esposa), 1627–1652 (UFC) [V].
- **O que os acertos têm em comum** [V nos dados; causa H]: história em 1ª pessoa do convidado, um nome famoso ou número absurdo no gancho (Tyson; "10 guys"; "UFC"), autocontida, **25–41 s**. Nenhum acerto tem mais de 45 s; a prioridade de 60 s ainda não tem evidência a favor.
- Nota de retenção não separa bom de ruim nos pontos disponíveis: nota 2 → 0,632; notas 0 → 0,704 / 0,595 / 0,642; nota 1 → 0,532 (clusters heurísticos de run3 x rótulos) [V, n=5]. O gate `min_score 0,55` é arbitrário até calibrar.

## 4. Cards e interlúdios (run3 creator + C24)
- 6 pacotes, **21 descartes** pelo código: 6 limite de caracteres (quote > 36), 5 `title-slam` dentro do gancho (0–2,5 s), 2 card antes de 3 s, 2 `say` não achado ("had DMe me"), 5 por marca K-1 (descrição/tag/card) [V `creator.json`]. **Todos são corrigíveis por código sem requisição** (deslocar, aparar, casar aproximado, tirar só o campo).
- Mantidos: 11 cards, 11 interlúdios; tipos usados: speech-bubbles 7, map-hop 2, title-slam 2 [V]. O speech-bubbles com fala literal foi o melhor no C24 (doc "Honestidade de qualidade") e no C14 (round table) [V doc; sem views: nenhum clipe com interlúdio foi postado].
- Tipos novos: 21 req de designer para 2 tipos fracos (nota 6) e 1 recusado; o `power-meter` recebeu `value 95` (número inventado, viola "nada inventado") [V `interludes_swarm.json`].
- A IA ignora `counter` quando não há contagem explícita (ok) e pede `title-slam` no 1º nome, que quase sempre está no gancho → descarte sistemático [V 5/6 pacotes].

## 5. Alavancas ranqueadas (impacto/esforço)
| # | mudança exata | métrica (0 req quando possível) | risco |
|---|---|---|---|
| A1 A/P | `episode_map.check()`: ficha > 110 s é cortada em volta de `payoff_uid`/`hook_options` (ou dividida); finder_v3: "a faixa total da história ≤ 120 s; NÃO use u_start/u_end da ficha como parte" | erros "história > 120 s" 11 → 0; Foreman volta como cluster (benchmark) | cortar a ficha no lugar errado (usar payoff como âncora) |
| A2 A/P | `imagem_negativa` deixa de ser veto: finder_v3 troca "evite as histórias com risco imagem_negativa" por "o risco da ficha é ALERTA para título/texto, não veto; o convidado contando a própria história (inclusive como vítima, briga, derrota) não é imagem negativa"; definição por campanha vinda de `campanha.json` (`neg_rule`) | prata `ten_vs_one` volta (benchmark); Caleb: nº de fichas com risco 9/14 → ≤4 | aprovar algo ofensivo: árbitro e pré-voo continuam checando |
| A3 A/P | Entrada do finder sem unidades < `t_min` nem em `exclusoes.json` (linha "[faixa excluída]"); `t_min` por campanha em `campanha.json`; filtro igual em `prepare()` | Caleb: clusters em faixa excluída 3 → 0; tokens de entrada −15–25% [H] | nenhum relevante |
| A4 A/M | Pré-portão de código em `prepare()`: rodar `compliance.text_findings`+pronome/referente+fala de host/CTA+`logo_no_quadro` por câmera em cada voto; pronome sem dono → anexar no setup a 1ª unidade da ficha que nomeia o referente (ou overlay com o nome de `referents`); senão descartar | candidatos com risco de código no gate: Briggs 8/12 → ≤2; pacotes bloqueados no rules_reviewer 6/6 → ≤2 | anexar unidade alonga e pode piorar ritmo (medir retenção) |
| A5 A/P | Cards: reparo em código antes de descartar (início = max(início, 2,5/3,0 s); quote > 36 → maior sub-trecho literal ≤ 36; `say` por casamento normalizado; marca remove só o campo) | descartes/pacote 3,5 → < 1, revalidando o `creator.json` em cache | quote aparada perder sentido |
| A6 A/P | Prompts v3 genéricos: "podcast de boxe" → `{PERFIL}` de `campanha.json`; exemplos do creator neutros (nada do Briggs); `{SAY_RULE}` único (3–6 palavras) | 0 hashtag/tema cruzado no Caleb; checar no `creator.json` | invalida cache: agrupar tudo num v3 |
| A7 M/P | Few-shot por campanha via `examples` de `build_input`: 2 acertos (C01, C03: estrutura hook/setup/payoff em 3 linhas) + 1 erro (cachorro do Zach), marcados "já cortados, não repetir" | prata/rótulos no benchmark; nº de clipes de convidado em 1ª pessoa | cópia de tema; Caleb fica sem few-shot até ter posts |
| A8 M/P | Árbitro devolve `adjust` estruturado `{drop:[uID], prepend:[uID], overlay:[..]}`; proibido reescrever fala; `fit` aplica | `ajustar` que viram aprovados sem humano; 0 falas inventadas | árbitro escolher unidades ruins (passa pelo pré-portão de novo) |
| A9 M/P | Calibrar `retention` com 0 req: script no `swarm-benchmark` que calcula a nota para os 21 rótulos, 4 prata e posts; só depois mexer em pesos/`min_score` | Spearman nota x rótulo; separação nota 2 x nota 0 | n pequeno: usar como alarme, não como verdade |
| A10 M/M | Cards por código: tipo decidido pelo dado (1º nome → title-slam após 2,5 s; número dito → counter; lugar → map-hop; frase ≤ 36 → speech-bubbles/quote; `context_missing` → card); IA só escreve o texto | requisições/clipe; descartes; uso de speech-bubbles | ficar repetitivo ("template") |
| A11 B/P | Ranking: votos com teto (máx. 2) + retenção calibrada + duração; heurístico como desempate | mediana de duração dos aprovados; prata | só depois de A9 |
| A12 M/P (Caleb) | `speaker_aliases` e `neg_rule` em `campanha.json`; aviso se Caleb fala < 20% do clipe; termos de política/ofensa ("extra chromosome", "evil MAGA") viram risco de código | Caleb k009/k002 sinalizados antes do critic | falso positivo em fala legítima |

## 6. O que NÃO fazer (YAGNI)
- Não criar tipos novos de interlúdio por clipe (21 req para 2 tipos fracos); usar o catálogo até um clipe com interlúdio ser postado e medido.
- Não adicionar votantes nem trocar o roteador antes de A1–A4: hoje o desperdício é de faixa/regra, não de modelo.
- Não esticar clipes para 60 s: os acertos têm 30–41 s e o `fit` não esticou nada; esperar dados de views.
- Não treinar ranker com 6 posts e 21 rótulos; não usar visão para escolher momento.
- Não fundir crítico e árbitro ainda (P7 é n=24); só observar mais 2 runs.

## 7. Plano em 5 fatias
1. **F1 código, 0 req (P):** A1 + A3 + A5 + parte "host/CTA" de A4; testes em `app/tests/`; revalidar `creator.json` e fichas em cache. Medir descartes.
2. **F2 prompts v3 num lote só (P, ~7 req por campanha):** A2 + A6 + span em A1 + A8; 1 run Briggs e 1 Caleb; benchmark.
3. **F3 calibração, 0 req (M):** A9; decidir pesos/`min_score` e A11.
4. **F4 pré-portão completo + Caleb (M):** A4 com reparo de pronome + A12.
5. **F5 cards por código (M):** A10 + A7; medir req/clipe e descartes; postar 2 clipes e ler views D+1/D+7.

## 8. Decisões para o usuário
1. "10 contra 1" e histórias em que o convidado apanha/briga contam como imagem negativa? (Recomendo: não, se ele conta e ri; vale para o A2.)
2. Prioridade de 60 s: manter como peso ou deixar neutro em 25–60 s até haver views de clipes > 45 s?
3. Conflito de gabarito: em 2331–2377 e 2166–2206 vale a prata (posts com views) ou o rótulo nota 0? Define o few-shot (A7).
