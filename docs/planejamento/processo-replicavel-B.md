# Processo replicável de clipe com estilo próprio: lente B (tentar quebrar antes de existir)

Data: 2026-11-30. Autor: revisor cético (subagente, só leitura). Pergunta: "se a gente fosse quebrar isso em um processo replicável, cadeia de pensamento, como seria?", com "isso" sendo o clipe de podcast com estilo animado próprio (colagem em meio-tom, filme em código, animação 2D) feito com HyperFrames, take-one, gbro-collage-broll, lemo-opuscar e claude-animation. A lente A desenha a cadeia; este documento procura onde ela quebra.

Marcação: **[leu]** = está escrito num arquivo do projeto ou da skill (cito); **[mediu]** = número medido no projeto; **[hipótese]** = estimativa minha, sem medição.

Métodos aplicados (`elicitacao`): Red Team vs Blue Team, Pre-mortem (Hindsight), Stakeholder Round Table, Identify Risks e Challenge from Critical Perspective (YAGNI), este último usado também na pergunta nova sobre módulos e camadas.

## Sumário executivo
1. **Os dois maiores riscos não são de edição.** (a) Regra 11 ("vídeo gerado por IA") com punição de **banimento permanente de todas as campanhas Reach**: ninguém perguntou à Reach se animação ou colagem feita em código conta como IA. (b) O teto de ~600 views em 4 posts provavelmente é de **conta, audiência (regra 4: ≥50% de países de língua inglesa nativa) e volume**, não de estilo. Os dois precisam de resposta antes de construir (seção 6).
2. **Skills:** só o **HyperFrames** vira motor, como overlay transparente e offline. **gbro** e **take-one**, nas rotas com imagem ou vídeo, violam a regra 11 e saem; deles ficam o formato de metáfora e as lições. **take-one** custa 0,4–0,7 M tokens por filme de 30 s. **lemo-opuscar** é só catálogo (há meio-tom sem IA; docs são CC BY-NC). **claude-animation** fica fora ("Not for talking-head video editing"). Seção 2.
3. **Versão mínima (4 estágios):** template único (uma vez) → beats por regra ou LLM curto → render HF offline + composição na receita → portões + 1 olhada humana → postar e registrar. **0–10 k tokens e ~4 min de CPU por clipe.** Seção 3.
4. **Básico → avançado:** o avançado multiplica o render por ~3–6x, os portões humanos por 2–4x e os vetores de violação de regra por ~3. **Ordem de retorno por esforço: SFX + punch-in (ffmpeg) → formas e ênfase em ASS → motion em HF → B-roll de colagem → animação completa (não).** O avançado entra **dentro** do grafo da receita, abaixo da legenda e da marca d'água e antes do loudnorm, nunca como pós-processo. Seção 8.
5. **Modularidade:** **um** ponto de extensão (`overlay/1`) com núcleo fixo; o resto só generaliza quando um gatilho concreto disparar. Seção 7.
6. **Teste:** retenção ("viewed vs swiped") como métrica, ~16 clipes por braço, e o mais barato ganha o empate. n=1 não prova nada. Seção 4.

Índice: 0 Linha de base · 1 Pré-mortem · 2 Veredito por skill · 3 Versão mínima · 4 Portões e A/B · 5 Checklist · 6 Decisões do usuário · 7 Módulos e camadas · 8 Salto básico → avançado

---

## 0. Linha de base (o que o processo precisa superar)

- Melhor resultado até hoje: **607 views** (C01 standard) e **574** (C03). Um post teve 2 views e o A/B do C01 em split teve 0 **[leu: publicados.csv]**. Meta da campanha: **10.000** (regra 8). Nenhum clipe chegou a 7% da meta.
- O único A/B feito está **confundido**: o C01 split mudou layout E título ao mesmo tempo **[leu: publicados.csv]**.
- Custos já medidos: overlay HyperFrames 1080x1920 de 31,7 s levou **2m18s (4,4x tempo real)**; `split-video-a` leva cerca de 36 s; `split-cards` 54 s; `standard-cards` 21 s **[mediu, ARCHITECTURE.md]**.
- O pipeline já tem núcleo determinístico: contratos JSON, receitas como dado, pré-voo que bloqueia, `clip-score`, manifesto de assets com `ia_gerado`/`contem_logo`/licença **[leu: ARCHITECTURE.md]**.
- **Conclusão da linha de base:** com n=4 posts não há dado nenhum que diga que estilo visual move views. Qualquer processo de "estilo" é uma aposta, e precisa ser barato o bastante para ser testado ~30 vezes, e não caro o bastante para ser feito 3 vezes.

---

## 1. PRÉ-MORTEM: "é março de 2027 e o processo de estilo falhou. Por quê?"

Ordenado por probabilidade x impacto (P e I de 1 a 5). As evidências vêm das fontes citadas; P e I são julgamento meu.

