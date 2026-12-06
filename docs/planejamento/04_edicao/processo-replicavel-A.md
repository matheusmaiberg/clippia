# Processo replicável de clipe com estilo animado — lente A (arquitetura e cadeia de pensamento)

Data: 2026-11-30 · Autor: subagente Opus (só leitura e planejamento; nada foi implementado, instalado ou apagado) · Métodos do `elicitacao`: Tree of Thoughts, Analyze Logical Flow and Dependencies, Assess Alignment with Goals, Critique and Refine.

- **Artefato:** o que foi feito à mão no C22 (`cuts/C22/_fontes/split-c.como-foi-feito.md`, `split-c.build.py`, `labs/hf-teste/build_overlay.py` → `labs/split-video-b-hyperframes.mp4`) e no C14 (`cuts/C14/_fontes/cards.json`, `split-cards-a`, `standard-cards-a`); o app (`app/ARCHITECTURE.md`); as 5 skills (SKILL.md lidos de verdade, mais `lemo-opuscar/AGENTS.md`, `styles/_template`, `halftone-dossier`, `vintage-collage`, `telestrator`, `LICENSE`/`REUSE.toml`; `take-one/references/styles/paper-cutout.md` e `toolbox.md`; `claude-animation/references/styles.md`).
- **Objetivo:** transformar "clipe com estilo próprio e animado" num processo com estágios, contratos, portões e testes, que vale para qualquer clipe e campanha, sobe do nível básico ao avançado reaproveitando o anterior, e não usa nada gerado por IA (regra 11).
- **Legenda:** **[E]** = evidência (li no arquivo ou medi); **[H]** = hipótese minha; **[FALTA]** = não existe, precisa construir; **[EXISTE]** = já está no app.

## Sumário
- §0 Resumo em 12 linhas
- §1 O que foi feito à mão (C22, C14) e em que estágio vira processo
- §2 Tree of Thoughts: 3 arquiteturas candidatas e a escolhida
- §3 Arquitetura em camadas: interfaces, núcleo fixo x plugável, contratos de plugin, testes de aceitação de plugin, o que NÃO generalizar (YAGNI)
- §4 Níveis básico → intermediário → avançado; §4.1 camada de elementos e animação (biblioteca, bake, rig, timeline de motion, sincronia com palavras, sfx)
- §5 As 5 skills: onde entram, onde não entram, custo, o que é IA e o que é código
- §6 Contrato do style pack (`stylepack/1`) e do plano visual (`visual_plan/1`)
- §7 Árvore de decisão conteúdo → estilo
- §8 A cadeia de pensamento em 14 estágios (E0–E13), dependências, onde mora o determinismo
- §9 Plano de implementação em fatias com testes de aceitação
- §10 Alinhamento com as metas (10 mil views + regras)
- §11 Critique and Refine
- §12 Pendências para o usuário

---

## 0. Resumo em 12 linhas

1. O estilo é a **última** alavanca, não a primeira. O melhor clipe até hoje deu ~600 views [E: `elicitacao-fluxo-video.md` §1], e nenhum estilo salva momento ruim ou roteiro confuso (C22). A cadeia começa no momento e na compreensão; o estilo entra no estágio 6.
2. Arquitetura escolhida (Tree of Thoughts, §2): **núcleo do clipe fixo + estilos como DADOS (style pack) + motores plugáveis + elementos "assados" por código**. As skills externas viram **fonte de método e de gramática**, não dependência de execução. Só o HyperFrames entra como motor.
3. **Sete camadas** (§3): política → contratos → estágios determinísticos → elementos e animação → estilos → motores → orquestração e portões, com a publicação fechando o ciclo. Plugável: estilo, elemento, motor, campanha, skill. Núcleo fixo: contratos, Timeline, pré-voo, compliance, composição ffmpeg, scorecard.
4. **Três níveis** (§4): N1 básico (ASS/ffmpeg, já existe), N2 intermediário (overlay de motion em HyperFrames com pack), N3 avançado (cenas de colagem/animação montadas por elementos, rig de pino, timeline de motion amarrada às palavras alinhadas, sfx por evento). Cada nível usa o **mesmo** `visual_plan`; só muda o motor e o vocabulário de itens.
5. **Regra nova e dura que proponho:** pessoa real (convidado, host, famoso) **nunca vira boneco animado** (sem membros, boca ou expressão inventados). Entra só como recorte estático que desliza, levanta e assenta. Isso protege a regra 9 (imagem negativa) e a 11 (o aprovador ler "deepfake/IA").
6. **Regra nova que proponho [H, confirmar]:** o podcast real fica visível em >= 60% do tempo e da área. O estilo ilustra; não substitui o conteúdo da campanha. É a melhor defesa contra "isso é vídeo de IA".
7. O que **não** entra (§5): geração de imagem (gbro Gate 2, lemo ✦, take-one rotas 1-2), vídeo de modelo (Gemini Omni Flash, Seedance, Kling), voz TTS (lemo Kokoro/edge-tts, ElevenLabs), música gerada (Suno). Tudo isso é IA generativa e/ou gasta crédito.
8. **Risco de licença verificado:** os `STYLE.md` do lemo-opuscar são **CC BY-NC 4.0** [E: `LICENSE` regra 2]. Clipping é pago (regra 8). Podemos aprender a gramática, não copiar o texto. O código do lemo é MIT; take-one, claude-animation e gbro são MIT [E].
9. Um estilo = `style.json` (`stylepack/1`) + `STYLE.md` em 9 seções escritas por nós + templates do motor + prova (stills golden). Contrato completo em §6.
10. Árvore "conteúdo → estilo" em §7, com o diagnóstico de necessidade visual por frase (`beats/1`) como entrada.
11. Plano em 7 fatias (§8). Primeira fatia não cria visual novo: converte o `split-cards` em pack para provar o caminho de plugin. O primeiro estilo novo é o **"papel meio-tom"** (colagem de recortes de fotos liberadas), provado no C14 contra o `split-cards-a`.
12. Pendência que bloqueia o N3 em produção: confirmar com o suporte da Reach que animação desenhada por código não conta como "AI-generated video" (já listada como pendência 1 em `elicitacao-fluxo-video.md` §7, e continua aberta [E]).

---

## 1. O que foi feito à mão (C22, C14) e onde cada passo vira estágio

