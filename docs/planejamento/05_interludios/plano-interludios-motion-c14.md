# Plano: interlúdios de motion sobre a STANDARD (C14 "Japan wife never alone") e catálogo reutilizável

Revisor/planejador Opus · 2026-11-30 · só plano, nada implementado. Método: skill `elicitacao` (Red Team, Pre-mortem, Round Table, Escape Room/80-20).
Marcação: **[V]** = verificado em código/dado (com o local); **[H]** = hipótese, a confirmar.
Status: **LAB**. Não postar até a Reach responder sobre a regra 11 (mesmo status da `advanced-papel`).

---

## 0. Resumo em 12 linhas
1. Dá para fazer, e o C14 tem as três janelas naturais para isso: o gancho já é o Briggs falando nos primeiros 2,87 s (cold open), seguido de ~2 s de áudio sem palavra alinhada, e há duas falas narrativas (a viagem e "how the women were") em que o rosto não acrescenta nada.
2. **O áudio nunca para.** O interlúdio é imagem por cima da fala contínua, e a legenda segue por cima dele. Não há pausa: pausa vira tempo morto, quebra os 235 palavras/min e complica a Timeline.
3. São 3 interlúdios no MVP: **I1 `title-slam`** (2,87–4,93 s), **I2 `map-hop` USA→JAPAN** (8,67–10,67 s) e **I3 `speech-bubbles`** (14,95–16,80 s). Juntos somam 5,9 s de 24,2 s, e o podcast fica visível 76% do tempo (o mínimo é 60%).
4. O payoff ("you're never coming here again without me", 17,5–18,9 s) e a reação ("what?") ficam **no rosto**. Interlúdio nunca cobre gancho nem payoff.
5. A marca d'água fica protegida pela estrutura: o grafo compõe o overlay **antes** da marca d'água, da barra e do ASS [V `graph.py` L135-144, L168]. Nenhum interlúdio consegue cobri-la. O que pode falhar é o **contraste** dela sobre o fundo do interlúdio.
6. O C23 é reutilizável **em parte**. O runtime do HyperFrames, os helpers de animação e uns 12 elementos servem. O `build_html` (mesa sempre na metade de baixo), o `resolve` (ids e textos do C23 fixos no código), a paleta fixa e as fontes de `C:\Windows\Fonts` estão acoplados ao C23 [V].
7. Arquitetura proposta: uma factory nova, **`app/factories/motion/`**, dona do runtime HF, dos style packs, da biblioteca de elementos e do **catálogo de interlúdios** (`catalog/<tipo>/interlude.json` + gerador puro). A `edit` importa dela, o que a regra `cli -> factories -> core` permite.
8. Contratos: `interludes/1` no clip.json (âncora em `say`/emenda, nunca em segundos soltos), `interlude-type/1` por tipo do catálogo e `stylepack/1` com **tokens** (cor, tipo, movimento, zonas seguras, sons).
9. Render **por interlúdio**, com cache por sha1(tipo, versão, params, pack, quadros, versão do HF): reaproveita entre clipes e evita renderizar 28 s de overlay como no C23 (195 s [V `overlay.json`]).
10. O pré-voo ganha ERROS próprios: `interludio_cobre_payoff`, `interludio_longo`, `podcast_visivel_min`, `interludio_texto`, `motivo_proibido`, `rotulo_nao_ingles` e `interludio_sem_ancora`. O ERRO `elemento_cobre_rosto` do C23 **não** se aplica a interlúdios de tela cheia [V `preflight.py` L358-377]: eles têm regra própria.
11. O MVP vem em 6 fatias. A primeira termina com um teste verde e a F3 já entrega um MP4 (`standard-interludes-a.mp4` com I1). Máquina: ~3-4 min no primeiro render, ~30-60 s com cache [H].
12. Ficam para depois: globo/satélite, figuras humanas, refatorar o `hf_elements` para tokens, o 2º pack e interlúdios no `split`.

---

## 1. Leitura do C14 real

### 1.1 O corte atual [V `cuts/C14/_fontes/clip-a.json`, receita `standard-cards`, speed 1,15]
| trecho | origem (s) | final (s) | fala |
|---|---|---|---|
| seg0 (cold open) | 1551,662–1554,960 | 0,00–2,87 | "They was telling her, they was like, yo, can we please have him?" |
| seg1 | 1526,950–1532,368 | 2,87–7,58 | "Fortunately, [~2,2 s sem palavra alinhada] for me, my wife went with me." |
| seg2 | 1536,581–1549,895 | 7,58–19,16 | "She told me because I had went maybe twice to Japan and then I took her the third, fourth, and fifth time because when she came with me and she seen how the women were, she told me, she said, you're never coming here again without me." |
| seg3 | 1555,205–1556,411 | 19,16–20,21 | "And she was like, what?" |
| seg4 | 1560,010–1564,584 | 20,21–24,18 | "Never. And I never was able, she never let me go. Never let me go back to Japan by myself, man." |

Palavras-âncora em tempo final, calculadas por final = offset + (origem − início do trecho)/1,15 com as palavras alinhadas:

