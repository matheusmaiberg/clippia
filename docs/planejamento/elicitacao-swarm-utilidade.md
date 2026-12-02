# Elicitação: deixar o swarm (e o episode_map) mais útil (2026-11-30, revisor Opus)

Artefato: run `runs/20261130-215519_swarm/` (episode_map, moment_finder, critic, gate) + prompts `*_v1` + ARCHITECTURE (IA).
Objetivo: clipes de ~1 min com altíssima retenção, dentro do REGRAS.md. Métodos: Red Team, Pre-mortem, Tree of Thoughts (+ YAGNI).

## 0. Números do run real (verificados nos JSON)
| fase | modelo(s) | req | tempo | resultado |
|---|---|---|---|---|
| episode_map | super-vl | 2 | 180 s | 13 capítulos, 25 pessoas, 2 marcas, 16 candidatos |
| moment_finder | super-vl, ultra, lightning (em SÉRIE) | 6 | **1590 s** | 30 propostas, **13 válidas (43%)**: 10 `hook_nao_literal`, 6 hook > 3,5 s |
| critic | ultra (crítico) + lightning (árbitro) | 3 | 368 s | 12 candidatos: 5 aprovados, **6 rejeitados SÓ por duração** |
Total: 11 requisições (1% da cota diária) e ~36 min. **O gargalo é latência e desperdício de votos, não requisições.**

## 1. O que o episode_map já entrega e o que falta
Valioso (verificado): capítulos com tom (a [patrocinador] foi isolada como capítulo `promocional`, u0250–u0285); pessoas com papel e "exige conhecimento prévio";
marcas com `first_uid`; candidatos amplos que acertaram o gabarito (u0763–u0771 = `ten_vs_one`, o melhor corte do usuário; u0717–u0724 = `tyson_street`, base do C01, o post com mais views: 607).
Falta (verificado):
- **Contrato de duração contraditório.** episode_map/critic/arbiter dizem "25 a 45 s"; moment_finder diz "40 a 60 s"; o validador aceita [15, 60]. Resultado: o árbitro rejeitou k002/k003/k004 (curtos) E k006/k007/k008 (51–53 s, justamente o alvo de ~1 min). Esse é o defeito nº 1.
- **Narrador x protagonista errado.** O mapa diz "o cachorro leão de Logan quase atacou Briggs"; nas unidades u0661–u0669 quem conta é o Zach ("Shannon saved my life"). Isso vaza via `brief()` para finder e critic, e é exatamente o clipe do Zach que a regra 6 exige.
- **Sem "ficha da história":** o mapa não diz quem narra, quem é "he" em cada trecho, onde está o payoff, qual a melhor frase-gancho (por ID), nem o contexto mínimo que o espectador frio precisa. Tudo isso o finder re-deduz 3 vezes e erra.
- **Sem cobertura:** não cruza capítulos com os cortes já feitos (C01, C03, C09, C12, C14, C22, C23), então não aponta sobras.
- Notas `notes` em português alimentam modelos que escrevem overlay/título em inglês; tudo bem, mas títulos não podem ser derivados do resumo (que erra), só das unidades.