| Feito à mão | Evidência | Vira o estágio |
|---|---|---|
| C22: cortar o "Ali fan" que deixava o "him" ambíguo | `ARCHITECTURE.md` (pré-voo) [E] | 3 (pré-voo) |
| C22: escolher trechos da luta por narração + cena + energia + contact sheet | `split-c.como-foi-feito.md` §2 [E] | 5 (inventário de ativos) |
| C22: crop que foge do selo HBO/Budweiser, crop 1080:960 | idem §4 [E] | 5 + 8 (compliance do plano) |
| C22: troca de imagem 0,10 s antes da 1ª palavra da frase (`say`) | idem §5 [E] | 10 (timeline de motion) |
| C22: overlay HyperFrames (legenda palavra a palavra + selo "NO. 50 / 51") gerado a partir do `clip-a.json` | `labs/hf-teste/build_overlay.py` [E] | 11 (motor HF) |
| C22: script ad hoc promovido a receita `split-video` | `ARCHITECTURE.md` [E] | prova de que "ad hoc → contrato" funciona |
| C14: 7 cartões escritos à mão, 1º diz QUEM é | `cuts/C14/_fontes/cards.json` [E] | 7 (tratamento) + 9 (plano visual) |
| C14: `split` de fotos reprovado (`pronome_sem_referente`, sem foto) | `ARCHITECTURE.md` [E] | 4 (diagnóstico de necessidade visual) |
| C14: `clip-score` 0 ERRO, gap visual máx. 4,81 s, -14,5 LUFS | `split-cards-a.score.json` [E] | 13 (QA) |

Padrão: toda vez que deu certo, um passo de julgamento humano virou **contrato + checagem de código** (`split_videos/1`, `split_cards/1`, `clipscore/1`). O processo replicável é generalizar isso para o estilo.

---

## 2. Tree of Thoughts: três arquiteturas candidatas