| frase | origem | final |
|---|---|---|
| "him?" | 1554,72 | 2,66 |
| "Fortunately," | 1526,95 | 2,87 |
| "for me" | 1529,47 | 5,06 |
| "my wife" | 1531,40 | 6,74 |
| "She told me" | 1536,66 | 7,65 |
| "went maybe twice" | 1537,96 | 8,78 |
| "Japan" | 1539,14 | 9,80 |
| "took her" | 1540,70 | 11,16 |
| "third" / "fourth" / "fifth" | 1541,08 / 1541,48 / 1542,05 | 11,49 / 11,84 / 12,34 |
| "seen how the women were" | 1545,17–1546,3 | 15,05–16,0 |
| "she told me, she said" | 1547,25 | 16,86 |
| "never coming here" | 1548,15 | 17,64 |
| "what?" | 1556,03 | 19,88 |
| "Never let me go back to Japan" | 1562,51 | 22,38 |

**Achado [V]:** entre "Fortunately" (1526,95) e "for" (1529,47) o áudio tem energia de −22 a −28 dBFS sem palavra alinhada (medido no `episodio.wav`, janelas de 0,13 s). O Whisper não transcreveu esse trecho. Pode ser risada, fala cruzada ou um "fortunately" arrastado **[H: ouvir 1527,0–1529,5 antes da F3]**. São ~2,1 s finais de "tempo visual morto": o melhor lugar do clipe para o primeiro interlúdio.

### 1.2 Decisão sobre o áudio: contínuo, sem pausa
- **O áudio nunca é cortado nem pausado pelo interlúdio.** O interlúdio é uma camada de imagem sobre a linha concatenada, e a legenda ASS segue por cima (o grafo põe o ASS depois do overlay [V `graph.py` L168]).
- Por quê:
  - Pausa = silêncio no meio da história, e silêncio na timeline de Shorts é swipe.
  - A Timeline (`timeline.py`) e o snap de emendas assumem áudio contínuo. Inserir buraco exige versão nova de contrato e mexe nos goldens.
  - Quem assiste sem som continua acompanhando pela legenda.
  - Sem pausa não surge emenda nova, então o `emenda_em_fala` não piora.
- Regra de colocação:
  - O interlúdio cobre **narração**, nunca **reação nem punchline**.
  - Ele começa numa emenda ou numa fronteira de palavra e volta ao vídeo 0,1 s antes da 1ª palavra da frase que precisa de rosto.

### 1.3 Linha do tempo proposta (0–24,18 s, final, 30 fps)
| t (s) | quadro | camada visível | áudio por baixo | por quê |
|---|---|---|---|---|
| 0,00–2,87 | 0–86 | **STANDARD** (rosto do Briggs) + hook ASS "THEY ASKED HIS WIFE: / “CAN WE HAVE HIM?”" (encurtar para 0,1–2,70 s) | cold open "…can we please have him?" | os 3 s iniciais são rosto + citação: o gancho já funciona [V `score.json`: `hook_features: citacao`] |
| **2,87–4,93** | 86–148 | **I1 `title-slam`**: "SHANNON BRIGGS" / "FORMER HEAVYWEIGHT CHAMP" → "FIGHTING IN JAPAN" | "Fortunately," + ~2 s sem palavra | corta para a animação **na emenda** seg0→seg1, o que esconde o jump cut. Resolve o "him" do gancho (quem é) antes da 1ª frase com "my wife" |
| 4,93–8,67 | 148–260 | STANDARD | "for me, my wife went with me. She told me because I had…" | "my wife" é dito olhando para a câmera: rosto |
| **8,67–10,67** | 260–320 | **I2 `map-hop`**: mapa vetorial em papel, arco USA→JAPAN, avião pousa no "Japan" (9,80 s), contador de viagens "×2" | "went maybe twice to Japan and then I" | a fala é geografia pura e o mapa carrega a informação "2 viagens" |
| 10,67–14,95 | 320–448 | STANDARD + cartão ASS `counter` "TRIPS WITH HER 3→5" (de 11,10 a 14,9) | "took her the third, fourth, and fifth time because when she came with me and" | o contador fica sobre o rosto (o contraste solo ×2 → com ela 3-4-5 é o setup do payoff) |
| **14,95–16,80** | 448–504 | **I3 `speech-bubbles`**: 3 balões entram em sequência, sem rostos e sem figuras. O principal traz a citação **literal** do gancho "CAN WE PLEASE HAVE HIM?", mais "!!" e "?!", e um selo de alianças "HIS WIFE" (elemento `aliancas` do C23) | "she seen how the women were," (+ respiração até 16,86) | "how the women were" é abstrato: o callback da citação mostra o que elas faziam sem retratar ninguém |
| 16,80–24,18 | 504–725 | STANDARD + cartões ASS: `quote` "NEVER COMING HERE AGAIN WITHOUT ME" (17,5–20,2) e `card` "NO SOLO TRIPS" (20,3–24,2) | payoff + "what?" + "Never let me go back to Japan by myself" | **payoff e reação no rosto**, e o fim também |