## 2. Ideias ranqueadas (impacto / esforço P-M-G)
| # | ideia | imp | esf | evidência / mecanismo |
|---|---|---|---|---|
| 1 | **Contrato único de duração** em `swarm.json` (janela decidida: **25–60 s, peso crescente perto de 60 s**; ex.: bônus linear 45->60 s no ranking, condicionado ao pré-score de retenção) injetado como `{DUR}` em TODOS os prompts; duração sai do LLM e vira checagem de código (o árbitro não julga segundos) | A | P | 6/12 rejeições foram só duração; prompts se contradizem |
| 2 | **Gancho por ID, não por texto literal.** Finder devolve `hook_uid` (+ opcional `hook_words: [i,j]` índices de palavra); o código recorta a frase completa mais curta <= 3,5 s; se passar, vira aviso + `ajustar`, não descarte | A | P | 10 votos mortos por `hook_nao_literal`; Tyson (u0717–u0733) morreu por hook de **3,6 s** (0,1 s acima) |
| 3 | **episode_map v2 = "fichas de história"** por candidato: `narrator`, `about`, `referents` ({uid: "he"->"Foreman"}), `context_needed` (1 linha em inglês, candidata a cartão), `hook_uids` (2–3), `payoff_uid`, `zach_focus`, `neg_risk`, `story_span` (início/fim reais da história) | A | M | lion dog atribuído errado; critic gastou o debate em pronome/duração em vez de retenção |
| 4 | **Checagem barata do mapa em código** (sem LLM): nome da pessoa aparece no texto de `first_uid`? `narrator` bate com o falante/câmera (diarização ou `cameras.json`)? marcas do mapa ∪ `marcas_bloqueadas.json` viram lista de bloqueio do clipe | A | P | evita propagar alucinação do mapa (o prompt do finder já diz "o mapa pode errar", mas nada confere) |
| 5 | **Auto-fixer de duração/gancho** (`moment_fixer`, já previsto no plano 10.6): rejeitado só por duração -> estender com unidades da `story_span` (setup antes, payoff depois) até 50–58 s; 1 chamada para todos | A | M | k004 Foreman (18 s, gabarito `foreman_punch`) e k003 Logan/Tyson (22 s) são bons e só curtos |
| 6 | **Paralelizar os 3 votantes** (`moment_finder.py:54` é laço em série) e enviar só os capítulos com candidatos ±120 s | A | P | 1590 s -> ~550 s esperado; 20 req/min comporta 3 simultâneas |
| 7 | **Pré-score de retenção em código** antes do critic (reaproveitar `clip-score`/`metas.json`): palavras/s, maior silêncio, tempo até o 1º nome, pronome antes de nome, muletas ("you know what I mean" 3x em k009), distância hook->payoff, Zach na tela | M | M | hoje o ranking é voto (k005 aprovado com 1/3; voto != qualidade) |
| 8 | **Pacote de postagem** para aprovados (1 chamada): 3 títulos que variam UMA variável, overlay 2 linhas, caption com `#DoubleCoverage`, pergunta de CTA, texto de thumbnail; o código valida marca/japonês/IA/hashtag e exige que cada afirmação cite um uid | M | P | C01 A/B mudou layout E título juntos (inconclusivo); títulos do gate já saem bons (k001, k005) |
| 9 | **Plano de cartões/interlúdios ancorado** (`title-slam`, `map-hop`, `speech-bubbles`, `lower-card`): âncora = `uid` + índice de palavra; alimentado por `context_needed` e `people.notes` (quem é Lennox/Foreman em 1 linha). Só texto, nada gerado por IA na imagem | M | M | resolve `contexto_faltando` sem esticar o clipe |
| 10 | **Relatório de cobertura/sobras** (código): capítulos x cortes feitos x candidatos não usados -> fila do próximo lote, com prioridade para `zach_focus` | M | P | regra 6; capítulos Rampage/Klitschko/Joe Rogan sem corte |
| 11 | **Árbitro = modelo mais forte** e riscos detectados por código **não removíveis** pelo LLM | M | P | árbitro (lightning, o menor) chamou de "infundado" o `marca_no_texto` UFC no k007 que o código achou (regra 12) |
| 12 | Aprender com `publicados.csv`/`rotulos.jsonl` | B hoje | M | 6 posts, 0 com 10k, 21 notas; e a nota 0 em 2331–2377 contradiz o `prata` "melhor corte" (versões diferentes). Usar só como few-shot (2 bons, 2 ruins), não como modelo |