| | **T1. Estúdio por skill** | **T2. Uma receita por estilo** | **T3. Núcleo + style pack + motor plugável** |
|---|---|---|---|
| Ideia | Cada clipe vai inteiro para uma skill (take-one/lemo produzem o filme, o podcast entra como mídia) | Cada estilo novo = receita nova em `app/editing/recipes` com ffmpeg/ASS, como `split-cards` | O clipe (corte, legenda, pré-voo, composição) é núcleo fixo; o estilo é dado; o motor (ASS, HyperFrames, canvas) é adaptador |
| Regra 11 (sem IA) | **impossível** como default: take-one oferece rota de imagem/vídeo de modelo e Suno; lemo usa TTS; gbro usa image_gen + Gemini [E] | sure | sure (motor só desenha código; ativos passam pelo manifesto) |
| Determinismo/replicável | baixo: cada skill tem seu fluxo de conversa (pitch, perguntas, "review room") | alto | alto (HF: "every render is identical" [E]; canvas com seeds estáveis [E]) |
| Custo por clipe | alto: take-one estima 0,4–0,7 M tokens e 1–2 h por filme de 30 s [E] | baixo | médio: tokens só no tratamento/plano; render HF ~4,4x tempo real [E: 2m18 para 31,7 s] |
| Escala de estilos | alta, mas sem controle | **quebra**: ASS não faz meio-tom, papel rasgado nem rig; cada receita é cópia independente [E: "Cada receita é uma cópia independente"] | alta: estilo novo = pasta de dados + templates |
| Regras da campanha | fora do app (marca d'água, logo, inglês) | dentro | dentro (compliance antes e depois do motor) |
| Veredito | **impossível** (viola 11 por padrão, caro, não replicável) | **likely** para N1, **impossível** para N3 | **sure** → escolhida |

Busca (BFS): ramo T3 expandido em duas sub-opções de motor: (a) só HyperFrames; (b) HyperFrames + node-canvas (claude-animation). Escolha: **(a) agora**, (b) só com gatilho (§8 fatia 7). Motivo: o HF já roda aqui (provado no C22), o canvas exige `npm install @napi-rs/canvas` (instalação precisa de OK) e dois motores dobram os testes de conformidade.

---

## 3. Arquitetura em camadas (módulos, interfaces, o que é plugável)

```
C7 Publicação e aprendizagem   post .md, publicados.csv, priors da árvore de estilo
        ▲ lê score/plano/versões
C6 Orquestração e portões       app/run.py + skills (/clip-preflight, /clip-estilo [FALTA]) + humano (G1..G5) + revisor frio
        ▲ chama comandos, lê relatórios
C5 Motores (adapters)           ass [EXISTE] · hyperframes [promover de labs/] · canvas [futuro]
        ▲ recebe motion/1 + pack + elementos assados; devolve vídeo (alpha) + stills
C4 Estilos (style packs)        app/editing/styles/<slug>/: style.json, STYLE.md, templates/<motor>/, proof/
        ▲ fornece vocabulário, paleta, tipografia, presets de movimento, proibições
C3 Elementos e animação         assets/elementos/ (element/1), bake (meio-tom, rasgo, sombra), rig de pino, compilador de motion
        ▲ usa a Timeline e as palavras alinhadas
C2 Estágios determinísticos     units, resolve/Timeline/seams, captions, preflight, compliance, beats [FALTA], graph/compose, scorecard
        ▲ lê e grava contratos
C1 Dados e contratos            units/1, moments/1, clip.json (+split_cards/1, split_videos/1, visual_plan/1 [FALTA]), beats/1, stylepack/1, element/1, motion/1, clipscore/1
        ▲ parametrizados por
C0 Política                     REGRAS.md → policy.json [FALTA], identidade/, cameras.json, marcas_bloqueadas.json, metas.json
```

### 3.1 Interfaces entre camadas (regras de dependência)
1. **Só por arquivo** (princípio 1 do app [E]). Nenhum módulo de cima importa estágio de baixo além dos contratos; o motor nunca lê `REGRAS.md`.
2. **C0 manda em tudo.** Um pack pode **acrescentar** proibições, nunca relaxar política (ex.: pack não pode dizer "logo ok").
3. **Compliance roda duas vezes:** sobre o plano (C1 `visual_plan` + `motion`, antes do motor, barato) e sobre o resultado (stills e MP4, depois). O motor é "não confiável" por definição.
4. **Tempo só pela Timeline** (C2). Ninguém calcula segundos fora dela; itens se ancoram em `say` (frase literal), como já fazem `split_videos/1` e `split_cards/1` [E]. Mantém o princípio "IDs, nunca segundos".
5. **Motor = função pura de (motion, pack, elementos assados, canvas) → arquivo.** Mesma entrada, mesmo sha1 de quadros (cacheado pela chave do princípio 3 [E]).

### 3.2 Núcleo fixo × módulo plugável

| Núcleo fixo (muda só com versão de contrato e teste golden) | Plugável (entra sem mexer no núcleo) |
|---|---|
| Contratos (`*/1`) e seus validadores | **Estilo** (pasta em `app/editing/styles/`) |
| `Timeline`, `resolve`, `seams`, legendas | **Elemento** (pasta em `assets/elementos/` + manifesto) |
| `preflight`, `compliance` | **Motor** (`app/editing/engines/<nome>.py` com a interface abaixo) |
| Compilador de motion (vocabulário fechado de ações) | **Campanha** (`policy.json` + `identidade/` + `cameras.json`) |
| Composição ffmpeg (topo do podcast, marca d'água, loudnorm, barra) | **Skill externa** (como fonte de método: `docs/skills/<skill>.md`) |
| `clip-score` | **Receita** (layout: split, overlay, full) — já é plugável hoje [E] |

### 3.3 Contratos de plugin [FALTA todos]
- **Estilo:** `style.json` válido em `stylepack/1` (§6) + `STYLE.md` com as 9 seções + `templates/<motor>/` para pelo menos 1 motor declarado + `proof/` (stills golden de uma fixture). Registro = **descoberta por pasta** (igual às receitas), sem arquivo de registro central. `app/run.py styles` lista.
- **Elemento:** `element.json` (`element/1`): `kind`, `fonte`, `licenca`, `ia_gerado: false` obrigatório, `contem_logo`, `pessoa_real` (bool; se true, `rig` proibido), `mascara` (`manual|geometrica`), `pivots`, `slots_de_cor`, `bake` (parâmetros) e sha1 dos sprites assados. **Reusa o `assets/manifest.py` e o `<arquivo>.meta.json`** que já existem [E], não cria sistema paralelo.
- **Motor:** `render(motion: dict, pack: dict, sprites_dir: Path, canvas: dict, out: Path) -> {"file", "alpha": bool, "frames": int, "fps", "sha1_frames"}` e `stills(times: list[float]) -> list[Path]`. Falhou (Chrome/npx)? Cai no motor `ass` com AVISO, como o item 9 do plano anterior já previa [E].
- **Campanha:** `policy.json` (`policy/1`): marca d'água (arquivo, caixa visível obrigatória), idioma do texto de tela, lista de marcas bloqueadas, termos de IA proibidos, hashtags obrigatórias, `ia_generativa: "proibida"`, `podcast_visivel_min` (0,6 [H]), `pessoa_real_animada: false`, formatos de canal. Gerado à mão a partir do `REGRAS.md`, revisado pelo humano.
- **Skill externa:** um `docs/skills/<skill>.md` com a tabela "o que importamos / em que estágio / o que é proibido / licença". A skill **não roda dentro do pipeline**; o que ela inspira vira pack, template ou checagem.

### 3.4 Testes de aceitação de plugin (`app/run.py style-check <slug>` [FALTA])
1. Schema válido; fontes com licença livre listada; todo elemento citado existe no manifesto com `ia_gerado=false`, `contem_logo=false`, licença conhecida.
2. Lint de proibições: nenhum template contém `<img>`/`src` fora de `sprites_dir`, nenhuma chamada de rede, nenhum `Math.random()`/`Date.now()` (contrato HF item 4 [E]).
3. Render da **fixture** (C14, `visual_plan` congelado em `app/tests/fixtures/`) → stills nos tempos fixos; sha1 igual ao `proof/` (determinismo) e duração exata ao quadro.
4. Auditoria de texto nos stills: corpo mínimo em 1080 px, tempo na tela >= max(1,8 s, fala + 0,6 s) [E: regra do `_template/STYLE.md` do lemo], nada sobre a caixa da marca d'água nem sobre a caixa de rosto do podcast.
5. `compliance` sobre os textos do pack (sem termo de IA, sem marca, inglês).

### 3.5 O que NÃO generalizar agora (YAGNI)
- Sistema de plugin com entry points/import dinâmico: a descoberta por pasta basta.
- DSL genérica de animação: `motion/1` tem vocabulário fechado (~10 ações). Ação nova = versão nova do compilador.
- Rig com esqueleto/IK, ciclo de caminhada, lip-sync (take-one 3b, claude-animation `chibi`) [E]: não há personagem nosso; pessoas reais não podem ser animadas.
- Dois motores no mesmo clipe; motor canvas antes de o HF bater no teto.
- Perfil de canal além de 9:16 1080x1920 (todos os canais da campanha são verticais [E: regra 2]).
- Motor de música (take-one `music.mjs`, lemo `sampler`): o áudio é o podcast; sfx e riser bastam.
- Seleção automática de estilo sem humano; galeria de estilos; S3; render paralelo (CPU de 4 núcleos, princípio 7 [E]).
- `policy.json` como linguagem de regras: é lista de valores, não motor de regras.

---

## 4. Níveis: básico → intermediário → avançado

| | **N1 básico** [EXISTE] | **N2 intermediário** [FALTA, protótipo em labs/] | **N3 avançado** [FALTA] |
|---|---|---|---|
| O que se vê | corte, legenda 2 palavras, fotos/vídeo/cartões na metade de baixo | o mesmo, com motion: legenda palavra a palavra animada, cartões com mola, contador, carimbo, wipe entre itens, sfx por evento | cenas de B-roll montadas por elementos: recortes meio-tom de fotos liberadas, papel rasgado, formas e props de papel, "assemble-from-empty", lift/sombra, transições do estilo |
| Motor | ASS + ffmpeg | HyperFrames → WebM alpha → composição ffmpeg (provado no C22 [E]) | HyperFrames (DOM/SVG/canvas) com sprites assados; canvas Node só com gatilho |
| Contrato | `split_cards/1`, `split_videos/1`, fotos `split_auto` | `visual_plan/1` (generaliza `split_cards/1`; itens card/quote/counter + `motion`) | `visual_plan/1` com item `scene` (elementos + ordem de montagem) + `motion/1` |
| Estilo | fixo na receita | **style pack** (paleta, fonte, presets) | style pack + biblioteca de elementos + bake |
| Reaproveita | — | tudo do N1: corte, Timeline, legendas (`captions.events`, como o `build_overlay.py` faz [E]), pré-voo, compliance, composição, score | tudo do N2: o mesmo plano, o mesmo compilador de motion, o mesmo motor; só acrescenta item `scene` e elementos |
| Custo de render [H, exceto N2] | ~1 min | ~4,4x tempo real [E] | 5–10x tempo real [H]; medir na fatia 6 |
| Quando usar | padrão de todo clipe | variante `-b` para A/B do mesmo corte | só momento com nota >= 2 no cego **e** pré-voo PASSA, como variante |

**Regra de degradação:** qualquer `visual_plan` de N3 tem de renderizar em N2 (cada `scene` declara um `fallback` card/quote) e todo N2 em N1 (motor `ass`). Se o motor falhar ou o prazo apertar, o clipe sai num nível abaixo e sai.

### 4.1 Camada de elementos e animação (C3), em detalhe
1. **Biblioteca de elementos** (`assets/elementos/<tipo>/<id>/`): `recorte` (pessoa/objeto de foto liberada, máscara manual ou geométrica), `papel` (folha de cor, rasgo), `forma` (vetor nosso: seta, círculo de marcador, estrela de impacto, aspas), `prop` (ingresso, passaporte, luva, cinturão desenhados em SVG por nós, sem marca), `textura` (grão, fibra), `sfx`. Fonte de imagem: só o que o `assets-fetch` já baixa (domínio público/CC0 do Wikimedia) ou material da campanha [E]. Máscara automática por modelo de segmentação: **não** agora (não instalado e é zona cinzenta); recorte geométrico com borda rasgada (o "news clipping" do `vintage-collage` [E]) resolve sem máscara.
2. **Bake (determinístico, Python/numpy/ffmpeg, cacheado):** "bake, then move" [E: `vintage-collage/STYLE.md` §2]. Meio-tom (grade de pontos girada, raio = densidade × passo × k), borda rasgada por ruído com franja de fibra, keyline creme, sombra pré-borrada, recolorir por slots da paleta. Sai PNG com alpha + sha1. O motor só move sprites; nunca processa imagem.
3. **Rig mínimo (`rig` em `element/1`):** peças rígidas + pinos (dobradiça), `lift` (sombra cresce ao subir), troca por substituição (estado A/B). Sem deformação [E: gramática do `paper-cutout.md`: "NEVER deform, bend, squash, or morph a piece"]. **Proibido em `pessoa_real: true`.**
4. **Compilador de motion (`motion/1`):** entrada = `visual_plan` + preset do pack + palavras alinhadas mapeadas pela Timeline. Saída = trilhas de eventos `{t, elemento, acao, preset, dur}` com `acao` em vocabulário fechado: `enter`, `settle`, `lift`, `land`, `stamp`, `count`, `highlight`, `wipe`, `exit`, `hold`. Regras de sincronia: item entra 0,10 s antes da 1ª palavra do `say` [E: C22]; `stamp`/`highlight` na palavra destacada da legenda; montagem "estrutura → sujeito → conexão → ação → resultado" [E: gbro Phase 3]; nada some antes de max(1,8 s, fala + 0,6 s) [E: lemo]; tudo em quadro inteiro de 30 fps; seeds por nome de elemento, nunca por quadro [E: claude-animation regra 5].
5. **SFX por evento:** cada `land`/`stamp`/`wipe` gera uma deixa ~0,03 s antes do contato [E: claude-animation regra 7], tocada de `assets/sons/` (licença no manifesto) ou sintetizada por código (lemo `core/audio/sfx.py`, MIT [E]). Mixada abaixo da voz; o `loudnorm` da receita continua no fim [E].

---

## 5. As 5 skills: onde entram e onde não entram

| Skill | Usamos (método, estilo, referência) | Descartamos (e por quê) | Gasta dinheiro/crédito | Gera por IA (proibido) | Determinístico (permitido) |
|---|---|---|---|---|---|
| **HyperFrames** | **Motor do N2/N3** (C5): HTML → vídeo, timeline pausada, "every render is identical" [E]; contrato de clip (`data-start`, sem `Math.random`, sem rede); `check --json`, `snapshot` para stills; blocos do registry (legenda, cartões, transições) depois de auditar logo/licença | `media-use` com HeyGen (avatar, voz, vídeo gerado); `usage`/`events` (telemetria, vetada pelo usuário nesta rodada); desktop app/Framey como requisito (opcional) | `usage` reporta plano da HeyGen [E]; o render local não | avatar, voz, vídeo gerado via HeyGen | render, check, snapshot, composições |
| **take-one** | **Processo** (C6): trabalhos com dono (estrategista → revisor), "words before storyboard", concept-check, storyboard desenhado antes do build, **stills gate**, `text-audit`/`plate-audit` como modelo de auditoria, **revisor frio** que não viu o trabalho, nota por eixo com barra; "nunca cobrir o rosto"; "espectador mudo precisa acompanhar"; estilos `paper-cutout`/`riso-pop` como referência de gramática; `springs.js` e `sfx.mjs` (MIT) | Rotas 1-2 (imagem e vídeo de modelo, Higgsfield, Codex image, Seedance/Kling), Suno, ElevenLabs/voz, brand pass de site (a marca é o podcast), export 16:9 60 fps, overnight run, review room (custo de montar; o `preflight.md` + versões `-a/-b` já cumprem) | sim: rotas pagas e 0,4–0,7 M tokens por filme [E] → usar **uma vez por estilo** (para desenhar o pack), nunca por clipe | imagens, vídeo, voz, música | engine de canvas, scripts de auditoria, springs, sfx |
| **gbro-collage-broll** | **Gate 1 inteiro** como formato do tratamento (C6, estágio 7): sentido central, emoção, 1 proposição visual, 3–6 objetos, cor de fundo + acento, ordem de montagem; tabela cor ↔ emoção; campos do `visual-spec.json` (`style_signature`, `color_field`, `elements[what/role/motion/placement]`, `avoid`); ordem de montagem; checklists de QA (1 metáfora, 3–6 grupos, campo de cor limpo, sem falso texto/logo) e contact sheets | **Gate 2** (image_gen do Codex = imagem gerada), **Gate 3** (Gemini Omni Flash = vídeo gerado e pago), "sem texto na tela" (nós precisamos de legenda), 720x1280 24 fps sem áudio | sim: Gemini por chamada [E] | estilos e vídeo inteiros | a metodologia e o QA |
| **lemo-opuscar** | **Gramática de estilo**: o molde de 9 seções do `STYLE.md` (essência, materiais, cor, tipo, movimento, câmera, som, movimentos nativos, armadilhas) vira o molde do nosso `STYLE.md`; `style.json` como metadado; estilos de referência para o nosso gênero: `vintage-collage` (recortes de fotos reais em meio-tom + papel rasgado: o "papel meio-tom"), `halftone-dossier` (carimbo, ficha, número gigante: histórias de recorde), `telestrator` (anotar luta real: casa com o `split-video`), `pop-art`, `risograph`, `swiss-motion`; código MIT de `core/render` e `core/audio/sfx.py` como referência | Estilos ✦ (`comic-history`, `manga-panels`, `text-flash-cuts`: exigem gerador de imagem [E]); `core/tts` (Kokoro/edge-tts = voz sintética); `core/image/gen_image.py`; narração das demos; histórias das demos; `setup.sh deps` (instala pacotes: precisa de OK); **copiar texto de STYLE.md** (CC BY-NC 4.0 [E], uso comercial) | estilos ✦ via gerador; o resto não | ✦, TTS | código MIT, gramática (ideia não é protegida; o texto é) |
| **claude-animation** | Referência de **N3 com canvas**: `frame(ctx, t)` puro, seeds estáveis por nome, `Pen` (pincel/lápis), `textures` (papel, grão), `fx.mjs` (hit-stop, shake, faísca, `comicText`) para "POW" em momento de luta **sem** mostrar o convidado apanhando; loop `sheet → strip → verify → render`; som a partir da timeline; "olhe os pixels a cada passada" | Rigs de inseto, `chibi`/`bean` para pessoas reais (regra nova §0.5); instalar `@napi-rs/canvas` agora (precisa de OK; o HF já cobre N3 por enquanto) | não | não | tudo |

**Leitura de alinhamento:** nenhuma das 5 skills foi feita para "recortar podcast de terceiros com regras de campanha". Todas assumem que o filme é o produto; aqui o produto é o podcast e o estilo é tempero. Por isso elas entram como **método** (take-one, gbro), **gramática** (lemo, claude-animation) e **motor** (HF), nunca como o fluxo inteiro.

---

## 6. Contrato do style pack (`stylepack/1`) [FALTA]

Separação de responsabilidades (estende "Receita = formato; clip.json = conteúdo" [E]):
- **Receita** = layout e entrega (split/overlay, canvas, velocidade, legenda base, marca d'água, loudnorm). Ganha `"style": {"pack": "papel-meio-tom", "version": 1}` e `"overlay": {"engine": "hyperframes"}`.
- **Pack** = aparência e movimento (o que o espectador reconhece como "o estilo").
- **`visual_plan`** no clip.json = o que aparece, quando e por quê (conteúdo).

### 6.1 Campos
```jsonc
{
  "schema": "stylepack/1",
  "slug": "papel-meio-tom", "version": 1, "nivel": "N3",
  "nome": "Papel meio-tom",
  "linhagem": [                                   // de onde veio a gramática (só referência)
    {"fonte": "lemo-opuscar/styles/vintage-collage", "licenca": "CC-BY-NC-4.0 (texto não copiado)"},
    {"fonte": "gbro-collage-broll Phase 1", "licenca": "MIT"}
  ],
  "motores": ["hyperframes"],                     // templates/<motor>/ obrigatório para cada um
  "slots": {                                      // onde o pack pode desenhar, por receita
    "split":   {"area": [0, 960, 1080, 1920], "evitar": ["legenda", "barra"]},
    "overlay": {"area": [0, 1300, 1080, 1800], "evitar": ["rosto", "legenda", "marca_dagua"]}
  },
  "paleta": {                                     // tokens com papel, não cores soltas
    "fundo": "#E9E1CC", "tinta": "#1B1B1F", "sombra_overprint": "#2B4C9A",
    "destaque": "#F2C230", "alarme": "#D2382B", "papel_creme": "#F6F0E2"
  },
  "cor_por_emocao": {"tensao": "#D2382B", "humor": "#F2C230", "orgulho": "#2B4C9A", "arrependimento": "#5B4A7A"},
  "tipografia": {
    "titulo":  {"arquivo": "assets/fontes/<livre>.ttf", "licenca": "OFL", "px": [90, 150], "max_chars": 22},
    "rotulo":  {"arquivo": "...", "px": [34, 44], "max_chars": 18, "caixa": "alta"},
    "numero":  {"arquivo": "...", "px": [180, 320]}
  },
  "legenda": {"herda_da_receita": true},          // a legenda aprovada não muda sem A/B
  "elementos": {                                  // vocabulário que o visual_plan pode pedir
    "recorte_meio_tom": {"bake": {"passo_px": 22, "angulo": 45, "k": 0.68, "borda": "rasgada", "keyline_px": 6}},
    "papel_rasgado":    {"bake": {"amp_px": [4, 10]}},
    "carimbo":          {"texto_max": 12},
    "contador":         {}, "aspas": {}, "seta_marcador": {}
  },
  "movimento": {
    "fps": 30, "passo": "on_twos",                // cut-out move em 2s; posição a 30
    "entrada": {"preset": "slide_overshoot", "dur_s": [0.3, 0.45]},
    "assentar": "spring_firme", "lift_px": [6, 14],
    "transicao": ["corte_seco", "wipe_papel"], "proibido": ["dissolve", "zoom_suave_continuo", "deformar_peca"]
  },
  "ritmo": {"item_min_s": 2.0, "item_max_s": 5.0, "gap_visual_max_s": 4.5, "montagem_ordem": ["estrutura", "sujeito", "conexao", "acao", "resultado"]},
  "som": {"land": "assets/sons/pop-click/...", "stamp": "synth:stamp", "wipe": "assets/sons/whoosh/...", "ganho_db": -14},
  "proibicoes": [                                 // soma-se à policy.json; nunca a relaxa
    "pessoa_real_animada", "texto_inventado_em_citacao", "logo", "imagem_ia",
    "cobrir_rosto_do_podcast", "cobrir_marca_dagua", "imagem_do_convidado_em_derrota"
  ],
  "serve_para": ["anedota_sem_imagem", "historia_com_era", "personagens_nomeados", "lista_ou_sequencia"],
  "nao_serve_para": ["acao_fisica_do_convidado", "luto_ou_tema_sensivel"],
  "prova": {"fixture": "app/tests/fixtures/C14.visual_plan.json", "stills_t": [0.5, 3.0, 8.6, 15.0], "sha1": "..."},
  "custo": {"render_x_tempo_real": null}          // medido na prova, não estimado
}
```
`STYLE.md` ao lado: as 9 seções do molde lemo, **escritas por nós**, com regras (não história) e "cabe em conteúdo como…" com 3 exemplos do nosso gênero.

### 6.2 `visual_plan/1` (no clip.json) — generaliza `split_cards/1` sem quebrar
```jsonc
"visual_plan": {
  "pack": "papel-meio-tom@1", "slot": "split",
  "items": [
    {"id": "v1", "say": null, "kind": "card", "eyebrow": "SHANNON BRIGGS", "title": "BRIGGS' WIFE IN JAPAN",
     "need": "quem", "fallback": "card"},
    {"id": "v2", "say": "took her the third", "kind": "counter", "from": 3, "to": 5, "eyebrow": "TRIPS WITH HER"},
    {"id": "v3", "say": "seen how the women were", "kind": "scene", "need": "abstrato",
     "metafora": "a mala dele trancada por um cadeado em forma de aliança",
     "elementos": ["papel_rasgado:vermelho", "prop:mala", "prop:cadeado_alianca", "recorte_meio_tom:<foto liberada?>"],
     "montagem": ["papel_rasgado", "prop:mala", "prop:cadeado_alianca"], "emocao": "humor",
     "r9": "ok", "fallback": {"kind": "quote", "title": "HOW THE WOMEN WERE"}}
  ]
}
```
`split_cards/1` passa a ser um `visual_plan` com `pack: "cartao-escuro@1"` e motor `ass` (compatível com os `cards.json` existentes). `quote` continua exigindo fala literal [E].

---

## 7. Árvore de decisão: conteúdo → estilo

Entrada: `beats/1` [FALTA], gerado por código a partir do roteiro tocado: para cada frase, a **necessidade visual** (`quem`, `numero`, `lugar_ou_era`, `citacao`, `acao_fisica`, `abstrato`, `emocao`) usando o que já existe (`_pessoas.json`, features H/P/Q, regex de número/citação [E]); o Claude só rotula o que o código deixou como `abstrato`. Mais o **inventário de ativos** (foto liberada? vídeo com direitos e crop sem logo?).

```
0. Compliance primeiro
   └─ o trecho mostraria o convidado/host em desvantagem (apanhando, perdendo, briga)?  → só texto/abstrato; nada figurativo (regra 9)
1. Há vídeo real do fato, com direitos aceitáveis e crop sem logo?          → split-video (N1); N2: anotação estilo telestrator por cima
2. Pessoa famosa nomeada com foto liberada?
   ├─ 1 pessoa, foto atual                                                  → split de fotos (N1, padrão)
   └─ 2+ pessoas, ou "outra época" (anos 70–90), ou foto fraca/pequena      → papel meio-tom (N3): recortes meio-tom + papel de cor por emoção
3. Número/recorde é o centro ("50 of 51", "10 guys", "3 trips")?            → contador/carimbo: split-cards (N1) → pack dossiê (N2)
4. É citação/diálogo ("she said…")?                                         → quote card (N1) → balão/carimbo (N2); texto sempre literal
5. Anedota sem imagem possível (C14: Japão, esposa)?                        → split-cards (N1) → papel meio-tom com PROPS nossos (N3), sem pessoa real
6. Ação física narrada sem vídeo (golpe, nocaute)?                          → N2 tipográfico com impacto (comicText, shake) sem figura; N3 só depois de A/B
7. Ideia abstrata/emoção (arrependimento, lição)?                           → tipografia cinética sóbria (pack swiss) ou papel meio-tom com 1 metáfora (gbro Gate 1)
Desempates: (a) qual responde à pergunta do espectador frio "quem/o quê?" nos 3 s; (b) menor risco de compliance; (c) menor custo;
(d) a variável do A/B: o mesmo corte sai em N1 (controle) e no estilo (variante), nunca dois estilos novos ao mesmo tempo.
```
Critérios medíveis do estilo escolhido: cobre >= 80% das frases com necessidade ≠ nenhuma; 0 frase `quem` sem resposta nos 3 s; nenhum item figurativo em frase com `r9 != ok`.

---

## 8. A cadeia de pensamento em estágios (G = portão humano)

Cada estágio: **pergunta-guia** · entrada → **saída** · quem · portão · aceitação medível · falha típica.

**E0. A campanha está codificada?**
"Quais regras o clipe nunca pode quebrar?" · `REGRAS.md` → **`policy.json`** [FALTA] · humano + Claude, uma vez por campanha · revisão humana · todos os 13 requisitos mapeados para checagem ou para item manual do checklist · falha: regra só em prosa (a marca d'água já esteve ausente no `make_clip.py` [E]).

**E1. Qual momento vale 10 mil views?**
units → **`runs/<id>/moments.json`** (`moments/1`) [EXISTE] · código (heurística) + LLM (método C) · **G1: julgamento cego** (nota do usuário em `rotulos.jsonl`) · nota >= 2 · falha: escolher pela métrica, não pela história [E: pre-mortem 6].

**E2. Qual história esse momento conta, em que ordem?**
moment → **`cuts/C##/_fontes/clip-<v>.json`** (`parts`: hook/setup/tension/payoff) [EXISTE] · Claude propõe, `core/contracts.py` valida · — · 15–60 s, hook literal <= 3,5 s, sem unidade repetida [E] · falha: cold open sem dono.

**E3. Um estranho entende em 3 s, sem som e sem contexto?**
clip.json → **`_fontes/preflight.md`** [EXISTE] · código (achados) + `/clip-preflight` (7 perguntas) · **G2: PASSA** · 0 ERRO; 7 respostas sem incerteza · falha: C22 "him" ambíguo [E].

**E4. O que o espectador precisa VER em cada frase?** [FALTA]
roteiro tocado → **`_fontes/beats.json`** (`beats/1`: frase, tempo final, necessidade visual, r9) · código + Claude só para `abstrato` · — · 100% das frases rotuladas; toda frase `quem` nos 3 s tem resposta prevista · falha: C14 caiu em foto genérica porque ninguém perguntou isso antes [E].

**E5. Que material real e liberado temos?** [PARCIAL]
beats + `assets/` + externos → **`_fontes/inventario.json`** (por necessidade: fotos via `assets-find`, vídeo com `rights`/`logo_boxes`, elementos do pack) · código (`assets-find`, `assets-check` [EXISTE]) + humano olhando contact sheet de vídeo · — · todo ativo com licença conhecida, `ia_gerado=false`, sem logo no crop · falha: abertura com plano aberto e Budweiser (C22 [E]).

**E6. Qual estilo serve a este conteúdo?** [FALTA]
beats + inventário + packs → **`style_choice`** no clip.json (`{pack, nivel, razao, ramo_da_arvore}`) · código sugere pela árvore §7, Claude justifica · entra no G3 · ramo registrado; nível <= o permitido pelo momento (N3 só com nota >= 2) · falha: estilo escolhido por gosto, sem ramo.

**E7. Qual é a ideia visual de cada beat? (tratamento)** [FALTA]
beats + pack → **`_fontes/tratamento.md`** (formato Gate 1 do gbro por item: sentido, emoção, 1 proposição, 3–6 elementos, cor, ordem de montagem; mais "3 estruturas candidatas e a escolhida" do lemo) · Claude · **G3: tratamento aprovado (só texto, barato)** · cada item com 1 metáfora e <= 6 elementos; nenhum elemento sem fonte liberada; nenhuma pessoa real animada · falha: metáfora que não se lê em 1 s; mais de uma ideia por item.

**E8. O plano respeita as regras antes de gastar render?** [PARCIAL]
tratamento → **`visual_plan`** no clip.json + **`_fontes/<receita>-<v>.motion.json`** (`motion/1`) · código (compilador + `compliance` + pré-voo estendido) · ERRO bloqueia · 0 ERRO (`menciona_ia`, `marca_no_texto`, `japones` [EXISTE]; `pessoa_real_animada`, `item_sem_say`, `item_curto`, `texto_sobre_rosto`, `podcast_visivel_baixo` [FALTA]) · falha: citação reescrita (regra 9).

**E9. Os quadros-chave funcionam? (storyboard desenhado)** [FALTA]
motion + pack → **`_fontes/<receita>-<v>.storyboard.jpg`** (1 still por item, já com podcast em cima, legenda e marca d'água) via `engine.stills()` · motor · **G4: storyboard aprovado** · auditoria de texto e de áreas (§3.4 item 4) sem FAIL; stills custam < 25% do render [E: meta do item 6 do plano anterior] · falha: cartão cobrindo legenda; texto pequeno no celular.

**E10. Render e composição**
motion + pack + sprites → overlay (WebM alpha ou metade de baixo) → **`cuts/C##/<receita>-<v>.mp4`** + `.md` · motor + `graph`/`render` [EXISTE p/ N1] · — · duração exata ao quadro; render repetido = mesmo sha1 de quadros; motor falhou → nível abaixo com AVISO · falha: Chrome sem tela trava o lote (R7 [E]).

**E11. Está bom de verdade? (QA)**
MP4 → **`_fontes/<receita>-<v>.score.json`** (`clipscore/1` [EXISTE], com `visual_events` lidos do `motion`) + **`_fontes/<receita>-<v>.revisao.md`** [FALTA] · código + **revisor frio** (subagente que só vê contact sheet, stills, palavras com tempo e o público; nota 1–10 em gancho 3 s, leitura a 360 px, movimento, variedade, composição, sincronia; 3 piores problemas com tempo) [método take-one E] · — · 0 ERRO; `first_word_s` <= 0,3; TP <= -1,0; LUFS -14 ±1; gap visual <= 4,5 s; revisor >= 7 em todos os eixos [H: barra inicial; take-one usa 8]; no máximo 2 rodadas, depois entrega com a nota · falha: o autor dar nota a si mesmo [E: take-one "the maker scores its own work too high"].

**E12. O post está pronto e conforme?**
MP4 + score → `.md` (título, `#DoubleCoverage`, CTA de opinião, crédito) [EXISTE] + thumbnail · código + humano · **G5: publicar** · checklist do `REGRAS.md` 100%; link no Content Rewards <= 30 min · falha: thumbnail repetida (regra 13).

**E13. O que aprendemos?** [PARCIAL]
views D+1/D+7 → **`avaliacao/publicados.csv`** com `receita_versao, pack@versao, nivel, ramo_arvore, variavel_testada, score_json` · humano registra, código cruza (`clip-score --all`) · — · 1 variável por post; um pack vira padrão de um ramo só com >= 3 posts e views >= 1,5x a mediana do controle [H]; sai do ramo com 3 abaixo · falha: A/B confundido (C01 mudou layout E título [E]).

### 8.1 Dependências (Analyze Logical Flow)
```
E0 ─► E1 ─► E2 ─► E3 ─┬─► E4 ─► E5 ─► E6 ─► E7 ─► E8 ─► E9 ─► E10 ─► E11 ─► E12 ─► E13
                      │                                      ▲                       │
                      └── E3 reprova → volta a E2            └ E9 reprova → E7      └► priors de E6
```
- **E3 antes de E4–E7, sempre.** Estilo em cima de roteiro confuso é retrabalho caro (C22 foi crítica de compreensão, não de estética [E]).
- **E4 é o elo que faltava** entre "roteiro aprovado" e "estilo". Sem ele, a escolha de estilo e o plano visual voltam a ser prompt solto.
- **E8 (código) antes de E9 (humano)**: o humano não perde tempo vendo storyboard que a compliance reprovaria.
- **Portões graduam:** para um pack novo, G3 e G4 separados. Depois de 3 clipes do pack aprovados no G4 sem nota, G3 funde no G4 (o humano decide num ponto só, lição L15 [E]). G1, G2 e G5 nunca saem.
- O que pode rodar em paralelo: nada pesado (CPU de 4 núcleos, princípio 7 [E]); E5 (inventário) pode começar junto com E4.

### 8.2 Onde mora o determinismo, onde entra o Claude, onde entra o humano
- **Código (zero tokens):** E0 validação, E1 heurística, E2 validação, E3 achados, E4 (exceto `abstrato`), E5, E6 sugestão, E8, E9 stills, E10, E11 score, E12 `.md`.
- **Claude (tokens, saída sempre em contrato validado):** E1 método C, E2 `parts`, E3 leitura fria, E4 rótulo `abstrato`, E6 justificativa, E7 tratamento, E11 revisor frio (subagente separado).
- **Humano:** G1 (cego), G2 (PASSA), G3 (tratamento), G4 (storyboard), G5 (publicar) e o registro de views.
- **Nada gerado por IA na saída:** o Claude escreve texto de plano e código de desenho; toda imagem vem de ativo liberado ou é forma vetorial desenhada por código; nenhuma voz, música ou imagem sai de modelo.

---

## 9. Plano de implementação em fatias (não implementado)

Regra geral (igual ao plano anterior [E]): funções puras testáveis, escrita atômica, contrato com `schema`, comando em `factories/cli.py`, suíte verde (`app/run.py test`), seção curta no `ARCHITECTURE.md`, clipes entregues nunca sobrescritos (versão nova).

| Fatia | O que | Arquivos | Aceitação |
|---|---|---|---|
| **0. Decisões** | Reach sobre animação por código; regra "pessoa real não anima"; `podcast_visivel_min`; OK para fontes livres em `assets/fontes/` | `REGRAS.md` (pendências) | respostas registradas; sem elas, N3 não vai para publicação (só laboratório) |
| **1. Política + pack de pacote existente** (P) | `policy.json`; `stylepack/1` + validador; descoberta `app/editing/styles/`; converter o visual do `split-cards` em pack `cartao-escuro@1` (sem visual novo) | `app/editing/styles/cartao-escuro/{style.json,STYLE.md}`, `app/editing/stylepack.py`, `Campanhas/.../policy.json`, `app/tests/test_stylepack.py` | `render` do C14 `split-cards` com pack = filtro idêntico byte a byte ao atual (golden); `styles` lista 1 pack |
| **2. `visual_plan/1` + `beats/1`** (M) | generalizar `split_cards/1` (compatível); derivar `beats.json` por código | `app/editing/cards.py` → `visual_plan.py`, `app/editing/beats.py`, `preflight.py` (achados novos), testes | os `cards.json` do C14 validam como `visual_plan`; `beats.json` do C14 marca "she" sem dono no 1º item e C22 "him" como ambíguo (casos reais) |
| **3. Motor HyperFrames** (M) | promover `labs/hf-teste/build_overlay.py` a adapter com a interface §3.3; `stills()`; fallback para `ass` | `app/editing/engines/{__init__,ass,hyperframes}.py`, `app/editing/motion.py` (compilador `motion/1`), templates do `cartao-escuro` em HF | C22 overlay reproduz `labs/split-video-b-hyperframes.mp4` (SSIM >= 0,98 [H] nos stills); 2 renders = mesmo sha1 de quadros; sem Chrome → sai em ASS com AVISO |
| **4. Storyboard + QA** (P/M) | E9 (stills + sheet), auditoria de texto/áreas, `clip-score` lendo eventos do `motion`, brief do revisor frio | `app/editing/storyboard.py`, `scorecard.py`, `.claude/skills/clip-estilo/SKILL.md` (orquestra E4–E11), `docs/skills/*.md` (as 5 tabelas do §5) | storyboard do C14 em < 25% do tempo de render; revisor frio devolve nota por eixo em arquivo |
| **5. Elementos + bake** (M) | `element/1` sobre o manifesto; bake meio-tom/rasgo/sombra/keyline (numpy+ffmpeg); props SVG próprios (mala, cadeado, passaporte, luva sem marca) | `app/factories/assets/manifest.py` (campos), `app/editing/bake.py`, `assets/elementos/...` | 2 bakes do mesmo elemento = mesmo sha1; `assets-check` recusa elemento com `ia_gerado` desconhecido ou `pessoa_real` com `rig` |
| **6. Primeiro estilo N3: `papel-meio-tom@1`** (G) | pack + templates HF + prova; tratamento e plano do C14 | `app/editing/styles/papel-meio-tom/...`, `cuts/C14/_fontes/clip-b.json` | `style-check` verde; C14 `split-collage-a` com 0 ERRO, gap visual <= 4,5 s, LUFS -14 ±1, revisor frio >= 7; custo de render medido e gravado no pack; postado como variante única contra `split-cards-a` (`variavel_testada = "estilo"`) |
| **7. Gatilho, não agenda** | motor canvas (claude-animation), pack "dossiê" (carimbo/contador), anotação telestrator no `split-video` | — | só se o pack N3 empatar ou ganhar do controle em >= 3 posts, ou se o HF passar de 10x tempo real |

**Ordem e por quê:** 1 e 2 dão o esqueleto sem risco visual (golden prova que nada mudou); 3 reaproveita o que já foi provado em labs; 4 põe os portões antes de existir estilo caro; 5 e 6 são o avançado. Fazer 6 antes de 1–4 repetiria o C22: um script lindo e não replicável.

---

## 10. Assess Alignment with Goals (10.000 views + regras)

| Meta | O processo ajuda? | Onde | Risco que sobra |
|---|---|---|---|
| 10 mil views | indireto: o estilo é variante testada, não aposta | E6, E13 | **[E]** nada mostra ainda que estilo move views; o melhor clipe é ~600. Conta/nicho/horário podem pesar mais (R1 [E]) |
| Regra 3 (marca d'água) | sim | composição fixa no núcleo; auditoria de área em E9 | — |
| Regra 9 (imagem negativa) | sim | E0 ramo 0, `r9` por item, pessoa real não anima | metáfora de humor lida como deboche: G3 humano |
| Regra 11 (sem IA) | sim no que controlamos | §5 e `ia_gerado=false` obrigatório | **interpretação do aprovador** sobre animação por código: pendência Reach |
| Regra 12 (logos) | sim | elementos sem marca, crop com `logo_boxes`, `marca_no_texto` | props desenhados lembrarem marca (ex.: luva) → lint de nomes + olho no G4 |
| Regra 13 (thumbnail/japonês) | parcial | `japones` [E]; thumbnail ainda manual | thumbnail repetida entre variantes |
| Volume de posts | risco | N3 custa G | mitigado: N3 só como variante de momento nota >= 2; N1 continua saindo sempre |

---

## 11. Critique and Refine (o que mudei depois de criticar o primeiro rascunho)

1. **Rascunho:** "estilo escolhido logo depois do momento". **Crítica:** escolher estilo antes do pré-voo repete o C22 (estética sobre roteiro confuso). **Refino:** estilo só depois de E3, e E4 (necessidade visual) entre os dois.
2. **Rascunho:** usar o take-one como orquestrador por clipe. **Crítica:** 0,4–0,7 M tokens por filme [E] e um fluxo de conversa próprio (pitch, rota paga) não cabem em lote de clipes. **Refino:** take-one entra uma vez por estilo (para desenhar e provar o pack) e como modelo de portões/revisor.
3. **Rascunho:** copiar o `STYLE.md` do `vintage-collage` como pack. **Crítica:** CC BY-NC 4.0 [E] e o clipping é pago. **Refino:** pack escrito por nós; linhagem citada; só código MIT reaproveitado.
4. **Rascunho:** gbro com Gate 2 por imagem "própria". **Crítica:** o Gate 2 é image_gen; qualquer imagem de modelo viola a regra 11. **Refino:** do gbro fica só o método (Gate 1, spec, ordem de montagem, QA).
5. **Rascunho:** personagens animados (rig) para dramatizar a história. **Crítica:** animar o Briggs ou o Foreman inventa gesto que não aconteceu (regra 9) e se parece com deepfake (regra 11). **Refino:** regra dura "pessoa real só como recorte estático"; rig só para props.
6. **Rascunho:** registro central de plugins. **Crítica:** YAGNI; as receitas já funcionam por pasta [E]. **Refino:** descoberta por pasta + `style-check`.
7. **Rascunho:** humano em 5 portões em todo clipe. **Crítica:** a lição L15 [E] é decidir num ponto só; 5 portões matam o volume. **Refino:** graduação: G3 funde no G4 quando o pack amadurece.
8. **Rascunho:** B-roll em tela cheia substituindo o podcast. **Crítica [H]:** o aprovador quer ver o podcast; tela cheia desenhada parece "vídeo de IA". **Refino:** `podcast_visivel_min` na política, a confirmar com o usuário.

---

## 12. Pendências para o usuário
1. Perguntar à Reach se animação e colagem desenhadas por código (sem imagem, voz ou vídeo de modelo) são aceitas (regra 11). Sem essa resposta, o N3 fica só no laboratório.
2. Aprovar as regras novas: "pessoa real nunca animada" e "podcast visível em >= 60%" (o valor 60% é palpite meu).
3. OK para fontes livres (OFL) em `assets/fontes/` (o pack precisa de arquivo de fonte com licença).
4. Escolher o 1º estilo N3 (proposta: papel meio-tom no C14, contra o `split-cards-a` já pronto).
5. Nada instalado. O N3 em canvas (claude-animation) exigiria `npm install @napi-rs/canvas`; o lemo, `setup.sh deps`. Nenhum dos dois é necessário até a fatia 7.