| # | Causa da falha | P | I | PxI | Evidência / raciocínio |
|---|---|---|---|---|---|
| 1 | **O gargalo nunca foi estilo, foi distribuição ou conta.** O estilo foi feito e as views ficaram em cerca de 600. A regra 4 exige que ≥50% da audiência da conta seja de EUA/CA/UK/AU/NZ, e a regra 5 exige conta no nicho. Se a conta não cumpre isso, o clipe nem é aprovado. | 4 | 5 | 20 | [leu: REGRAS.md 4–5]. Clipes com edições diferentes pararam no mesmo patamar de ~600 [leu: publicados.csv; elicitacao-fluxo-video R1]. A origem da audiência da conta é [hipótese]: não há dado no projeto. |
| 2 | **O aprovador da Reach classificou o clipe estilizado como "vídeo gerado por IA"** (regra 11), e a punição é **"uma infração e você sai" de TODAS as campanhas Reach, de forma permanente**. | 3 | 5 (catastrófico) | 15 | [leu: REGRAS.md 11 e "Regras finais"]. gbro gera a imagem por IA e o vídeo pelo Gemini; take-one oferece "real-looking pictures"/"moving shots from a video model"; 3 estilos da lemo exigem gerador de imagem. **Mesmo a animação desenhada em código por um LLM pode ser lida por um humano apressado como "AI video".** Ninguém perguntou à Reach. |
| 3 | **Acabaram os créditos.** O processo foi desenhado em cima de fluxos "diretor de filme", que custam 0,4–0,7 M tokens por filme de 30 s, e morreu no clipe 2. | 4 | 4 | 16 | [leu: take-one SKILL.md] "one session making a 30 s film is roughly 0.4 to 0.7 million tokens and one to two hours". O usuário está com créditos quase no fim [leu: pedido]. |
| 4 | **Volume caiu.** Os portões humanos (3 no gbro, preview do Studio no HyperFrames, estágios no take-one) e o render a 4,4x levaram a 1 clipe por dia em vez de 4 ou 5. Volume de posts também é alavanca. | 4 | 3 | 12 | [leu: gbro "强制三阶段审批"; hyperframes "Render when the person approves the Studio preview"]; [mediu: 4,4x]; [leu: elicitacao-fluxo-video pre-mortem 4 "Gastamos a semana no HyperFrames"]. |
| 5 | **O estilo derrubou a retenção.** A animação ocupou os 3 s iniciais e o rosto, e o espectador não viu "momento real de podcast". O gancho virou decoração e o espectador rolou o dedo. | 3 | 4 | 12 | [hipótese]. Sinal a favor: o melhor clipe (607) é o mais "cru" (standard, título neutro) [leu]. take-one: "Nice is not enough... none stopped the scroll" [leu]. |
| 6 | **Medimos errado e concluímos com n=1.** Um clipe estilizado fez 900 views, "o estilo funciona", e o processo inteiro foi adaptado a isso. Ou o contrário. Views em idades diferentes, variável confundida (de novo). | 4 | 3 | 12 | Já aconteceu no C01 [leu: publicados.csv]. A variância de views é enorme (2 a 607 no mesmo podcast) [leu]. |
| 7 | **Logo ou marca d'água violados pelo estilo.** O overlay cobriu a marca d'água (regra 3), ou a colagem usou foto real com logo (calção Everlast, faixa de patrocinador, placa de TV HBO) (regra 12). O clipe não é pago. | 3 | 4 | 12 | [leu: REGRAS 3/12; C22: "planos de TV com selo HBO e Budweiser só passam recortando acima das cinturas"]. Hoje o gate de logo só conhece `cameras.json` e `split_videos.logo_boxes`, não os elementos de um overlay. |
| 8 | **Imagem negativa ou likeness.** A caricatura em cartoon ou colagem "cômica" de Briggs/Tyson/Foreman pareceu deboche (regra 9), ou um uso de rosto real em animação gerou reclamação. | 3 | 4 | 12 | [leu: REGRAS 9; clip-preflight pergunta 6]. claude-animation tem rigs `bean`/`chibi` para "people" [leu]: desenhar o convidado como boneco é exatamente esse risco. |
| 9 | **As skills de terceiros mudaram por baixo.** `setup.sh` da lemo "clones or updates the library"; o take-one tem 46 KB e evolui; a CLI do HyperFrames tem plugin próprio. Três meses depois o template não renderiza mais e ninguém lembra por quê. | 4 | 3 | 12 | [leu: lemo SKILL.md passo 1 "clones or updates"]. O projeto não tem git [leu: ARCHITECTURE princípio 5]. |
| 10 | **Dessincronia legenda/áudio/overlay.** O overlay foi montado na linha pré-aceleração (as receitas rodam a `speed: 1.15`) ou num fps diferente (lemo e gbro em 24 fps, HF em 30, `split-video` trabalhando a 60). As legendas escorregam e a montagem trava. | 3 | 3 | 9 | [leu: recipe.json `"speed": 1.15`; gbro "24fps, 720×1280"; lemo `--fps 24`; ARCHITECTURE split-video `work_fps` 60]. O `hf-teste` já precisou dividir por `tl.speed` à mão [leu: build_overlay.py]. |
| 11 | **Direitos.** A colagem em meio-tom foi feita com foto de agência (Getty/AP) baixada da web, o que gera Content ID ou derrubada; samples CC BY da lemo saíram sem crédito; texto de STYLE.md da lemo foi copiado para dentro do app. | 3 | 3 | 9 | [leu: lemo LICENSE: docs CC BY-NC 4.0; a permissão extra cobre "make your own films", não "a product or service run for commercial advantage"]. O manifesto bloqueia licença desconhecida [leu], mas só se o asset passar por ele. |
| 12 | **Dívida de motores.** São 5 motores de render (ffmpeg/ASS, HyperFrames/Chrome, lemo/Chrome, node-canvas, Gemini) e cada um tem seu fps, tamanho padrão e jeito de quebrar. Ninguém mantém. | 3 | 3 | 9 | [leu: cada SKILL.md tem render próprio; lemo padrão 1920x1080; claude-animation exemplos em 16:9]. |
| 13 | **Máquina travou.** Chrome sem tela com 3 workers, mais ffmpeg, em 16 GB e 4 núcleos, rodando em paralelo com outro render. | 2 | 3 | 6 | [leu: ARCHITECTURE princípio 7 "nunca competem entre si"; lemo `--workers 3`]. |
| 14 | **Instalações sem OK.** `setup.sh deps` da lemo (~350 MB, com navegador headless) e `npm install` do claude-animation violam "instalar só com OK do usuário". | 2 | 2 | 4 | [leu: AGENTS.md; lemo TECHNIQUE.md "~350 MB"]. |
| 15 | **Superengenharia modular.** Construímos camadas, registry de plugins e um adaptador para cada uma das 5 skills, e só 1 estilo foi usado. O tempo de construção comeu o tempo de postar. | 3 | 3 | 9 | [hipótese]; ver seção 7. |