- Totais: 3 interlúdios, 2,07 + 2,00 + 1,85 = **5,92 s** (24% do clipe). Podcast visível em **76%**.
- Maior intervalo visual: ~4,3 s (10,67→14,95) [H: o clip-score confirma].
- **Legenda:** sempre visível, nas posições da receita `standard` (`margin_v` 520, faixa ≈ y 1180–1460). Todo tipo do catálogo reserva essa faixa sem texto próprio (zona `legenda` do pack).
- **Marca d'água:** sempre por cima (ordem do grafo). Zona [20,100,350,275] [V `style.json`]. O logo tem caixa real 36,114–335,259 e é bimodal (preto e branco, luminância p10 18 / p90 253) [V, medido no PNG]. Por isso o interlúdio põe uma **placa média** (cinza-kraft ~50%) atrás da zona ou mantém o fundo com luminância entre 70 e 180 ali. O pré-voo mede isso no still (AVISO `marca_dagua_contraste`).
- **Cartões ASS dentro de janela de interlúdio:** descartados automaticamente, com AVISO `card_em_interludio`. Na receita nova os cartões 1-3 e 5 do `cards.json` atual saem e ficam só `counter`, `quote` e o card final.

---

## 2. Os interlúdios propostos

| | I1 `title-slam` | I2 `map-hop` | I3 `speech-bubbles` |
|---|---|---|---|
| duração | 2,07 s (62 q) | 2,00 s (60 q) | 1,85 s (56 q) |
| âncora | início = emenda 0 (`{"seam": 0}`); fim = `say:"for me"`, lead 0,13 | início `say:"went maybe twice"`, lead 0,10; pouso do avião `land_say:"japan"`; fim = início + 2,0 | início `say:"seen how the women"`, lead 0,10; fim `say:"she told me, she said"`, lead 0,06 |
| o que aparece | fundo de papel tela cheia; folha rasgada amarela entra com slap; "SHANNON BRIGGS" em letras grandes (ArialBlack); etiqueta datilografada "FORMER HEAVYWEIGHT CHAMP"; no 1,2 s um carimbo "FIGHTING IN JAPAN" pousa (thud) | mapa-múndi vetorial recortado (Pacífico ao centro, EUA à direita, Japão à esquerda); pinos "USA" e "JAPAN" em etiquetas; arco tracejado desenha (draw-on 0,9 s), o avião (`aviao_jato` adaptado a caminho SVG) segue o arco e pousa no "Japan"; contador "TRIPS ×2" com 2 marcas de giz | papel liso, 3 balões recortados entram em sequência (0,0 / 0,35 / 0,7 s) e encostam uns nos outros; o maior traz "CAN WE PLEASE HAVE HIM?", os outros "!!" e "?!"; selo de alianças com a fita "HIS WIFE" pousa por último |
| código vs asset | 100% código (CSS/SVG + GSAP), reusa `folha_rasgada`, `etiqueta_texto` e `carimbo` | geometria **Natural Earth 110m admin-0 (domínio público)**, pré-projetada uma vez em Python puro para `motion/assets/geo/world_110m.svgpaths.json` (+ `.meta.json` com licença e sha1). Sem tiles, sem rede e sem satélite; o resto é código | 100% código; reusa `aliancas`, `fita_adesiva` e `torn()` |
| entrada | `rasgo_transicao` kraft de baixo para cima (0,2 s, tela cheia) | whip da direita (0,22 s) | rasgo amarelo da esquerda para a direita |
| saída | whip para a esquerda revelando o vídeo (0,2 s) | rasgo para cima | corte seco no "she told me" (o payoff ganha impacto com o corte seco) |
| SFX (`sfx_bus`, DSP) | `tape_rip` na entrada, `type_key` (máx. 10), `thud` −8 dB no carimbo | `whoosh_longo` −14 dB no avião, `pop` no pouso, `marker` no contador | `pop` −16 dB por balão (3), `tape_rip` no selo |
| compliance | "K-1" **não** vai na tela (é organização/marca: ver decisão D3); só inglês | rótulos só em A–Z ("JAPAN", "USA"); **proibido** kana/kanji, bandeira do sol nascente, torii, gueixa, quimono, cerejeira; sem bandeiras (evita leitura nacionalista); mapa sem fronteiras disputadas em destaque (só contorno de costa) | **sem silhuetas nem rostos de mulheres**; sem corações, lábios ou nada que sexualize; texto do balão principal = fala **literal** do clipe (regra do `quote`); a esposa só aparece como alianças + "HIS WIFE" (pessoa real nunca desenhada) |

Interlúdio cortado de propósito: um I4 no fim ("NO SOLO TRIPS" em passaporte carimbado). O fim fica no rosto e com o cartão ASS. Final em animação perde a risada e o "man" do Briggs.

---

## 3. Inventário do C23 (o que reaproveitar)

### 3.1 Reutilizável como está [V `hf_elements.py`, `advanced.py`, `sfx_bus.py`]
- **Helpers puros:** `q`, `rng` (semente por id), `vid`, `esc`, `torn` (borda rasgada), `wrap` (contrato de `.clip` do HF), `on2` (animação "em dois"), `enter` (slap, stamp, slide, drop, whip, draw_on, sobe), `shake` e `flash`.
- **Elementos:** `folha_rasgada` (sem o caso BALLING), `etiqueta_texto`, `risco_marcador`, `carimbo`, `fita_adesiva`, `cartao_anuncio`, `contador_rolo`, `aliancas`, `seta_marcador`, `rasgo_transicao` (base das transições de entrada/saída), `notas_voando`, `sol_meio_tom`, `mar_listras`, `skyline_rasgado`.
- **Runtime:** `advanced.hf()` (npx fixado, sem telemetria), `advanced.run()` (check + render webm alfa) e `write_project` (menos as fontes, ver abaixo).
- **Timeline e âncoras:** `advanced.anchor` + `resolve.find_phrase_played` (âncora por frase tocada, com ocorrência).
- **Som e legenda:** `sfx_bus` (10 sons por DSP + bus único, sem arquivo de terceiros) e `apply_caption_fixes`.
- **Composição:** `graph.build(overlay=...)` com `fps=30/speed` e `setpts*speed`, já genérico para qualquer layout, inclusive `standard` [V L135-139].

