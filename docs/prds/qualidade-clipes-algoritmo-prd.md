# PRD — Qualidade dos clipes para o algoritmo (Shorts travado em ~1.000 views)

**Arquivo:** `docs/prds/qualidade-clipes-algoritmo-prd.md`  
**Status:** proposto — pesquisa + diagnóstico; nada implementado; aguardando OK do usuário e as respostas da §9  
**Objetivo:** Descobrir por que clipes com ~80 % de retenção param em ~1.000 views no YouTube Shorts, separar o que é fato do que é folclore, e transformar isso em (a) um backlog priorizado de mudanças no pipeline que aumentem **valor original real** e conformidade, e (b) um plano de experimentos de 2 semanas, com poucos clipes e 1 variável por vez, usando a receita `podcasts/simple-plus` como braço de tratamento contra as receitas antigas.

Legenda: **[V]** = verificado (URL + data da fonte, ou arquivo:linha no projeto); **[H]** = hipótese (sem fonte direta; precisa de teste).
Data desta pesquisa: 2026-12-06.

**Correção de escopo (do usuário, 2026-12-06):** os vídeos travados foram feitos com as receitas **antigas** (`standard`/`standard-interludes`/`split*`: legenda MAIÚSCULA de 2 palavras amarela, hook de texto, pops, riser, 1,15x). O C01 em `simple-plus` (trilha "Sweet Dreams slowed", B-roll do Cejudo, face tracking) **ainda não foi postado** — é o experimento atual. Portanto: receitas antigas = suspeitas da causa; `simple-plus` = hipótese de tratamento; trilha comercial e B-roll de terceiros = **riscos a resolver antes de postar**, não causa do passado.

---

## 1. Resumo executivo

1. **Hipótese principal (confiança média-alta) [H, apoiada em V]:** o canal está sendo lido como **agregador/re-upload**. Em **2026-10-01** o YouTube anunciou que o feed de Shorts passa a dar *menos distribuição* a canais "primarily aggregating or re-uploading other creators' videos without significant changes" e listou como **insuficientes** "minor technical edits or template-based changes" — cortar, **acelerar**, legendar, trocar música **[V: TeamYouTube/Rene Ritchie, 2026-10-01, §2]**. As receitas antigas são exatamente isso: mesmo template em todo clipe, 1,15x de velocidade, legenda + riser + pops, sem comentário próprio **[V: `recipes/podcasts/standard/recipe.json:12,20-31`, `split/recipe.json:12`]**. **Permissão da campanha não conta**: a política de conteúdo reutilizado "applies even if you have permission from the original creator" **[V: support.google.com/youtube/answer/1311392]**; o anúncio de outubro não diz nada sobre clipping autorizado **[V: ppc.land, 2026-10]**.
2. **80 % de retenção não contradiz isso.** A retenção é medida em quem *ficou*; quem decide a expansão é a fração "**chose to view** vs swiped away" e a satisfação, e o rebaixamento por originalidade age **antes**, no tamanho do lote de exploração **[V: Help 12220281; Todd Sherman 2023-08-23; Beaupré 2026-09-01]**. ~1.000 views com contagem por *play* (desde 2025-03-31) tem cara de **lote de exploração que não expandiu** **[V p/ contagem; H p/ interpretação]**.
3. **A `simple-plus` sozinha provavelmente NÃO resolve a H1** [H]: face tracking, música, B-roll e legenda limpa são, pela régua do YouTube, ainda "edições técnicas/template". Ela até **tira** o pouco de contexto que havia (hook desligado: `simple-plus/recipe.json:5,24-25`). Ela testa estética/retenção, não originalidade. O braço que testa a H1 é **simple-plus + camada editorial própria** (§7).
4. Confiança por hipótese e teste barato:

| # | Hipótese | Confiança | Teste barato (1 variável) |
|---|---|---|---|
| H1 | Canal classificado como agregador/reutilizado (template + speed + sem comentário) | média-alta | Braço C: mesma receita + "take" original (cartão de análise/opinião ou voz humana própria) vs sem; medir "Shown in feed" em 72 h |
| H2 | "Chose to view" baixo (primeiro frame/1º segundo não segura o swipe) | média | Ler Studio dos clipes travados (custo zero); depois A/B de primeiro frame em clipes diferentes |
| H3 | Mesmo momento postado por dezenas de clippers da campanha (conteúdo quase idêntico; e o swarm escolhe pelo heatmap = os mesmos picos que todo mundo pega) | média | Escolher momentos fora do top-3 do heatmap; comparar feed impressions |
| H4 | Cold start / canal sem histórico ou com nicho misturado (boxe + finanças + vape) | média | Ver se as 3 campanhas saem no mesmo canal; canal dedicado a boxe/podcast |
| H5 | Audiência-semente errada (geo BR para conteúdo em inglês) | baixa-média | Studio → Geografia; Reach exige ≥ 50 % anglófono |
| H6 | Metadados (título/tags/hashtags) | baixa (oficial: hashtag/miniatura pesam pouco) | Corrigir os bugs da §5.4 sem tratar como causa |
| H7 | Duração/loop | baixa (oficial: "sem duração ideal") | Só depois de H1–H3 |
| H8 | Content ID / música | baixa no passado (receitas antigas sem trilha comercial); **alta como risco** da `simple-plus` | Rodar o C01 sem a trilha comercial; ver aba Direitos autorais após upload não listado |

---

## 2. Achados da pesquisa (com fontes)