## 3. Riscos e o que NÃO fazer (YAGNI)
- **Pre-mortem "daqui a 1 mês nenhum clipe do swarm passou de 10k":** causa provável = o swarm otimiza o que é fácil de medir (votos, formato) e não o que segura o scroll (gancho nos 3 s + payoff). Defesa: ideias 2, 5, 7; o julgamento cego do usuário continua mandando.
- **Red Team (mapa errado vira título errado):** se o pacote de postagem (8) ler o resumo do mapa, "dog almost attacked Briggs" vai para o título. Regra: textos de tela/título só podem afirmar o que está em uids citados; o código confere.
- **Imagem negativa (regra 9):** o mapa marcou como candidato o "Joe Rogan ... fumar um baseado" (u0467–u0475) e "10 universitários / shouldn't have been there". `neg_risk` na ficha + critic; não deixar humor de droga passar como `humor`.
- **Não** construir as 17 factories do plano agora; nenhuma nova fase antes de a fatia 1 subir a validade de 43% para >80%.
- **Não** adicionar mais votantes: com 43% de validade, mais votos = mais lixo; consenso 3/3 só aconteceu 1 vez (k001).
- **Não** treinar ranker com 6 linhas de publicados nem usar visão pós-render ainda.
- **Não** deixar a IA escrever segundos nem escolher marcas d'água/logos; **não** usar imagem/voz gerada (regra 11), e cartões são texto revisado.
- **Não** cortar a cota de requisições como meta: 11 req/run é irrelevante; meça `wall_s` e % de votos válidos.
- Cache: trocar o prompt do mapa invalida mapa + fases seguintes (~11 req, ~36 min hoje); agrupar as mudanças de prompt numa versão v2 só.

## 4. Plano em 5 fatias (cada uma medível; ordem = dependência)
**F1 - Contrato e gancho (P).** `swarm.json` ganha `durations` e `hook_max_s`; prompts `episode_map_v2`, `moment_finder_v2`, `critic_v2`, `arbiter_v2` usam `{DUR}`; finder devolve `hook_uid`; `core/contracts.validate_moment` recorta o hook e rebaixa 3,5–4,5 s para aviso.
Teste em `app/tests/test_parts.py` (hook 3,6 s = aviso, não erro). Rodar `py -3.12 -I -X utf8 app/run.py swarm-run --campaign shannon-briggs --session-limit 20`.
Medir: votos válidos >= 24/30; 0 rejeições por duração dentro de 25–60 s; cluster do Tyson (u0717–u0733) presente; duração mediana dos aprovados >= 45 s.
**F2 - Fichas de história + checagem do mapa (M).** `episode_map_v2` com o bloco `stories[]` (campos da ideia 3); `episode_map.py:check()` confere nome em `first_uid`, uids dentro da faixa, `narrator` x câmera; `brief()` passa as fichas (não os resumos) ao finder/critic.
Medir: lion dog com `narrator: Mystic Zach`; 0 pessoas com nome ausente do `first_uid`; queda de `pronome_sem_referente`/`contexto_faltando` no critic.
**F3 - Velocidade (P).** Votantes em paralelo (ThreadPool de 3) em `moment_finder.py`; janela por capítulos com candidatos ±120 s. Medir: `moment_finder.json.wall_s` < 600 s sem perder nenhum cluster do run anterior.
**F4 - Fixer + árbitro forte (M).** `agentes/moment_fixer.py` + `moment_fixer_v1.md` (só para `ajustar`/duração, estende pela `story_span`); árbitro = ultra; riscos de `compliance.text_findings` travados.
Medir: k003/k004 voltam aprovados com 45–60 s; nenhum risco de código some no gate.
**F5 - Pacote de postagem + cartões + cobertura (M).** `agentes/packaging.py` (títulos x3, overlay, caption, CTA, plano de cartões com âncora uid+palavra) só para aprovados, validado por `compliance`; `swarm-coverage` lista sobras.
Medir: 100% dos textos passam no pré-voo sem edição de marca/japonês; tempo do "aprovado" ao "postado"; A/B de título com layout fixo (D+1 e D+7).

## 5. Decisões para o usuário
1. **Peso de duração** (janela 25–60 s já decidida): o bônus para ~60 s vale sempre ou só quando o pré-score de retenção não cai (sem silêncio > 1,5 s, sem muleta repetida)? (Recomendo condicionado: esticar para 60 s com enrolação mata a retenção.)
2. **Árbitro:** trocar para o modelo mais forte (ultra) e tornar riscos do código inegociáveis para o LLM? (Recomendo sim; custo 0 requisição extra.)
3. **Ordem:** gastar a próxima rodada (~15 req, ~15–20 min após F3) só em F1+F2 e julgar às cegas antes de qualquer agente novo de títulos/cartões? (Recomendo sim.)