### 3.2 Acoplado (precisa generalizar) [V]
| onde | acoplamento | generalização |
|---|---|---|
| `advanced.build_html` L227 | `#stage` sempre desenha `mesa_papel` em [0,960,1080,1920]: assume `split-stage` | `build_composition(items, canvas, pack, background=None)`: a mesa vira item opcional |
| `advanced.resolve` L72-76, L113-124 | casos especiais por nome (`camera_mesa`, `zoom_furo`, `contador_rolo`), id `"b17-volta"` fixo no código | cada tipo declara seus eventos de som/quadros (`cues()`) e seus movimentos de cena; nada de id fixo |
| `hf_elements.folha_rasgada` L108 | string `"letras_resgate:BALLING:riscado"` | parâmetro `com: [{el, text, estado}]` |
| `hf_elements` L14 | paleta global `INK/PAPER/YEL/KRAFT/WHITE` | `tokens` do `stylepack` passados ao gerador (`ctx.cor("acento")`) |
| `advanced.FONTS` + `write_project` L275 | copia de `C:\Windows\Fonts` (amarrado à máquina; licença de publicação pendente) | `stylepack.tipografia` com arquivo + licença; fontes OFL dentro do pack |
| `advanced.ENTER_D`, `SOUND_DB` | tabelas do C23 dentro do motor | `stylepack.movimento` e `stylepack.som` |
| `hf_elements.RULER` L232 | régua de idade 18–45 fixa | parâmetros `de/ate/rotulos` |
| `hf_elements.palmeira` L330 | **bug**: `{"scaleX:-1;" if False else ""}` nunca espelha | corrigir quando portar |
| `advanced.validate` L156-159 | lista de nomes "permitidos sem gerador" | o catálogo responde `known(el)` |
| `preflight.advanced_findings` L358-377 | qualquer item `over` sobre o rosto > 0,5 s é ERRO; o `covered` só conta rasgo | interlúdio tela cheia não passa por aqui: regra própria (§4.5); `covered` soma as janelas de interlúdio |
| render do overlay | 1 webm do clipe inteiro (195 s para 27,9 s) [V] | 1 webm **por interlúdio**, com cache |

---

## 4. Arquitetura reutilizável

### 4.1 Onde fica: nova factory `app/factories/motion/`
```
app/factories/motion/
  factory.json        factory/1: nome motion, camada factories, comandos [interlude-list, interlude-proof]
  cli.py              register(sub): interlude-list (catálogo + params), interlude-proof (render das fixtures do catálogo -> stills)
  runtime.py          hf(), run(), write_project()   <- movidos de edit/advanced.py (sem mudar comportamento)
  elements.py         <- hf_elements.py movido; helpers + elementos; recebem ctx (tokens) com padrão = papel-meio-tom
  stylepack.py        load/validate stylepack/1 (tokens, zonas, som, fontes com licença)
  styles/papel-meio-tom/style.json   (+ _vendor/gsap.min.js)   <- movidos de edit/styles/
  interludes.py       resolve(interludes/1, words, tl) -> janelas em quadros; validate(); build(item, pack) -> html; cache_key()
  catalog/<tipo>/interlude.json      interlude-type/1
  catalog/<tipo>/gen.py              build(params, frames, ctx) -> (html, js, cues)  PURO
  catalog/<tipo>/proof.json          params de fixture + tempos dos stills
  assets/geo/world_110m.svgpaths.json (+ .meta.json: Natural Earth, domínio público, sha1)
```
- **Por que factory e não pasta dentro de `edit/`:** o catálogo tem comando próprio (`interlude-proof`), serve à `edit` e servirá ao futuro `agents/` (o planejador visual). A regra das camadas permite que a `edit` importe código de domínio da `motion` [V `ARCHITECTURE.md` L20-21]. A `motion` **nunca** importa a `edit`: é esse sentido único que obriga a mover `hf_elements`, o runtime e os `styles` (senão vira ciclo). O `advanced.py` fica na `edit` (é o plano do C23) e passa a importar `factories.motion`.
- Prova de não regressão da mudança: o `index.html` do C23, gerado antes e depois da mudança, tem o **mesmo sha1**. Os goldens `standard` e `c14_split_cards` ficam byte-idênticos.