**O "se ao menos..." (Hindsight):** *se ao menos tivéssemos mandado um ticket à Reach perguntando se animação feita em código conta como IA, conferido a origem da audiência da conta e testado UM estilo barato em 20 posts antes de construir qualquer coisa genérica.*

### Red Team vs Blue Team (sobre a proposta "processo de estilo com as 5 skills")
| Red (ataque) | Blue (defesa/correção) |
|---|---|
| R1. As 5 skills são feitas para outro produto: filmes de marca, histórias infantis, B-roll de tese. Clipe de podcast é **fala real com rosto real**; o estilo é acessório. | B1. Aceito. O estilo entra como **camada de overlay** sobre a receita que já existe (split/cards), nunca como filme. |
| R2. Duas das cinco (gbro, take-one nas rotas pagas) violam a regra 11 na rota padrão. | B2. Proibir no processo qualquer passo com rede durante o render. O contrato do HyperFrames já proíbe "network fetches" [leu], então o render offline vira prova de não-IA. |
| R3. Escolher entre 99 estilos por clipe é decisão cara e não testável. | B3. **Um estilo** fixo por ciclo de teste. A escolha é feita uma vez pelo usuário. |
| R4. 4,4x tempo real a cada iteração mata a revisão. | B4. Revisar em contact sheet de stills (`snapshot`) antes do render inteiro; render completo só uma vez. |
| R5. LLM gerando um "beat sheet" criativo por clipe é caro e não determinístico. | B5. Lista fechada de 4–6 "metáforas-modelo" com slots; o LLM só escolhe o id e a frase (`say`), ou as regras escolhem sozinhas. |

### Stakeholder Round Table
- **Dono/clipper:** quer clipes que pareçam de canal grande e passem de 10k. Aceita o estilo se ele não reduzir o volume. Conflito: gosta de estética, mas a evidência dele mesmo (607 com o mais cru) aponta para conteúdo e gancho.
- **Espectador de Shorts (mudo, 3 s, celular):** precisa entender quem fala e por que importa. Estilo que tapa rosto ou legenda o faz rolar. Ganha com: legenda legível, nome na tela, um visual que **explica** a frase (ex.: "10 guys" → 10 recortes em meio-tom se empilhando).
- **Compliance da campanha:** quer marca d'água visível, nenhum logo alheio, nada de IA, nada negativo. Qualquer pixel cuja origem não esteja no manifesto é risco. Ele veta gbro e as rotas pagas do take-one, e desconfia de cartoon de pessoa real.
- **Operador com créditos curtos:** quer ≤10 k tokens por clipe, nenhum agente "diretor", nenhum revisor novo por clipe e nenhum fluxo que faça perguntas abertas.
- **Engenheiro:** quer um motor de estilo só (HyperFrames já testado), um contrato de entrada (linha final, zonas proibidas) e um de saída (overlay com alfa + manifesto). Recusa portar 5 sistemas.
- **Síntese:** os cinco concordam com *uma camada de overlay em HyperFrames, alimentada por dado, com assets do manifesto, render offline, um estilo só e teste A/B honesto*. O dono é o único a favor de mais estilos, e só até ver o custo.

---

## 2. Veredito por skill