## 6. Dados/entradas que faltam ao swarm e ao episode_map (priorizados por impacto/esforço)
Fato: `evidence.py` hoje só passa marcas de texto (excl/forte/risada escrita/hist/patrocínio), pausa > 1,5 s e capítulos do YouTube; diz explicitamente que heatmap e loudness não existem (`yt_meta.heatmap` = null).
Formato no prompt: sempre **por unidade e compacto** (sufixo `{spk=Z, wps=3.9, gap=0.2}`) ou bloco curto no cabeçalho; nada de segundos que o LLM possa copiar como saída.
| # | dado | de onde vem (estado) | custo | impacto | como entra |
|---|---|---|---|---|---|
| D1 | **Quem fala** por unidade (Zach/Briggs/ambos) | `cameras.json` + câmera ativa por frame (já existem refs `zach.jpg`/`briggs.jpg`/`wide.jpg`) ou diarização simples | máquina M, 0 req | **A**: corrige narrador (lion dog), pronomes, regra 6 (clipe com Zach), pergunta do host como setup | marca `{spk=Z}` por unidade; campo `narrator` na ficha |
| D2 | **Ritmo de fala** (palavras/s, maior silêncio interno, sobreposição/interrupção) | `episodio.aligned.json` (existe, ~20 ms) | código P, 0 req | **A** para retenção: identifica trechos que aguentam 60 s sem enrolar | `{wps, gap}` por unidade; pré-score (ideia 7) |
| D3 | **Muletas e repetição** ("you know what I mean", "man", frases repetidas) por unidade | texto alinhado (existe) | código P | A: alvo natural de `drop` para caber mais história em 60 s | marca `{filler=2, rep=u0381}`; o finder recebe a lista de drops sugeridos |
| D4 | **Força de gancho por unidade** (frase curta <= 3,5 s, número, negação/reviravolta, superlativo, nome famoso, pergunta) | código sobre o texto + D2 | P | A: hook nos 3 s; candidatos a `hook_uid` já pré-filtrados | lista `hook_candidates` por ficha (uids), não texto livre |
| D5 | **Mudança de assunto** (similaridade entre janelas vizinhas, perguntas do host como fronteira) | texto + D1 (pergunta do Zach) | código M (TF-IDF, sem pacote novo) | M-A: `story_span` com início/fim reais; evita emenda entre histórias | limites de história pré-calculados entregues ao mapa |
| D6 | **Cobertura**: cortes já feitos (C01…C23) com uids e status (postado/views) | `cuts/*/_fontes/clip.json` + `publicados.csv` (existem) | P | M: não repetir história; puxar sobras e Zach | bloco "JÁ CORTADOS: u0763–u0777 (C03, 574 views)…" |
| D7 | **Few-shot do gosto do usuário**: 2–3 melhores e piores roteiros | `prata.json`, `rotulos.jsonl`, `publicados.csv` (existem; poucos e com conflito na nota de 2331–2377) | P | M: calibra critério melhor que regra escrita | 2 exemplos curtos no prompt do finder/critic; revisar a contradição antes |
| D8 | **Regras da campanha por clipe** (checklist estruturado) | `REGRAS.md` + `marcas_bloqueadas.json` + `compliance` (existem) | P | A em segurança (regras 6, 9, 11, 12) | JSON curto no critic/árbitro; violação de código = trava |
| D9 | **Logo/patrocínio no quadro por faixa de unidades** (camiseta [patrocinador], cartela de anúncio) | `cameras.json` (caixas de logo) + detecção de tomada de anúncio do motor | M | M: evita escolher história inteira em tomada que força `split` ou corte | marca `{logo_cam}`/`{ad_shot}` por unidade |
| D10 | **Energia de áudio** (loudness por unidade, picos, risada ACÚSTICA, não só escrita) | `ffmpeg ebur128` no wav de `transcricao/audio/` (não existe ainda) | máquina P (~1–2 min), 0 req | M: hoje "risada" só se for escrita; reação real do Zach é sinal forte | marca `{loud=+6dB, laugh}` |
| D11 | **Glossário de boxe + linha do tempo do convidado** (títulos, lutas, anos, quem é quem) | descrição/tags do `yt_meta.json` (existem) + arquivo curado à mão `contexto/convidado.json` (não existe; fonte externa revisada pelo usuário) | P (1x por episódio) | M: `context_needed` e cartões `lower-card` corretos sem o LLM inventar | bloco fixo no cabeçalho, marcado "fonte: curado" |
| D12 | **Catálogo do que dá para mostrar**: fotos de famosos disponíveis, vídeos externos, tipos do motion (`title-slam`, `map-hop`, `speech-bubbles`, `lower-card`) | `assets/` (imagens, gifs, sons), `app/factories/motion` (existem) | P | M: plano de cartões realista; não sugerir foto que não temos | lista de nomes/ids disponíveis no prompt do pacote (F5), não no finder |
| D13 | **Heatmap do YouTube** ("mais repetidos") | `yt-dlp` (campo veio null neste vídeo; pode aparecer quando o vídeo tiver mais views) | 0 req, rede | A se existir; hoje 0 | re-tentar `yt-dlp` semanalmente; marca `{hot}` |
| D14 | **Comentários do YouTube** (frases citadas, timestamps citados) | `yt-dlp --write-comments` (não baixado; `comment_count` existe) | rede P | M: o público aponta o momento; timestamps viram uids no código | top 20 comentários com timestamp -> uids |
| D15 | **Hotwords/nomes canônicos** (grafia certa: "Mercer", "Klitschko", "Alana") | lista pendente no AGENTS.md; `people` do mapa já é um rascunho | P | B-M: títulos/legendas sem nome errado ("Mims Lewis" em u0400) | dicionário de correção aplicado ao texto de tela/legenda |
Ordem recomendada: **D2+D3+D4 (ritmo, muletas, gancho) e D6+D8** primeiro (código puro sobre arquivos que já existem, alimentam a prioridade para ~60 s); depois **D1** (quem fala, maior ganho de compreensão); depois D5, D10, D7; D11–D15 quando F5 (pacote/cartões) existir. YAGNI: não baixar heatmap/comentários de outros vídeos nem montar base de biografias automática (risco de fato inventado).
Medida: correlação do pré-score (D2–D4) com as notas cegas do usuário nos próximos 20 rótulos; se não separar bons de ruins, não vale subir peso.