### 4.2 Contrato `interludes/1` (no clip.json; conteúdo)
```jsonc
"interludes": {
  "schema": "interludes/1",
  "pack": "papel-meio-tom@1",
  "items": [
    {"id": "i1", "type": "title-slam@1",
     "start": {"seam": 0},                                  // ou {"say": "...", "occurrence": 1, "lead_s": 0.1} ou {"at_src": 1526.95}
     "end":   {"say": "for me", "lead_s": 0.13},            // ou {"dur_s": 2.0}
     "params": {"name": "SHANNON BRIGGS", "sub": "FORMER HEAVYWEIGHT CHAMP", "stamp": "FIGHTING IN JAPAN"},
     "in": "rasgo:kraft:baixo_cima", "out": "whip:esq",
     "r9": "ok", "fallback": {"kind": "card", "eyebrow": "SHANNON BRIGGS", "title": "FIGHTING IN JAPAN"}},
    {"id": "i2", "type": "map-hop@1", "start": {"say": "went maybe twice", "lead_s": 0.1}, "end": {"dur_s": 2.0},
     "params": {"from": "USA", "to": "JAPAN", "land_say": "japan", "counter": {"label": "TRIPS", "to": 2}}, "in": "whip:dir", "out": "rasgo:amarelo:baixo_cima",
     "r9": "ok", "fallback": {"kind": "card", "eyebrow": "HE WENT", "title": "TWICE TO JAPAN"}},
    {"id": "i3", "type": "speech-bubbles@1", "start": {"say": "seen how the women", "lead_s": 0.1}, "end": {"say": "she told me, she said", "lead_s": 0.06},
     "params": {"bubbles": [{"text": "CAN WE PLEASE HAVE HIM?", "quote_say": "can we please have him"}, {"text": "!!"}, {"text": "?!"}], "tag": {"el": "aliancas", "text": "HIS WIFE"}},
     "in": "rasgo:amarelo:esq_dir", "out": "corte", "r9": "ok", "fallback": {"kind": "quote", "eyebrow": "SHE SAW", "title": "HOW THE WOMEN WERE"}}
  ]
}
```
- Âncora só por frase, emenda ou tempo de origem. Nunca em segundos finais soltos: segue o princípio "IDs, nunca segundos".
- `fallback` é obrigatório. Se o motor falhar, o interlúdio vira cartão ASS e o clipe sai em N1.

### 4.3 Contrato `interlude-type/1` (catálogo; formato)
```jsonc
{"schema": "interlude-type/1", "type": "map-hop", "version": 1, "nivel": "N2",
 "dur_s": [1.6, 2.6], "area": "full", "respeita_zonas": ["marca_dagua", "legenda", "barra"],
 "params": {"from": {"tipo": "lugar", "enum_ref": "geo/lugares.json"}, "to": {"tipo": "lugar"},
            "land_say": {"tipo": "frase_tocada", "opcional": true}, "counter": {"tipo": "obj", "opcional": true}},
 "textos_de_tela": ["from", "to", "counter.label"],          // tudo isto passa por compliance (marca, IA, japonês, A-Z)
 "assets": [{"file": "assets/geo/world_110m.svgpaths.json", "licenca": "public-domain", "fonte": "Natural Earth"}],
 "cues": ["enter", "land", "count"], "sons_padrao": {"enter": "whoosh_longo", "land": "pop", "count": "marker"},
 "pessoa_real": false, "fallback_kind": "card"}
```
- O gerador `gen.build(params, frames, ctx)` é **puro**: devolve o html/js da composição e os cues em quadros relativos.
- O tempo absoluto quem põe é `interludes.resolve`, nunca o gerador.

### 4.4 `stylepack/1` com tokens (estende o `style.json` existente)
- `tokens.cor`: papéis, não hex soltos (`fundo`, `tinta`, `acento`, `acento2`, `papel`, `placa_marca`).
- `tokens.tipo`: `titulo`, `rotulo` e `numero`, com arquivo, licença, px mínimo e máximo de caracteres.
- `tokens.movimento`: presets `enter` e `exit` com duração e easing, mais `desenhos_por_segundo`.
- `tokens.transicoes` (rasgo, whip, corte) e `tokens.som` (cue → som do `sfx_bus` + ganho).
- `zonas` por receita, por exemplo `standard: {marca_dagua: [20,100,350,275], legenda: [0,1180,1080,1460], barra: [0,1890,1080,1920]}`.
- `motivos_proibidos`: lista que **soma** à política da campanha, nunca relaxa. Exemplos: `rising_sun`, `kanji`, `kana`, `torii`, `geisha`, `kimono`, `silhueta_feminina`, `coracao`, `labios`, `bandeira`.
- Os geradores só leem os tokens. Trocar o pack (por exemplo um futuro `tinta-escura@1`) muda o visual sem mexer em `gen.py`. É isso que prova que o catálogo é reutilizável.

### 4.5 Como o clip.json referencia e como o render usa
- **Receita nova `podcasts/standard-interludes`**: cópia independente da `standard-cards` (regra das receitas).
  - Acrescenta `"interludes": {"engine": "hyperframes", "max_each_s": 2.5, "min_gap_s": 3.0, "max_share": 0.30, "protect": ["hook", "payoff"]}`.
  - O hook dura 2,6 s para não invadir o I1.
- **`render.py`:**
  - Com `spec.interludes` e `recipe.interludes`, chama `motion.interludes.resolve`, depois `validate`.
  - Cada item renderiza com cache em `<campanha>/.cache/interludes/<sha1>.webm` (regenerável).
  - Depois chama `graph.build(..., interludes=[{file, start_final, frames}])`.