| # | Achado | Fonte (data) | Marca |
|---|---|---|---|
| P1 | 2025-07-15: "repetitious content" renomeado para **"inauthentic content"** no YPP (conteúdo massificado/repetitivo). Política de **reused content** continua separada e cobre clipes, compilações, reações, comentário. | [Social Media Today](https://www.socialmediatoday.com/news/youtube-clarifies-monetization-update-inauthentic-repeated-content/752892/) (2025-07); [Engadget](https://www.engadget.com/entertainment/youtube/never-fear-reaction-videos-are-still-allowed-under-youtubes-new-inauthentic-content-policy-222401009.html) (2025-07-15) | [V] |
| P2 | Reused content = "repurpose content that's already on YouTube... without adding significant original commentary, substantive modifications, or educational or entertainment value". Vale **mesmo com permissão** do criador original ("not based on copyright, permission, or fair use"). Avaliado **no canal inteiro**; "if we cannot clearly tell that you made the content" → pode perder monetização do canal todo. Permitido: reação com comentário, crítica, "edited footage with added storyline", criador visível ou explicando o que acrescentou. | [YouTube Help 1311392](https://support.google.com/youtube/answer/1311392?hl=en) (lida 2026-12-06) | [V] |
| P3 | **2026-10-01 — "Prioritizing original content on Shorts"**: sistemas de recomendação de Shorts priorizam original; canais "primarily aggregating or re-uploading ... without significant changes will likely see less distribution". Não contam: "minor technical edits or template-based changes", VO que só descreve a tela, cortar/acelerar/legendar/trocar música. Canal que migra para original tem alcance "re-avaliado" (sem prazo). Sem aviso ao canal afetado; sem menção a clipping autorizado. | [ppc.land](https://ppc.land/re-uploaded-shorts-lose-reach-as-youtube-favours-original-clips/) (2026-10); [Search Engine Journal](https://searchenginejournal.com/youtube-original-shorts-reposted-clips-reach/591774/) (2026-10); [OutlierKit](https://outlierkit.com/resources/youtube-shorts-original-content-update/) (2026-10); post oficial [support.google.com/youtube/blog/470890423](https://support.google.com/youtube/blog/470890423) (texto não renderizou no fetch; citações via ppc.land/SEJ) | [V] (via cobertura secundária com citações literais) |
| P4 | Monetização ≠ distribuição: (a) YPP/reused content = elegibilidade; (b) Creator Pool de Shorts exclui "reuploading other creators' content ... compilations with no original content added"; (c) desde 2026-10-01, também **distribuição**. | [Help 12504220](https://support.google.com/youtube/answer/12504220?hl=en); ppc.land (2026-10) | [V] |
| P5 | Feed de Shorts: mostra a um grupo pequeno, mede **viewed vs swiped away** e expande ou encolhe ("depending on how that goes, it may get a lot more traffic or it may kind of taper off"). "The audience is the algorithm." Sem duração ideal; horário irrelevante; "nothing unlocks at five or 10 shorts per day"; hashtag opcional; miniatura com impacto mínimo no feed. Apagar e repostar: "risk ... gets seen as spam". | Todd Sherman, Creator Insider, [youtube.com/watch?v=n3jsYK_-aRU](https://www.youtube.com/watch?v=n3jsYK_-aRU) (2023-08-23), compilado em [OutlierKit](https://outlierkit.com/resources/youtube-shorts-algorithm/) | [V] |
| P6 | Studio: "Shown in feed" e "How many chose to view" (% viewed vs swiped away) são as métricas do topo de funil de Shorts. YouTube não publica benchmark "bom"; comparar com o próprio canal. | [Help 12220281](https://support.google.com/youtube/answer/12220281); [ContentStudio](https://contentstudio.io/blog/youtube-shorts-analytics-guide) | [V] |
| P7 | Satisfação ≠ tempo: pesquisas de satisfação alimentam o sistema; "we don't want to just assume that all time is valuable"; pesos variam por espectador. | Todd Beaupré, Creator Insider (2026-09-01), via [ppc.land](https://ppc.land/subscribers-skip-90-of-uploads-in-their-feed-youtube-director-says/) e [OutlierKit](https://outlierkit.com/resources/youtube-viewer-satisfaction-algorithm-2026/) | [V] |
| P8 | Desde **2025-03-31** view de Short conta no início do play (sem mínimo); a métrica antiga virou **"engaged views"** (Studio, modo avançado), que é a usada para pagamento/YPP. | [TechCrunch](https://techcrunch.com/2025/03/26/youtube-is-changing-how-youtube-shorts-views-are-counted) (2025-03-26) | [V] |
| P9 | Content ID em Shorts: Short **> 60 s** com claim ativo (qualquer política, inclusive manual) é **bloqueado globalmente** (desde 2024-10-15). Música adicionada fora das ferramentas de Shorts recebe claim normal. Biblioteca de Áudio do YouTube não gera claim. | [Help 13053317](https://support.google.com/youtube/answer/13053317); [Help 15424877](https://support.google.com/youtube/answer/15424877); [Help 13486873](https://support.google.com/youtube/answer/13486873?hl=en) | [V] |
| P10 | "Related video" de um Short só aponta para vídeo **do próprio canal** → não dá para linkar o episódio do podcast por esse recurso. | [Help 14075157](https://support.google.com/youtube/answer/14075157?hl=en) | [V] |
| P11 | Collab/Remix de Shorts credita o original com backlink automático (lado a lado com vídeo longo elegível). | [post oficial YouTube Creators](https://www.youtube.com/post/Ugkxs9cwP6PT1zlXxy0vC7wpGeJ-gMTeFOY7) | [V] (se serve para a Reach: [H]) |
| P12 | Instagram: contas que majoritariamente repostam conteúdo não transformado deixam de ser recomendadas a não seguidores; marca d'água, borda, crop e crédito **não** tornam original; agora vale para foto/carrossel também. | [TubeFilter](https://tubefilter.com/2026/04/30/instagram-removes-algorithm-recommendations-repost-content-aggregator) (2026-04-30); [PetaPixel](https://petapixel.com/2026/04/30/new-instagram-policies-target-reposted-content/) (2026-04-30) | [V] |
| P13 | Clipping: Content Rewards paga $0,50–2/1K; canal só de clipes de campanha "fits the aggregator pattern"; contas pequenas têm poucas views (TikTok 1–5K seguidores ≈ 350 views/vídeo em 2025, Socialinsider). 1.820 contas clipper de 6 streamers = 1,68 bi views no YouTube vs 260 mi no TikTok (CreatorDB, 2026-08-26). | [Shopiator](https://shopiator.com/blog/whop-clipping); [zoupyu](https://zoupyu.com/blog/is-clipping-dead-youtube-shorts-originality) (2026-10) | [V] secundário |
| P14 | O que clippers que escalam fazem: corte "standalone" com contexto, re-hook por plataforma, rede de várias contas, iteração por dados. Evidência pública de **caso pós-2026-10-01** com números: **não encontrei**. | [clippingagency.co](https://clippingagency.co/youtube-shorts-clipping-campaign/) (marketing, viés) | [H] |
| P15 | Taxas de "retenção boa" de 70–90 % citadas por terceiros vêm de amostras de 2023 e mudam com a duração; não há número oficial. | [Shortimize](https://www.shortimize.com/blog/youtube-shorts-retention-rate); Help 12220281 | [V] p/ "não há oficial" |

**Folclore descartado / não confirmado:** "postar 5–10 por dia desbloqueia" (negado em P5); "horário ideal" (negado em P5); "hashtags decidem o feed" (negado em P5); "shadowban por canal clipper" com mecanismo visível (o que existe é o rebaixamento silencioso de P3, sem indicador).

---

## 3. Diagnóstico no projeto

### 3.1 O que o pipeline já faz que conta como valor (pela régua de P2/P3)
| Elemento | Onde | Conta como "original"? |
|---|---|---|
| Narrativa montada (cold open → setup → tensão → payoff), reordenando trechos | `clip.json.phases`; C01 com segmentos fora de ordem (`cortes/C01/_fontes/clip.json:6-23,60-80`) **[V]** | Parcial: "edited footage with added storyline" é exemplo permitido (P2), mas é invisível ao espectador se nada na tela "explica o que o criador acrescentou" [H] |
| Pré-voo de compreensão do espectador frio | skill `/clip-preflight`, `app/factories/edit/preflight.py` **[V]** | Indireto: melhora satisfação/retenção, não originalidade |
| Cartões de contexto / title-slam / interlúdios (receitas `*-cards`, `standard-interludes`) | `app/prompts/creator_v3.md:29-32` **[V]** | Parcial: rótulos que repetem a fala ("TAUGHT REAL WORK ETHIC", `C01 clip.json:86-96`) são descrição, não análise — P3 cita "VO descriptions of what's happening" como insuficiente; texto descritivo é análogo [H] |
| Foto do famoso na 1ª menção | `people.py`, `render.py:134-141` com `check_asset` **[V]** | Contexto, não opinião |
| Face tracking, legenda, riser, música, B-roll, speed | receitas | **Não** (P3: técnico/template) |

### 3.2 O que NÃO faz
- **Nenhuma camada de ponto de vista próprio**: não existe campo de opinião/análise do clipper (o `creator_v3` só gera título, gancho, cartões que resumem a fala — `creator_v3.md:6,23-32`) **[V]**. Busca por "original|transform|reused|commentary" em `app/prompts/` = 0 ocorrências **[V]**.
- **Template idêntico em todo clipe**: cada receita fixa layout, fonte, cor, riser e velocidade (`standard/recipe.json:12-58`, `split/recipe.json:12-59`) **[V]**; o projeto padroniza tudo em `split` (AGENTS.md §5) → visualmente todos os clipes do canal iguais = "template-based" de P3 [H].
- **Speed 1,15x nas receitas antigas** (`standard/recipe.json:12`, `split/recipe.json:12`) **[V]** — acelerar está literalmente na lista do que não torna original (P3).
- **Seleção pelos mesmos picos que todo clipper pega**: o swarm usa o heatmap "most replayed" do YouTube como evidência (`app/factories/agents/swarm/agentes/evidence.py:47`) **[V]** → numa campanha com muitos clippers, os momentos escolhidos tendem a ser os mesmos dos concorrentes [H].
- **Sem checagem de direitos para trilha e B-roll da `simple-plus`**: `resolve_extras` (`app/factories/edit/render.py:530-567`) só checa se o arquivo existe; **não** chama `check_asset` (que exige manifesto com licença — `render.py:153-167`), ao contrário de fotos/cartões (`render.py:134,141,187,210,632`) **[V]**. O aviso de direitos de terceiros só existe no `split-video` (`preflight.py:207-209`) **[V]**.

### 3.3 Riscos concretos do C01 `simple-plus` (resolver ANTES de postar)
| Risco | Evidência | Por que importa |
|---|---|---|
| Trilha comercial | `music.file = C:/Users/mathe/Music/Musiques/Top musiques/Important Topic/sweet dreams guitar slowed.mp3` (`C01 clip.json:191-194`) **[V]** | Cover/remix de faixa comercial é fingerprintável [H]; claim em Short > 60 s = bloqueio global (P9); mesmo ≤ 60 s, claim entrega a receita ao detentor e soma no "reused" (trocar música não torna original — P3). TikTok/Reels têm regras próprias [H]. |
| B-roll re-hospedado de Short de terceiro | `broll[].file = .../cejudo-short-pRbVQBbwgu4.mp4`, dois trechos de ~3,8 s (`C01 clip.json:177-190`) **[V]** | É exatamente "re-upload de vídeo de outro criador" (P3), sem licença; risco de Content ID do dono e de reclamação de direitos [H]. Sem gate no código (§3.2). |
| Sem gancho de texto | `simple-plus` com `hook.enabled=false` (`recipe.json:24-25`) **[V]** | Remove o único contexto visual dos 3 s iniciais; pode piorar "chose to view" [H]. |
| Descrição com linha duplicada | "From the full episode of Double Coverage." aparece 2x (`C01 clip.json:38`) **[V]** | Cosmético; sinal de texto gerado em série [H]. |

### 3.4 Métricas: o que se coleta e o que falta
- `campaign-tracking` guarda por publicação só `views`, `earnings`, `seq`, `url`, `datetime`, `obs` (`app/factories/campaign/models.py:29-39`) **[V]**.
- `documentos/tracking.md` do david-benavidez está **vazio** (só front-matter) **[V]**; o do shannon-briggs tem URLs de teste (`C14xyz`, `tiktok.com/test`) e datas futuras (2026-12-10/12) (`shannon-briggs/documentos/tracking.md:28-45`) **[V]** → **não há nenhum dado real de desempenho no projeto**. O diagnóstico abaixo é sem dados até o usuário trazer o Studio.
- Defaults errados para esta campanha: `rpm_defaults` 2,0 e `earnings_min/max` 20/500 (`david-benavidez/documentos/tracking.md:10-17`) vs regra $0,80/1K, mín. $8, máx. $250 (`REGRAS.md:27`) **[V]**; `pasta_base` aponta para `...\campanhas\david-benavidez`, que não é a pasta real **[V]**.
- Falta: shown in feed, chose-to-view %, engaged views, avg % viewed, avg view duration, retenção por segundo (curva), likes/comments/shares/subs por view, fonte de tráfego (% Shorts feed vs canal vs busca), geografia, e os **atributos do clipe** (receita, duração, speed, música e origem, B-roll e direitos, gancho, primeiro frame) para correlacionar.

---

## 4. Ética / compliance — descartado de propósito
| Ideia | Decisão | Por quê |
|---|---|---|
| Espelhar, mudar pitch, acelerar, ruído, crop, re-encode para "fugir" do fingerprint | **Descartar** | É evasão de detecção; o YouTube diz que isso não torna original (P3) e a Reach bane "tentativa de burlar" (`REGRAS.md:30`). |
| Arquivo "diferente" por plataforma só para não casar hash | **Descartar** | Mesma razão. Adaptação nativa por plataforma (margens de UI, texto, duração) é ok se o motivo for o espectador. |
| Apagar e repostar o que não pegou | **Descartar** | "Risk ... gets seen as spam" (P5). Reposts já viram `seq` no tracking — manter só para plataforma nova. |
| Várias contas para multiplicar o mesmo clipe | **Descartar** | Padrão de agregador/rede coordenada; risco de banimento Reach. |
| Narração por voz sintética / imagem gerada | **Proibido** | Regra do projeto (AGENTS.md) e da campanha (`REGRAS.md:7`). |
| Comprar views/engajamento | **Proibido** | `REGRAS.md:26,30`. |
| Comentário próprio com voz **humana** do usuário, opinião/análise real | **Permitido e recomendado** | É o que P2/P3 pedem. Confirmar com a Reach que não viola a campanha (§9). |

---

## 5. Backlog priorizado

Esforço: P (≤ 1 dia), M (2–4 dias), G (> 1 semana). Ordem = impacto esperado ÷ esforço.

| # | Item | O que muda | Onde | Esf. | Evidência esperada | Risco |
|---|---|---|---|---|---|---|
| B1 | **Gate de direitos para trilha e B-roll** | `resolve_extras` chama `check_asset` para `spec.music.file` e `spec.broll[].file`; fora do manifesto ou sem licença = ERRO (com `--ignore-preflight` só por decisão explícita). Pré-voo lista origem/licença. | `app/factories/edit/render.py:530-567`, `preflight.py`, `factories/assets/manifest` | P | C01 bloqueado até trocar trilha/B-roll; zero claims nos próximos uploads | Biblioteca royalty-free pequena no início |
| B2 | **Trilha só da Biblioteca de Áudio do YouTube / licenciada / sem trilha** | Importar faixas com licença no manifesto (`licenca`, `fonte`, `ia_gerado:false`); braço "sem música" é válido. Checar a aba Direitos autorais num upload **não listado** antes de publicar. | `content/assets` → manifesto (via `assets-scan`; não escrever em `content/` legado sem decisão — usar a raiz de assets configurada em `settings/paths.yaml`) | P | Nenhum claim; nenhum bloqueio de Short > 60 s (P9) | Biblioteca do YouTube vale só no YouTube; TikTok/IG pedem a biblioteca deles [H] |
| B3 | **Importar analytics do Studio por clipe** | `campaign-tracking import-studio --csv <export do Studio>`: grava shown_in_feed, chose_to_view_pct, engaged_views, avg_pct_viewed, avg_view_dur, likes, comments, shares, subs, % Shorts feed, top geo. Estende `PlatformPost`. (API de Analytics: se expõe "viewed vs swiped" é [H] — começar pelo CSV/manual.) | `app/factories/campaign/models.py:29-39`, `tracking.py`, `cli.py` | M | Tabela clipe × métricas que responde H1–H5 | Export manual dá trabalho; disciplina de 48 h/7 d |
| B4 | **Atributos do clipe para correlação** | Gravar `_fontes/attributes.json` no render: receita, versão, speed, duração, música (+licença), B-roll (+direitos), hook_features (`scorecard.py:61-85`), tipo do 1º frame, camada editorial sim/não, momento no heatmap (rank). | `render.py`, `scorecard.py` | P | Correlação atributos × chose-to-view sem planilha manual | Poucos clipes = só efeitos grandes aparecem |
| B5 | **Camada "take" (ponto de vista próprio) — principal aposta contra H1** | Novo campo `take` no `creator` (análise/opinião/contexto que **não** está na fala: "Why this matters: ...", comparação, número verificável, pergunta de debate) exibido como cartão próprio do canal (fonte/cor do canal, não da campanha). Pré-voo: AVISO `sem_valor_original` se o clipe não tem nenhum elemento que o espectador reconheça como do clipper; ERRO se o "take" só repete a fala. Fato precisa de fonte (sem inventar). | `app/prompts/creator_v4.md` (nova versão), `swarm/agentes/creator.py`, `preflight.py`, receitas `*-cards` | M | Braço C > braço B em "Shown in feed" e chose-to-view | IA rascunha texto (permitido: é texto, não mídia), mas exige revisão humana; risco de opinião soar negativa sobre o convidado (regra 25 do REGRAS) |
| B6 | **Comentário com voz humana do usuário** | Camada `commentary`: 3–8 s de voz gravada pelo usuário (intro com a tese ou outro com análise), com ducking da fala original. Nunca TTS. | nova camada no `graph.py` + receita lab | G (inclui gravar) | Maior salto esperado na régua P2/P3 ("creator ... visible or explains") [H] | Precisa OK da Reach; exige inglês falado; custo de tempo por clipe |
| B7 | **Speed 1,0 nas receitas usadas como controle e tratamento** | Isolar a variável; acelerar não ajuda originalidade (P3) e pode soar artificial [H]. | `recipes/podcasts/*/recipe.json` campo `speed` | P | Remove confusão nos experimentos | Clipes ficam ~15 % mais longos |
| B8 | **Primeiro frame e 1º segundo (contra H2)** | Pré-voo mede o frame 0: rosto visível + texto de gancho legível + fala começando em < 0,3 s; sem tela preta/zoom de abertura. `simple-plus`: religar hook ou cartão de contexto nos 0–2,5 s. | `preflight.py`, `scorecard.py`, `simple-plus/recipe.json:24` | P | Chose-to-view sobe | Gancho que promete mais do que entrega derruba satisfação (P7) |
| B9 | **Corrigir SEO determinístico** | (a) `_TAGS_PAD = ("shorts","clips","gaming","stream","highlights")` empurra **"gaming"/"stream"** em clipe de boxe (`app/factories/edit/seo.py:24,81-86`) **[V]** → padding por nicho da campanha; (b) deduplicar linhas na descrição (C01 repete "From the full episode"); (c) `_question` tem 4 perguntas fixas genéricas (`seo.py:94`) → rodízio vira texto repetitivo entre clipes. | `seo.py`, `postpack.py` | P | Metadados coerentes com o nicho | Impacto provavelmente pequeno (P5) |
| B10 | **Seleção fora do pico óbvio (contra H3)** | No swarm, penalizar candidato que está no top-N do heatmap quando a campanha tem muitos clippers; preferir momentos com "setup" próprio que exigem a montagem do projeto. Registrar o rank no B4. | `swarm/agentes/evidence.py:47`, `retention.py`, `moment_finder_v4` | M | Menos colisão com outros clippers | Pode reduzir o "potencial" bruto do momento |
| B11 | **Variação entre clipes publicados (anti-template)** | `clippia` avisa se os últimos N clipes postados no mesmo canal têm mesma receita + mesma estrutura de abertura; sugerir alternar layout/abertura. | `campaign-tracking` + pré-voo | M | Canal não parece produção em série (P1/P3) [H] | Variar sem motivo editorial vira só "template-swap", que também não conta (P3) |
| B12 | **Canal com nicho único** | Não misturar boxe/podcast (double-coverage) com finanças e vape no mesmo canal; um canal por nicho. | operação (sem código) | P | Audiência-semente coerente (H4) [H] | Precisa de canais separados aprovados na Reach |
| B13 | **Cadência e não-repost** | 1–2 Shorts/dia por canal, espaçados; nunca apagar/repostar; registrar horário. | operação + `campaign-tracking ics` | P | Remove ruído e risco de spam (P5) | — |
| B14 | **B-roll próprio ou licenciado** | Motion/cartões feitos no projeto (HyperFrames, não-IA), fotos do manifesto com licença, ou nenhum. B-roll de Short de terceiro só com licença escrita. | `motion` factory, manifesto | M | Sem re-upload de terceiros dentro do clipe | Menos "wow" visual |
| B15 | **Adaptação nativa por plataforma** | Margens seguras por plataforma, texto de post nativo (já existe por plataforma em `post.py:78-101`), duração alvo por plataforma. Mesma mídia é aceitável; nunca arquivo com marca d'água de outra plataforma (P12). | `post.py`, receita | P/M | IG/TikTok sem penalidade de repost [H] | — |
| B16 | **Duração / loop** | Só testar depois de H1–H3: 25–35 s vs 45–60 s. | `cut_rules` | P | — | Oficial diz que não há duração ideal (P5) |

**Corrigir junto (higiene):** defaults do `tracking.md` (RPM 0,80; mín. 8; máx. 250; `pasta_base` real) — `david-benavidez/documentos/tracking.md:7-17` (arquivo gerado pelo sistema; corrigir pelo comando/código, não à mão).

---

## 6. Por que 80 % de retenção pode não escalar (mapa causal)

```
lote de exploração (pequeno)
  ├─ [antes] classificação do canal: original vs agregador  → define tamanho/qualidade do lote (P3)   ← H1
  ├─ shown in feed → chose to view (vs swiped)              → 1º frame/1º segundo                       ← H2
  ├─ entre quem ficou: % assistido, loop, satisfação         → aqui estão os 80 %                        ← já bom
  ├─ engajamento (like/comment/share/subs por view)         → sem dado no projeto                       ← medir
  └─ audiência-semente (nicho/geo do canal)                 → H4/H5
expansão por cohort ou "taper off" (P5)
```
80 % de retenção com ~1.000 views é consistente com: lote pequeno + chose-to-view baixo, ou lote pequeno por rebaixamento do canal. Só o Studio separa as duas (§7, E0).

---

## 7. Plano de experimentos (2 semanas)

Premissas: poucos clipes (≈ 3–4 por semana por braço); mesmo canal; mesma campanha (boxe); 1 variável por vez; **nunca** postar o mesmo momento duas vezes (spam, P5) — os braços usam momentos diferentes, alternados por dia. Com n ≈ 4–6 por braço só efeitos grandes (≥ 2x) são detectáveis; decisão por mediana, não média.

Métrica primária: **"Shown in feed" em 72 h** (proxy do tamanho da distribuição). Secundárias: chose-to-view %, engaged views 7 d, % tráfego Shorts feed, avg % viewed, shares/1K.

| Exp. | Hipótese | Variável (única) | Braços | Amostra | Critério de decisão |
|---|---|---|---|---|---|
| **E0** (dia 1, custo zero) | Separar H1 de H2/H5 | — | Ler no Studio os clipes travados (avançado: shown in feed, chose to view, engaged views, fonte de tráfego, geografia) | todos os já postados | Se chose-to-view ≥ ~70 % e shown in feed baixo → H1/H4 (rebaixamento/semente). Se chose-to-view baixo → H2. Se geo < 50 % anglófono → H5 (e problema de regra da Reach). |
| **E1** (semana 1) | `simple-plus` (estética nova) supera receita antiga | receita: `standard`/`split` antiga (controle, **speed 1,0**) vs `simple-plus` (tratamento) **com trilha licenciada ou sem trilha e sem B-roll de terceiros** (B1/B2/B14 resolvidos) e com gancho religado (B8) | A = antiga, B = simple-plus | 3–4 clipes por braço, alternando dia a dia | B adota se mediana de shown-in-feed ≥ 2x A **ou** chose-to-view +5 p.p. sem perder retenção. Se não, estética não é o gargalo (reforça H1). |
| **E2** (semana 2) | Valor original destrava distribuição (H1) | presença da camada "take" (B5; ou B6 se a Reach aprovar voz) | B = simple-plus, C = simple-plus + take | 3–4 por braço | C adota se mediana de shown-in-feed ≥ 2x B. Re-avaliação do canal pode demorar (P3: "sem prazo") → manter C por mais 2 semanas antes de concluir "não funciona". |
| **E3** (paralelo, opcional) | Colisão com outros clippers (H3) | rank do momento no heatmap | top-3 vs fora do top-10, mesma receita | 2–3 por braço | Só sinal direcional; confirmar em mais ciclos. |
| **E4** (se E0 apontar H4) | Canal/nicho | canal dedicado só a boxe/podcast vs atual | mesma receita C | 4–6 clipes no canal novo | Canal novo ≥ 2x em shown-in-feed na 2ª semana. Só com OK da Reach para registrar canal novo. |

Música (H8) não entra como braço: é risco, não hipótese — resolve-se por B1/B2 antes de E1.

Registro: cada post em `campaign-tracking add` + export do Studio em 72 h e 7 d (B3 quando existir; até lá, planilha com as colunas de §3.4).

---

## 8. Riscos e o que este PRD não sabe
- Não há **nenhum dado real** de desempenho no projeto (§3.4). Toda a priorização entre H1–H5 pode mudar após E0.
- O texto oficial de 2026-10-01 não abriu no fetch; as citações vêm de cobertura secundária (ppc.land, SEJ) que reproduz frases literais. Re-ler o post oficial antes de decisões caras.
- A re-avaliação do canal não tem prazo publicado (P3): um canal rebaixado pode não reagir em 2 semanas mesmo com o tratamento certo.
- A Reach pode ter regras não escritas sobre narração própria e cartões de opinião; confirmar antes de B6.
- Clipping autorizado como categoria não é tratado pelo YouTube (P3); a permissão não protege (P2).

---

## 9. Perguntas ao usuário
1. **Quais clipes travaram?** Ids `C##`, receita, plataforma, link e data de cada um (para E0 e para ligar ao `clip.json`).
2. No Studio (modo avançado) desses clipes: **Shown in feed**, **How many chose to view (%)**, **engaged views**, **average % viewed**, **fonte de tráfego (% Shorts feed)**, **geografia (top 3 países)**. Print ou CSV serve.
3. O canal do YouTube é novo? Quantos Shorts já tem, desde quando, e tem vídeos de **outras campanhas** (shannon-briggs, financial-audit, puffco) no mesmo canal?
4. Quantos clipes por semana você consegue postar por canal, e em quais plataformas o mesmo clipe sai?
5. Algum clipe já levou claim/aviso de direitos autorais (aba Conteúdo → Restrições)? Algum foi > 60 s?
6. O desempenho em TikTok/Reels dos mesmos clipes também trava em ~1.000, ou só no YouTube? (Se só no YouTube, H1/P3 ganha peso.)
7. Você aceita gravar 3–8 s de **voz própria** em inglês com opinião (B6)? Quer que eu redija a pergunta à Reach sobre narração e cartões de opinião?
8. A trilha "Sweet Dreams slowed" e o Short do Cejudo têm alguma licença? Se não, confirma trocar antes de postar o C01?