## Resumo
- O swarm roda barato (11 req) mas lento (36 min) e desperdiça 57% dos votos em formato, não em conteúdo.
- Defeito nº 1: durações contraditórias entre prompts (25–45 x 40–60); metade das rejeições foi só por isso, incluindo os clipes perto de 1 min.
- Defeito nº 2: hook exigido como texto literal e limite rígido de 3,5 s; matou o Tyson (base do post com mais views) por 0,1 s.
- O mapa acerta onde estão as histórias (pegou `ten_vs_one` e `tyson_street`), mas erra quem narra (lion dog = Zach, regra 6).
- Maior alavanca: transformar o mapa em "fichas de história" (narrador, referentes, contexto, ganchos e payoff por uid) e usá-las como contexto fixo.
- Depois: fixer que estende clipes bons e curtos, votantes em paralelo, pré-score de retenção em código, pacote de postagem validado.
- Árbitro deve ser o modelo mais forte e não pode apagar risco que o código detectou (UFC no k007).
- Não aprender com publicados ainda (6 posts, 0 com 10k); não adicionar votantes nem as 17 factories.
- Títulos e cartões só afirmam o que está em uids citados; nada de imagem/voz gerada.
- Plano: F1 contrato+gancho, F2 fichas, F3 velocidade, F4 fixer+árbitro, F5 pacote/cartões/cobertura; cada uma com métrica.
- Meta de F1: >= 80% de votos válidos e 0 rejeição por duração (janela 25–60 s, peso perto de 60 s).
- Dados novos (seção 6): primeiro os de custo 0 que já estão no disco (quem fala, ritmo, silêncio, cobertura, few-shot); heatmap/comentários não existem hoje.