- **`graph.build`:**
  - Cada interlúdio vira uma entrada `-c:v libvpx-vp9 -i x.webm` (o decoder vem **antes** do `-i`, senão perde o alfa: risco R6 do plano C23).
  - Filtro de cada um: `[k:v]format=rgba,setpts=(PTS-STARTPTS)*speed+start_final*speed/TB`, depois `overlay=enable='between(t,a*speed,b*speed)':eof_action=pass`.
  - Tudo isso fica na mesma posição do overlay atual: depois do `[bg]`, antes da marca d'água.
  - Sem interlúdios, o filtro fica **byte-idêntico** (goldens).
- **Cartões ASS:** `cards.resolve` recebe as janelas e descarta o cartão que cai dentro de uma, com AVISO `card_em_interludio`.

### 4.6 Pré-voo (novos achados)
| código | nível | regra |
|---|---|---|
| `interludio_sem_ancora` | ERRO | `say`/`seam` não achado nas frases tocadas |
| `interludio_cobre_payoff` | ERRO | a janela intercepta o gancho (parte `hook` / primeiros 2,5 s) ou a última frase de payoff (`parts.payoff` ou a frase com o `quote` final) |
| `interludio_longo` | ERRO | > `max_each_s` (2,5 s) |
| `podcast_visivel_min` | ERRO | (duração − janelas − rasgos) / duração < 0,60 (reusa o código existente somando as janelas) |
| `interludio_texto` | ERRO | `compliance.text_findings` em todos os `textos_de_tela` + fallback (marca, IA, japonês) |
| `rotulo_nao_ingles` | ERRO | rótulo de mapa/balão fora de `[A-Z0-9 .,'!?&-]` |
| `motivo_proibido` | ERRO | params ou elemento citam item de `motivos_proibidos` |
| `quote_nao_literal` | ERRO | balão com `quote_say` que não está nas frases tocadas |
| `pessoa_real_animada` | ERRO | tipo com `pessoa_real: true` e movimento fora de deslizar/assentar |
| `asset_nao_liberado` | ERRO | asset do tipo sem `.meta.json` com licença conhecida |
| `interludio_colado` | AVISO | intervalo < 3,0 s entre dois interlúdios |
| `interludio_fora_de_fronteira` | AVISO | começa a mais de 0,15 s de uma emenda/fronteira de palavra |
| `card_em_interludio` | AVISO | cartão ASS descartado |
| `marca_dagua_contraste` | AVISO | luminância média do fundo do interlúdio na zona da marca d'água fora de 70–180 (no still do meio) |
| `render_lento` | AVISO | > 12x o tempo real |

O `preflight.md` ganha a tabela **"Interlúdios"** (t, tipo, textos de tela, fala por baixo), para o `/clip-preflight` ler o roteiro sabendo onde o rosto some.

### 4.7 Testes
- **Unit (`app/tests/test_interludes.py`):**
  - As âncoras do C14 caem nos quadros 86, 148, 260, 320, 448 e 504 (±1).
  - O `cache_key` é estável.
  - O ERRO dispara com: "K-1" se D3 = bloquear; kanji no rótulo; `quote_nao_literal`; janela de 3 s; janela sobre 0–2,5 s.
- **Golden de grafo:**
  - `standard` e `c14_split_cards` sem mudança.
  - `c14_interludes.filter.txt` novo, capturado na F3 e congelado.
- **Golden de HTML por tipo:** sha1 do `index.html` gerado a partir de `catalog/<tipo>/proof.json` (puro, roda em ms).
- **Quadros-chave:** o `interlude-proof` renderiza a fixture e extrai os stills em 25/50/90% para `catalog/<tipo>/proof/`. A comparação é por SSIM ≥ 0,995, porque o VP9 pode não ser bit-a-bit [H].
- **Arquitetura:** o `test_arquitetura.py` já pega `motion -> edit` (proibido).

### 4.8 Nível básico → avançado sem quebrar
- **N1:** standard + cartões ASS (o que existe). Se o motor falhar, o `fallback` de cada interlúdio vira cartão.
- **N2:** standard + interlúdios do catálogo (este plano).
- **N3:** `advanced-papel` (C23) passa a usar a `motion` por baixo e pode chamar interlúdios dentro do `visual_plan`, mais tarde.

### 4.9 MVP (C14) × depois
- **MVP:** factory `motion` com a mudança provada por sha1; `interludes/1`; 3 tipos (`title-slam`, `map-hop`, `speech-bubbles`); 2 transições (rasgo, whip); pré-voo; receita `standard-interludes`; um MP4.
- **Depois:**
  - Tipos `stat-counter`, `quote-card`, `before-after`, `timeline-jump` (régua do C23 parametrizada) e `stamp`.
  - Tokens dentro de todo o `elements.py`; 2º pack; interlúdios no `split`/`split-cards`; `interlude-list` com miniaturas.
  - O planejador (LLM) que propõe `interludes` a partir dos beats, devolvendo id de tipo e frase, nunca segundos.

---

## 5. Elicitação