| Skill | Veredito | Evidência (SKILL.md) | Custo real |
|---|---|---|---|
| **HyperFrames** | **USAR**, como o **único** motor de estilo, só para overlay transparente | "renders HTML to video by seeking a paused timeline frame by frame, so every render is identical"; contrato: "No `Date.now()`, unseeded `Math.random()`, network fetches" (determinismo, e o offline serve de prova de não-IA); "Show real things from their source... draw only what has none"; registry com ~450 blocos prontos (legenda, kinetic type, transições) evita escrever efeito à mão. **Cortar:** o `events`/`usage` ("I'll send HyperFrames a usage note") = telemetria, desligar; `media-use`/HeyGen (avatar, voz, vídeo gerado = regra 11); o "references/story.md: three storylines" para filmes >15 s (tokens); o portão "render when the person approves the Studio preview" por clipe; "a new video is 1920×1080 at 30 fps" (forçar 1080x1920 e fps da receita). | CPU: **4,4x tempo real [mediu]**, ≈2m15s para 30 s. Tokens: template uma vez, cerca de 100–300 k **[hipótese]**; por clipe ~0 se o HTML for gerado por script (como `labs/hf-teste/build_overlay.py` já faz [leu]). Dinheiro: 0. Aprovação: 1 olhada na contact sheet. |
| **take-one** | **DESCARTAR como processo; usar só as lições** | É para "launch and product videos, explainers, music videos, brand and story films" com "brand audit" obrigatório ("No build starts without it"). Custo declarado: "0.4 to 0.7 million tokens and one to two hours" por 30 s. As rotas 1 e 2 são "a video model such as Seedance or Kling" e "real-looking pictures... by an image model" = regra 11. **Aproveitar (texto, zero custo):** "A muted viewer must be able to follow"; "Never cover the main character's face"; "A vertical version is a recompose, not a crop"; "Score it against the reference"; "Cost: always stop and ask"; "Claims must be true". | 0,4–0,7 M tokens por clipe **[leu]**, o que é inviável com os créditos atuais. 12 "jobs" com uma linha cada. Revisor novo por corte = mais tokens. |
| **gbro-collage-broll** | **DESCARTAR a geração; usar só o formato do Gate 1, a regra de cor e a QA** | Gate 2: "用 Codex `imagegen` 生成最终静帧" (imagem por IA); Gate 3: "默认调用 gemini-omni-flash-preview" (vídeo por IA), "视频生成按量计费" (pago). **Viola a regra 11 de frente: risco de banimento permanente.** Também: "在 Codex 环境运行", setup para macOS/zsh, "无... 水印" (o B-roll não pode levar a marca d'água, e o nosso clipe tem que levar). A própria skill diz: "需要精确控制图层...改用分层动画工具（如 HyperFrames）". **Aproveitar:** o formato do隐喻 (核心意思 / 情绪 / 一句话视觉命题 / 3–6 个关键物件 / 底色与点色 / 组装顺序), a gramática "assemble-from-empty, 而不是轻微漂移", "一句话只表达一个清晰隐喻", a tabela de cor por emoção e a QA (假字/logo/3–6 大组). O meio-tom vem de **foto real licenciada** (PD/CC0 do `assets-fetch`) com filtro de pontos feito em código, que não é IA generativa. | Como está: 2 portões humanos + imagem por IA + vídeo pago por clipe. Como "parte": ~0 tokens extras (o formato vira campos do `style_beats/1`). |
| **lemo-opuscar** | **USAR SÓ COMO CATÁLOGO DE REFERÊNCIA** (ler 1–2 STYLE.md, portar a técnica para o template HF uma vez) | Fluxo completo = "the one round of questions, the treatment, production and delivery" (diretor de filme, caro). `setup.sh` "clones or updates the library" (versão não fixada) e `deps` instala "npm packages, headless browser, Python .venv... ~350 MB" (precisa de OK). Render próprio: `node core/render/video.mjs --fps 24`, padrão 1920×1080, o que seria um 3º motor. Dos 101 estilos, **só 3 pedem gerador de imagem (✦)** [mediu: grep de `image-generation` em style.json]; `halftone-dossier` e `vintage-collage` não pedem, e são os candidatos para a "colagem em meio-tom". Licença: "Films you make with the library are yours, commercial films included" (ok), mas os **docs são CC BY-NC 4.0**, e a permissão extra cobre adaptar "to make your own films", não colocá-los "into a product or service run for commercial advantage" [leu: LICENSE]. Então: escrever nossa spec com nossas palavras, sem colar STYLE.md dentro de `app/`. Evitar os estilos ✦ e as faixas de voz TTS (excluídas da licença). | Tokens: ler 1 STYLE.md + demo ≈ 20–50 k, uma vez **[hipótese]**. CPU: 0 por clipe (não roda). Instalação: nenhuma, se só lermos o que já está em `labs/skills-src/lemo-opuscar`. |
| **claude-animation** | **DESCARTAR por agora** (talvez reaproveitar `fx.mjs` como ideia: hit-stop, shake, burst) | O escopo é "storybook / textured-editorial illustration... glossy insect characters, nest cross-sections" e "**Not for... talking-head video editing**" [leu]. Regra 8: "Show the world, not a slide... The camera moves through it" = mundo inteiro desenhado por clipe = muitos tokens. Rigs `bean`/`chibi` para pessoas = risco de likeness e regra 9. Depende de `@napi-rs/canvas` (npm install, precisa de OK) e de outro motor. A favor: render rápido, "renders in ~27 s" para 32 s **[leu, não medido aqui]**. Gatilho para reabrir: um estilo de animação 2D ganhar A/B **e** o HF não conseguir fazê-lo. | Tokens por filme: alto **[hipótese]**, com beat sheet + film.mjs + passes de `sheet`/`strip`. CPU: baixo. Aprovação: várias rodadas de "look at pixels". |

---

## 3. VERSÃO MÍNIMA replicável (4 estágios sobre o pipeline que já existe)

Premissa: momento, `clip.json`, receita, pré-voo, `clip-score` e marca d'água **já existem** e não mudam. O estilo entra como **uma** camada.

| # | Estágio | Quem faz | Entrada → saída | Tokens/clipe | Máquina/clipe |
|---|---|---|---|---|---|
| 0 | *(uma vez, fora do clipe)* **Template de estilo** | Claude + usuário aprova 1 contact sheet | 1 template HF `overlay/1` (ex.: "meio-tom editorial": campo de cor chapado, recortes em meio-tom de foto licenciada, montagem "assemble-from-empty", legenda atual mantida) + lista fechada de 4–6 **metáforas-modelo** com slots (`pessoa_entra`, `numero_empilha` "10 guys", `citacao_cartao`, `antes_depois`, `contador`) | 100–300 k, **uma vez** [hipótese] | — |
| 1 | **Beat sheet** | Regras (padrão) ou LLM curto | `preflight.md` → `style_beats/1` (≤3 beats: `say`, `modelo`, `asset_query`, `cor`), validado por código: `say` existe no trecho tocado, modelo está na lista, asset liberado no manifesto | **0** com regras (famoso nomeado → `pessoa_entra`; número → `numero_empilha`; citação → `citacao_cartao`); **≤8 k** se o LLM escolher [hipótese: preflight.md ~2–3 k + prompt + saída] | ms |
| 2 | **Render do overlay + composição** | Código | `style_beats` + linha **final** (pós `speed`) + zonas proibidas → `overlay.webm` com alfa (HF, offline) → receita existente compõe (ffmpeg) → `<receita>-estilo.mp4` + `overlay.manifest.json` (assets, licenças, `ia_gerado:false`, sha do template) | 0 | ≈2m15s (HF, 4,4x de 30 s) [mediu] + 30–60 s de composição [mediu, receitas] + `clip-score` (s). **≈3–4 min** |
| 3 | **Portões + 1 olhada humana** | Código + usuário | portões da seção 4 → contact sheet 5x1 → usuário: PASSA/AJUSTA | 0 (ou ≤2 k para ler o relatório) | s |
| 4 | **Postar e registrar** | Usuário + código | `publicados.csv` com estilo, variável testada e retenção | 0 | — |

**Total por clipe:** 0–10 k tokens, ~4 min de CPU, 1 aprovação humana de ~1 min. Compare com o take-one: 400–700 k tokens e 1–2 h **[leu]**.

### Cortado (YAGNI) e por quê
- **12 jobs do take-one, revisor novo por clipe e social copywriter:** o pré-voo, o `clip-score` e o `.md` do post já fazem isso de forma determinística. O revisor novo custa tokens a cada clipe.
- **Os 3 portões do gbro e toda a geração por IA:** regra 11.
- **Escolher entre 99 estilos por clipe:** não dá para testar. Um estilo por ciclo.
- **Música composta e trilha sintetizada:** o áudio do podcast manda e a regra pede o conteúdo do podcast. SFX, se houver, vem de `assets/sons` (manifesto).
- **Storyboard desenhado por clipe:** o `preflight.md` já é o storyboard [leu: fluxo-edicao-assistida]. A contact sheet do overlay substitui as miniaturas.
- **Studio/desktop app do HyperFrames no loop por clipe:** é um portão humano a mais. Fica opcional para mexer no template.
- **lemo e claude-animation como motores:** são motores a mais. Ficam só como referência.
- **Recorte de fundo (cutout) por modelo de segmentação:** é IA analítica, não generativa, mas o aprovador pode não ver a diferença. Na versão mínima, os recortes são **retângulos ou polígonos fixos** em meio-tom, sem máscara de IA, até o usuário decidir (seção 6).

---

## 4. PORTÕES DE QUALIDADE medíveis e como testar se um estilo ajuda

### 4.1 Antes do render (código, ERRO bloqueia)
| Portão | Regra | Por quê |
|---|---|---|
| `estilo_rede` | o render do overlay roda sem rede: nenhum `http(s)` em `index.html`/assets, e o `check --json` do HF passa | regra 11 (prova de não-IA) e contrato HF 4 |
| `estilo_asset_liberado` | todo arquivo usado pelo overlay está no `manifesto.json` com licença ≠ desconhecida, `ia_gerado:false`, `contem_logo:false`, `sensivel:false` | regras 11/12, direitos |
| `estilo_zona_proibida` | nenhum elemento opaco intersecta a caixa da marca d'água, a caixa da legenda nem a caixa de rosto do plano (amostrar a cada 0,5 s no plano de render) | regra 3 e take-one "Never cover the main character's face" |
| `estilo_say` | todo beat aponta para uma frase que **toca** no corte | já é regra do `split_cards/1` [leu] |
| `estilo_pessoa_real` | beat com pessoa real só aceita **foto real** (nada de desenho, cartoon ou boneco) e o tom do modelo-metáfora ≠ "deboche" | regra 9, likeness |
| `estilo_texto` | todo texto do overlay passa pelo `compliance.py` (`menciona_ia`, `marca_no_texto`, `japones`) | regras 12/13 |

### 4.2 Depois do render, antes de postar (código + humano)
| Medida | Meta | Como medir |
|---|---|---|
| Duração do overlay = duração do clipe | ±1 quadro | ffprobe nos dois |
| Deriva legenda/áudio | ≤40 ms em todos os eventos | comparar `data-start` dos grupos com as palavras alinhadas na linha **final** (÷ speed) |
| 1ª palavra | ≤0,3 s (ERRO existente) | `clip-score` |
| Rosto/podcast visível nos 3 s iniciais | ≥70% da área do vídeo de cima sem overlay opaco em 0–3 s | plano de render |
| Maior intervalo visual | ≤4,5 s (aviso) | `clip-score` |
| LUFS / pico | -14 ±1 / ≤-1 dBTP | `clip-score` |
| Marca d'água legível | presente em todos os quadros da contact sheet | olhada humana + crop da caixa |
| Humano | PASSA na contact sheet 5x1 + resposta às 7 perguntas do `/clip-preflight` | — |

### 4.3 Como testar se o estilo ajuda (sem mentir para si mesmo)
- **Variável única:** a mesma receita base, o mesmo tipo de título, o mesmo horário-faixa. Só muda `estilo: nenhum | meio-tom`. **Nunca** repostar o mesmo clipe nas duas versões na mesma conta: o C01 split teve 0 views, provavelmente porque a plataforma trata repost como duplicata [leu: publicados.csv; causa = hipótese].
- **Desenho:** clipes diferentes, alternados A/B/A/B (ou sorteio de moeda registrado **antes** de postar), para não escolher o estilo só nos momentos melhores.
- **Métrica principal: retenção, não views.** "Viewed vs swiped away" e a duração média em % no YouTube Studio. Cada vídeo dá centenas de espectadores, então a medida por vídeo é bem menos ruidosa que views, que dependem de 1 empurrão do algoritmo. Views D+7 ficam como secundária.
- **Tamanho realista [hipótese, conta grosseira]:** para detectar ~10 pontos percentuais de diferença na taxa "viewed" com desvio entre clipes de ~10 pp, são precisos **~16 clipes por braço** (≈32 posts). Para detectar +50% em views, com a variância observada (2 a 607), seriam **~100 por braço**: fora de alcance. Logo, decidir por retenção.
- **Regra de parada:** depois de 8 por braço, se o estilo não estiver ≥5 pp à frente em retenção, **o mais barato ganha o empate** (sem estilo). n=1, n=2 ou n=4 não provam nada, e um clipe com 900 views não é sinal.
- **Pré-teste barato (antes de postar):** julgamento cego do usuário sobre os MP4 A e B [leu: ARCHITECTURE "teste cego sobre o MP4"]. Isso mede gosto, não retenção. Serve só para vetar estilo feio, nunca para aprovar.

---

## 5. Checklist de operação

**Antes de começar (uma vez por ciclo)**
- [ ] Resposta escrita da Reach sobre "animação/colagem feita em código conta como IA?" arquivada em `REGRAS.md` (seção 6, pergunta 1).
- [ ] Audiência da conta ≥50% EUA/CA/UK/AU/NZ conferida no painel (print salvo).
- [ ] Template de estilo congelado: sha do `index.html` e dos assets, versão da CLI HF fixada. As cópias das skills em `labs/skills-src/` ficam congeladas (nada de `setup.sh` que atualiza).
- [ ] Sorteio A/B da sequência de posts registrado.
- [ ] Marca d'água oficial no projeto (`identidade/`).

**Antes de renderizar (por clipe)**
- [ ] `/clip-preflight` com 0 ERRO e as 7 perguntas respondidas.
- [ ] `style_beats` validado (portões 4.1).
- [ ] Nenhum outro render rodando (CPU).

**Antes de postar**
- [ ] Portões 4.2 todos verdes; contact sheet aprovada.
- [ ] `#DoubleCoverage`, inglês, thumbnail própria, sem japonês.
- [ ] Anotar a hora do post. **Link no Content Rewards em ≤30 min**, e anotar a hora do envio.

**Depois de postar**
- [ ] D+1 e D+7 (mesma idade para todos): views, % viewed vs swiped, duração média %, likes/comentários, aprovado pela Reach (sim/não/motivo).

**O que registrar para aprender** (colunas novas em `publicados.csv` ou em `registro.jsonl`): `estilo` (nenhum | meio-tom@sha), `braco_sorteado`, `variavel_testada`, `template_sha`, `tokens_gastos`, `tempo_render_s`, `aprovacoes_humanas`, `hora_post`, `hora_link`, `views_d1`, `views_d7`, `pct_viewed`, `avd_pct`, `aprovado_reach`, `motivo_reprova`. Sem `tokens_gastos` e `tempo_render_s` não dá para saber se o estilo paga o próprio custo.

---

## 6. Riscos que SÓ o usuário pode decidir

1. **Regra 11:** você aceita postar animação ou colagem estilizada **sem** resposta escrita da Reach, sabendo que a punição é banimento permanente de todas as campanhas? (Recomendação: abrir ticket no Discord da Reach antes. Custo: 1 mensagem.)
2. **Audiência:** a conta que vai postar tem ≥50% de audiência em países de língua inglesa nativa? Se não, o estilo é irrelevante para o pagamento.
3. **Orçamento:** qual o teto de tokens por clipe (proponho ≤10 k) e para o template único (proponho ≤300 k)? Se não couber agora, o estilo espera e seguem os `split-cards` que já existem.
4. **Qual UM estilo testar?** Proposta: meio-tom editorial (inspirado em gbro e `halftone-dossier`, feito em HF com foto real). As alternativas ficam para o próximo ciclo.
5. **Pessoa real estilizada:** pode aplicar meio-tom/colagem sobre foto real do Briggs, Tyson e Foreman? Desenho ou cartoon de pessoa real fica proibido?
6. **Recorte de fundo por modelo de segmentação:** é IA analítica, não generativa. Aceita o risco de interpretação, ou só recortes geométricos?
7. **Volume x estilo:** quantos posts por dia você precisa? O estilo pode custar no máximo ~4 min de máquina e 1 aprovação por clipe?
8. **Protocolo de teste:** você se compromete com ~16 clipes por braço e com ler retenção em D+1/D+7, aceitando que "sem estilo" ganha o empate?
9. **Instalações:** nada novo é necessário para a versão mínima (HF via npx já liberado). As `deps` da lemo (~350 MB) e o `npm install` do claude-animation ficam **não autorizados**?
10. **Segunda campanha (BenDaDonnn, `Campanhas/streams/`):** ela entra quando? É o gatilho para transformar regras em dado (seção 7).
11. **Degraus do avançado (seção 8.4):** começamos pelo D1 (SFX + punch-in, sem motor novo) em vez de ir direto para o motion em HF ou para a colagem?
12. **Origem dos SFX:** de onde vêm os sons (biblioteca própria, CC0, licenciada)? Sem licença no manifesto, o `assets-check` bloqueia.

---

## 7. MÓDULOS E CAMADAS: ataque à ideia (requisito novo)

### 7.1 Onde a modularidade vira superengenharia
- **Um adaptador para cada skill de terceiro** (5 adaptadores): 4 das 5 foram descartadas ou viraram só referência na seção 2. Construir uma interface para elas é pagar para manter código que não roda.
- **Registry de estilos e plugins com descoberta automática:** com 1 estilo em teste, um registry é uma pasta com 1 item. O `recipes/<tipo>/<nome>/` já é o registry [leu].
- **DSL de estilo própria ("linguagem de metáforas"):** é um contrato que vai mudar a cada estilo novo. Antes de 2 estilos reais, qualquer abstração erra o eixo.
- **Camada de "campanha" genérica (marca.json, regras.json com motor de regras):** a reorganização anterior já cortou `marca.json` "por exagero" [leu: ARCHITECTURE]. Uma campanha só não mostra o que varia entre campanhas.
- **Camada de "canal" (perfis TikTok/Reels/Shorts/X):** hoje só há posts no Shorts [leu: publicados.csv].
- **Engine-agnóstico (HF ou lemo ou canvas atrás da mesma interface):** são três maneiras de pôr Chrome/canvas para gerar quadro. Uma basta.

### 7.2 Interfaces que quebram primeiro quando entra algo novo
| Entra... | Quebra primeiro | Por quê (evidência) |
|---|---|---|
| **Skill/motor novo** | **Base de tempo** (linha final x pré-`speed`, fps) | receitas a `speed 1.15` [leu]; gbro 24 fps 720x1280, lemo 24 fps 1920x1080 [leu]; `hf-teste` dividiu por `tl.speed` à mão [leu] |
| **Skill/motor novo** | **Proveniência** (prova de "sem IA", licença) | skills de terceiros não emitem manifesto; o `assets-check` só vê o que passa pelo `assets/` |
| **Estilo novo** | **Zonas proibidas/livres** | dependem do layout: o split tem o vídeo em cima e a vaga embaixo, a standard tem tela cheia [leu]; um estilo desenhado para um quebra no outro |
| **Campanha nova** | **Regras em prosa** (`REGRAS.md`) e os códigos de compliance que assumem DC (`GUEST_NAMES`, `marcas_bloqueadas.json`, `#DoubleCoverage`) | [leu: ARCHITECTURE `scorecard.GUEST_NAMES`]. BenDaDonnn já existe sem REGRAS.md [mediu: ls] |
| **Canal novo** | **Zonas seguras da UI da plataforma** (botões à direita e embaixo no TikTok/Reels) e a duração máxima | [hipótese] |
| **Atualização upstream** | **Versão das skills e da CLI** | lemo `setup.sh` atualiza o clone [leu]; projeto sem git [leu] |

### 7.3 Núcleo fixo x plugável barato
**Núcleo fixo (não é plugin, nunca é contornado):**
1. Fonte da verdade: `raw/` só leitura, transcrição, palavras alinhadas, unidades com ID.
2. Contrato do conteúdo: `moments/1`, `clip.json`, **linha do tempo final** (`Timeline` com speed). Todo plugin recebe tempo já final.
3. **Portões de compliance** (pré-voo + `compliance.py` + manifesto): rodam sobre a **saída** de qualquer plugin, não dentro dele.
4. Camadas obrigatórias do quadro: marca d'água e legenda (z-order acima de tudo e zona protegida).
5. Registro de publicação e medição (schema fixo).

**Plugável com custo baixo (só UM ponto de extensão agora):**
- **`overlay/1`.** Entrada: `{timeline_final, fps, tamanho, beats[], zonas_proibidas[], assets_liberados[]}`. Saída: `overlay.webm` (alfa) + `overlay.manifest.json` `{engine, engine_version, template_sha, assets[{sha1, licenca, ia_gerado}], rede:false}`. Isso já existe de fato no `labs/hf-teste` (overlay.webm composto pelo ffmpeg) [leu]; é só nomear o contrato e passar o portão por cima.
- **Receitas** (já são dado): layout, legenda, speed, loudnorm.
- **Metáforas-modelo:** arquivos de template dentro do estilo, escolhidos por id.

### 7.4 Gatilho concreto para generalizar cada ponto (não antes)
Mesma lógica da "regra de promoção script → app" que o projeto já usa (≥2 episódios sem editar código) [leu].

| Ponto | Fica concreto/hard-coded até... | Gatilho para generalizar |
|---|---|---|
| Motor de estilo | HF só | um 2º motor produzir um overlay que **passou o A/B** e o HF comprovadamente não conseguir fazê-lo |
| Estilo | 1 template | o 1º estilo vencer (ou perder) o A/B com ≥8 por braço **e** existir um 2º estilo aprovado pelo usuário em contact sheet |
| Metáforas-modelo | lista fechada de 4–6 | ≥3 clipes seguidos precisarem de uma metáfora fora da lista |
| Regras como dado (`regras.json`) | `REGRAS.md` + guardas DC no código | a 2ª campanha (BenDaDonnn) ter regras **diferentes** escritas e um clipe dela for postado |
| Perfis de canal | Shorts | o 1º post em TikTok/Reels: medir onde a UI cobre e só então criar o perfil |
| Zonas proibidas por layout | calculadas por receita | 3ª receita com overlay |
| Registry/descoberta de plugins | nunca, enquanto houver <5 estilos | — |
| Adaptadores para skills de terceiros | nenhum | só ao promover uma skill a motor (linha 1) |

**Reflexo na versão mínima:** a seção 3 tem exatamente **um** ponto de extensão (`overlay/1`), com o núcleo fixo antes (clip.json/linha final/pré-voo) e depois (portões/composição/registro). Tudo o mais é concreto até um gatilho da tabela disparar.

---

## 8. Salto BÁSICO → AVANÇADO (motion, B-roll de colagem, formas animadas, transições, SFX)

Básico hoje = corte, legenda ASS, fotos, cartões ASS, marca d'água e loudnorm, tudo em ffmpeg, com teste golden na `standard` e pré-voo/`clip-score` [leu: ARCHITECTURE].

### 8.1 O que o avançado multiplica
| Dimensão | Básico (medido) | Avançado | Fator |
|---|---|---|---|
| Render por clipe | 21–54 s (ffmpeg) [mediu] | overlay HF 2m18s/31,7 s + composição ≈ 3–3,5 min [mediu + soma] | **~3–6x**, e a cada iteração de ajuste paga de novo |
| Aprovação humana | 1 leitura do pré-voo + olhar o MP4 | + contact sheet do overlay; B-roll de colagem pede ainda a escolha de foto e de metáfora (o gbro tinha 2 portões só para isso) [leu] | **2–4x** portões |
| Vetores de violação de regra | logo da câmera (tratado por `cameras.json`), imagem negativa, texto | + proveniência de cada pixel (IA), logo **dentro** das fotos do B-roll, caricatura/likeness, licença de SFX e música, overlay cobrindo a marca d'água | **~3x** vetores; o portão de logo atual não enxerga o overlay |
| Manutenção | 1 motor (ffmpeg), golden byte a byte, SSIM 1.0 [leu] | + Chrome headless, CLI HF/npm, fontes, GSAP; sem golden; skills de terceiros mudando | **2 motores**, o 2º sem rede de segurança |
| Tokens | escolher momento + hook/título | + template (uma vez) + beats por clipe | +0–10 k por clipe na versão mínima; +400 k se seguir o take-one |

### 8.2 Retorno por esforço por elemento (minha ordem; efeito em retenção = [hipótese] para todos)
| # | Elemento | Esforço | Risco de regra | Por que vem nessa posição |
|---|---|---|---|---|
| 1 | **SFX** em eventos (whoosh na troca de foto/cartão, pop no texto, impacto no payoff) | P: ffmpeg `amix`/`adelay` a partir dos eventos que a Timeline já conhece; `assets/sons` com manifesto [leu] | baixo, se a licença estiver no manifesto | Sem motor novo e com tempo exato. O take-one lista "Sound design by default" entre o que "actually moved the score" [leu]. Cuidado: abaixar o SFX sob a fala e mixar **antes** do loudnorm. |
| 2 | **Transições/punch-in** nas emendas (zoom 1,0→1,08 em 120 ms, whip curto) | P: filtro ffmpeg na receita (dado) | nenhum, se o zoom não trouxer o logo da camiseta para dentro do quadro: **rodar `logo_no_quadro` com o crop ampliado** | Esconde o jump cut (o pré-voo já acusa `emenda_sem_pausa`) e cria "mudança visual" sem asset. |
| 3 | **Formas animadas / ênfase** (sublinhado, caixa de destaque, seta, contador) em ASS | P–M: estende `cards.py` (`\move`, `\fad`, `\p`) [leu] | baixo (texto passa no `compliance.py`) | Mesmo motor e mesmo contrato `split_cards/1`. |
| 4 | **Motion em HF** (legenda cinética, cartões com easing, transições do registry) | M: template `overlay/1` + portões 4.1 | médio (zona proibida, rede) | O primeiro degrau que traz motor novo; já provado no `hf-teste` [leu]. |
| 5 | **B-roll de colagem em meio-tom** com fotos reais | G: curadoria de foto PD/CC0, recorte, template, metáforas | **alto** (logo na foto, likeness, interpretação "IA") | Maior custo e maior risco. Só depois da resposta da Reach e com o degrau 4 estável. |
| 6 | **Animação 2D completa / filme em código** | G+ | alto (IA e likeness) | Não é um clipe de podcast. Fora de escopo (seção 2). |

### 8.3 Como impedir que o avançado destrua o que o básico garante
1. **O avançado entra no grafo da receita, não depois dela.** O overlay vira um input do `graph.py`, composto **abaixo** da legenda e da marca d'água. Pós-processar o MP4 pronto põe o overlay por cima das duas (regra 3).
2. **Áudio:** o SFX entra na cadeia **antes** do `loudnorm {I -14, TP -1.5}` [leu: ARCHITECTURE]; mixar depois quebra o LUFS e o pico.
3. **Golden intocado:** com overlay/SFX desligados, o filtro da `standard` tem que continuar **byte a byte** igual ao aprovado (o teste `app/run.py test` já existe [leu]). O avançado é ligado por campo da receita (`overlay.enabled`, `sfx.enabled`), como foi feito com o `overlay_cards` [leu].
4. **Pré-voo e `clip-score` cobrem o avançado:** os beats passam pelo pré-voo (`say` existe, texto em compliance, zonas); o `clip-score` passa a contar os eventos do overlay no ritmo visual e roda no MP4 final como sempre.
5. **Regressão antes de cada degrau:** re-render do C14 (`split-cards-a`, `standard-cards-a`) e do C22, comparando `clip-score` antes e depois: LUFS, 1ª palavra e intervalo visual não podem piorar.
6. **Pré-voo segue bloqueando:** nenhum degrau ganha `--ignore-preflight` "porque é só estilo".

### 8.4 Degraus recomendados (o que fazer primeiro)
| Degrau | O que | Motor | Pronto quando | Gatilho para subir |
|---|---|---|---|---|
| **D1** | SFX por evento + punch-in nas emendas, como campos da receita | ffmpeg (já existe) | golden intocado com ele desligado; `clip-score` igual ou melhor; 0 ERRO | 8 posts por braço sem queda de retenção (ou decisão do usuário) |
| **D2** | Formas e ênfase em ASS (sublinhado, caixa, seta, contador) | ffmpeg/ASS | idem + contact sheet aprovada | idem |
| **D3** | Motion em HF via `overlay/1` (só tipografia/formas, **sem foto**) | HF | portões 4.1 e 4.2 verdes; render ≤4 min | o usuário julgar o D2 visualmente fraco **ou** A/B do D2 positivo |
| **D4** | B-roll de colagem com foto real licenciada | HF | **resposta escrita da Reach**; `estilo_asset_liberado` e `estilo_pessoa_real` verdes | A/B do D3 positivo e decisões 1, 5 e 6 da seção 6 tomadas |
| — | Animação completa, imagem/vídeo/voz por IA | — | nunca nesta campanha | regra 11 |

Os degraus D1 e D2 dão a maior parte do "parece editado" sem motor novo e sem risco novo, e já alimentam o A/B. É neles que o pouco crédito disponível deve ir.

---

## Resumo
- O maior risco não é técnico: é **a regra 11 com banimento permanente** e o fato de que **o gargalo de views provavelmente não é estilo** (audiência da conta, volume, gancho). As duas coisas precisam de resposta do usuário antes de construir.
- Das 5 skills, **só o HyperFrames vira motor**, como overlay transparente. gbro e take-one, nas rotas com imagem ou vídeo, **violam a regra 11** e saem; delas ficam o formato de metáfora e as lições. lemo serve de catálogo (há estilos de meio-tom sem IA), sem rodar e sem colar docs NC no app. claude-animation fica fora de escopo ("Not for talking-head video editing").
- Versão mínima: **template único → beats por regra ou LLM curto → render HF offline + composição → portões + 1 olhada**. São 0–10 k tokens e ~4 min de CPU por clipe, contra 400–700 k tokens do take-one.
- Teste honesto: **retenção como métrica**, ~16 clipes por braço e "sem estilo" ganha o empate. n=1 não prova nada.
- Modularidade: **um** ponto de extensão (`overlay/1`) com núcleo fixo, e generalização só quando um gatilho concreto disparar.
- Avançado: subir em degraus, **D1 SFX + punch-in → D2 formas em ASS → D3 motion em HF → D4 colagem**, cada um dentro do grafo da receita, com golden, pré-voo e `clip-score` como rede de segurança.