### 5.1 Red Team (ataque) → Blue Team (defesa)
| # | ataque | V/H | defesa |
|---|---|---|---|
| R1 | O ERRO `elemento_cobre_rosto` reprova qualquer interlúdio de tela cheia, ou o pré-voo calcula a visibilidade errado | **V** (`preflight.py` L358-380) | caminho próprio para os interlúdios (§4.6); `covered` soma as janelas |
| R2 | Cartões ASS e o hook aparecem **por cima** do interlúdio (o ASS vem depois do overlay) | **V** (`graph.py` L168) | descartar cartões na janela; hook encurtado para 2,6 s; legenda fica por cima de propósito |
| R3 | Marca d'água preta e branca some num fundo creme ou escuro | **V** (logo bimodal) + H (o quanto some) | placa média atrás da zona; AVISO por still |
| R4 | "K-1" escrito é marca/organização (regra 12), e o `cards.json` atual já escreve "K-1 IN JAPAN" | **V** (K-1 não está em `marcas_bloqueadas.json`) | não escrever; decisão D3 |
| R5 | Mapa com motivo étnico (sol nascente, kanji, gueixa) ofende ou lê como estereótipo, o que pesa na regra 9 e na 13 | H | `motivos_proibidos` + `rotulo_nao_ingles` como ERRO; mapa só com contorno |
| R6 | "How the women were" retratado com figuras femininas = sexualização/estereótipo | H | balões sem figuras; só a citação literal |
| R7 | O que toca entre 1527 e 1529,5 é fala do Zach ou de uma 3ª pessoa: cobrir com título pode esconder quem fala | **V** (energia sem palavra) / H (o que é) | ouvir antes da F3; se for fala relevante do Zach, mover o I1 para 3,1 s ou cortar o trecho |
| R8 | Render por interlúdio paga o startup do Chrome 3 vezes (o `check` levou ~60 s no C23) | H | `check` só quando o cache falha; um projeto HF com N composições renderizadas em sequência, se o CLI permitir [H] |
| R9 | Mover `hf_elements`/`styles` quebra o C23 em silêncio | H | sha1 do `index.html` do C23 antes e depois (F1) |
| R10 | Animação de papel lida como "vídeo de IA" pela Reach (banimento permanente) | H, impacto catastrófico | LAB; podcast ≥ 75% visível; `overlay.json` como prova de origem; perguntar antes de postar |

### 5.2 Pre-mortem ("postamos e deu errado; por quê?")
1. **"O espectador saiu em 3,5 s":** o I1 entrou logo depois do gancho, e quem queria ver o Briggs viu um letreiro. Mitigação: I1 com no máximo 2,1 s e conteúdo que **responde** "quem é ele"; o A/B contra `standard-cards-a` decide [H].
2. **"Ninguém entendeu o mapa":** 2 s com arco + avião + contador é muita coisa. Mitigação: o contador entra só depois do pouso, com uma ideia por vez. Se o revisor frio não ler "2 trips", corta o contador.
3. **"A Reach reprovou: logo/marca":** "K-1" escrito. Mitigação: D3.
4. **"Comentários acusaram estereótipo":** mitigado pelos `motivos_proibidos`.
5. **"Virou código do C14 de novo":** o tipo nasceu com o "JAPAN" fixo no código. Mitigação: o `proof.json` de cada tipo usa **outro** par de lugares (ex.: MIAMI → LONDON), e o teste exige que o gerador funcione com ele.

### 5.3 Round Table
- **Editor de Shorts/TikTok:**
  - Corte para a animação **na emenda** ou na respiração; nunca na punchline. O fim fica no rosto.
  - Um som por evento, no máximo 3 por interlúdio.
  - Um interlúdio a cada 5–7 s mantém o ritmo; mais que isso cansa.
  - O dele: "o I3 com a citação do gancho é o melhor dos três; o mapa é o mais 'feito', e o risco é parecer template".
- **Compliance da campanha:**
  - Marca d'água por cima de tudo (ok, estrutural) e contraste medido.
  - Nada de japonês nem de marca escrita.
  - Esposa e mulheres sem figura.
  - Tom: o trecho é humor e lisonja; o clipe não ridiculariza a esposa (ela é a heroína do payoff). Sem imagem negativa do convidado.
  - Regra 11 segue pendente: LAB.
- **Engenheiro do motor:**
  - Alfa VP9 com decoder antes do `-i`; base de tempo `*speed` igual ao C23.
  - Goldens intocados; cache por sha1.
  - Geradores puros, testados por sha1 do HTML. Nada de `Math.random`/`Date.now`/rede.
  - A mudança de pastas antes de tudo, isolada.
- **Espectador frio de 3 s:**
  - "0–2,9 s: um cara diz 'can we please have him?', e o texto diz 'they asked his wife'. Quem é ele?" → o I1 responde com o nome e "champ".
  - "Japan" chega pelo mapa, "the women" pelos balões que repetem a frase do começo (fecha o loop), e o payoff vem no rosto.
  - Sem o I1, o `pronome_sem_referente` do split já mostrava a falha [V `ARCHITECTURE.md` L167-168].

### 5.4 Consolidação: impacto × esforço e 80/20
| item | impacto | esforço | entra? |
|---|---|---|---|
| Regra própria de pré-voo para interlúdio (R1) | A | P | **MVP** |
| Descartar cartões na janela + hook 2,6 s (R2) | A | P | **MVP** |
| `title-slam` (I1) | A (resolve quem) | P (só reuso) | **MVP** |
| `speech-bubbles` (I3) | A | P | **MVP** |
| `map-hop` (I2) | M | M (geo + caminho SVG) | **MVP, por último**; se faltar crédito, cai para cartão |
| Factory `motion` + mudança de pastas | A (reuso real) | M | **MVP** (F1) |
| Cache por interlúdio | M | P | **MVP** |
| Tokens em todo o `elements.py` | M | G | depois |
| 2º pack, globo/satélite, figuras, interlúdio no split | B agora | G | **cortado** (YAGNI; satélite exige rede/tiles com licença e puppeteer) |
| Copiar blocos `world-map`/`nyc-paris-flight` do hyperframes-registry | M | P | **não** sem auditar licença e logo; o nosso de NE 110m resolve |

---

## 6. Plano de execução em fatias
Regras: cada fatia termina com `py -3.12 -I -X utf8 app/run.py test` verde e, a partir da F3, com um MP4 válido. Nada em `raw/`. Versão nova nunca sobrescreve uma entregue (`-a`, `-b`...). `/clip-preflight` antes de cada render do C14.

| F | entrega | arquivos | verificação | máquina |
|---|---|---|---|---|
| **F0** | decisões D1–D5 + ouvir 1527,0–1529,5 | — | `ffplay -ss 1527 -t 3 transcricao/audio/episodio.wav` | 1 min |
| **F1** | factory `motion` + mudança de runtime/elementos/styles **sem mudar comportamento** | `app/factories/motion/{factory.json,cli.py,runtime.py,elements.py,stylepack.py,styles/}`, `edit/advanced.py` e `edit/render.py` importando da motion | `app/run.py test`; `app/run.py --help` lista `interlude-list`; sha1 do `index.html` do C23 (gerar com `build_html` a partir do `clip-adv.json`) igual ao de antes; goldens byte-idênticos | segundos |
| **F2** | contrato `interludes/1` + `interlude-type/1` + resolve/validate/pré-voo + `title-slam` gerador puro | `motion/interludes.py`, `motion/catalog/title-slam/*`, `edit/preflight.py` (+`interlude_findings`), `edit/cards.py` (descartar na janela), `tests/test_interludes.py`, `cuts/C14/_fontes/clip-i.json` (copiado do clip-a + `interludes`) | testes: quadros 86/148 ±1; ERROs disparam nas fixtures; `render --spec cuts/C14/_fontes/clip-i.json --recipe podcasts/standard-interludes --preflight-only` gera a tabela "Interlúdios" | segundos |
| **F3** | **1º MP4**: só o I1 | `recipes/podcasts/standard-interludes/recipe.json`, `edit/graph.py` (entrada `interludes`), `edit/render.py` (render + cache), golden `c14_interludes.filter.txt` | `render --spec ... --recipe podcasts/standard-interludes --version a` → `cuts/C14/standard-interludes-a.mp4`; `ffprobe` com 725±1 quadros e 30 fps; stills em 2,80 / 3,50 / 4,90 / 5,10 (`ffmpeg -ss t -i ... -frames:v 1`); marca d'água visível em 3,5; `clip-score --clip C14 --recipe standard-interludes-a` com LUFS −14±1 | ~2 min [H] |
| **F4** | I3 `speech-bubbles` | `catalog/speech-bubbles/*` (reusa `aliancas`, `fita_adesiva`, `torn`) | `--version b`; stills 15,0 / 15,6 / 16,5 / 16,85 (rosto de volta no "she told me"); `quote_nao_literal` testado | ~2 min |
| **F5** | I2 `map-hop` + geo | `motion/tools/geo_prep.py` (NE 110m → paths, Python puro, uma vez), `motion/assets/geo/*` + `.meta.json`, `catalog/map-hop/*` (`proof.json` com MIAMI→LONDON) | `--version c`; stills 8,70 / 9,30 / 9,80 (pouso) / 10,60; teste com outro par de lugares; `rotulo_nao_ingles`/`motivo_proibido` | ~3 min (o download do NE 110m precisa de rede uma vez: pedir OK) |
| **F6** | QA e pacote do A/B | `interlude-proof` (stills das fixtures), `preflight.md`, `.md` do post | `/clip-preflight` (7 perguntas); `clip-score --clip C14 --all`; revisor frio (subagente) com storyboard de 12 stills; controle = `standard-cards-a.mp4`, só a variável visual muda | ~3 min |

Total de máquina ≈ 10–12 min somados. Render de um clipe com 3 interlúdios: ~3–4 min no primeiro, ~1 min com cache [H].
Se o crédito acabar, a ordem de corte é: F5 (o I2 vira o cartão `fallback`) → F4.

### Decisões do usuário (poucas e objetivas)
- **D1:** O áudio segue contínuo sob os interlúdios, sem pausa (recomendo **sim**)?
- **D2:** Os cartões ASS ficam fora das janelas, só `counter`, `quote` final e "NO SOLO TRIPS" (recomendo), ou o clipe fica sem cartões?
- **D3:** "K-1" conta como marca escrita? Recomendo **não escrever** e acrescentar "K-1" ao `marcas_bloqueadas.json`. O título e as tags do post podem manter "K1"?
- **D4:** O mapa é vetorial de papel (Natural Earth, domínio público, offline; recomendo) ou de imagem real de satélite (exige rede, tiles com licença e puppeteer: não recomendo)?
- **D5:** Os limites duros são 2,5 s por interlúdio, 30% do clipe e podcast ≥ 60% visível?
- **D6:** Os blocos prontos do hyperframes-registry (`world-map`, `nyc-paris-flight`) entram só depois de auditar licença e logo, ou fazemos tudo nosso (recomendo nosso)?
