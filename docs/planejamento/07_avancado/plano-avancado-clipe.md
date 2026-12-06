# Plano do nível AVANÇADO (N3): clipe C23 "Four careers / Miami life" no estilo papel-meio-tom

Data: 2026-11-30 · Autor: diretor técnico (Opus, só planejamento; nada foi implementado, instalado ou apagado) · Executor: Claude Sonnet.
Arquitetura: **A** (`processo-replicavel-A.md`: 7 camadas, style pack como dado, motor plugável, `visual_plan/1`, níveis N1→N3), com os portões e riscos do B.
Modo: **laboratório**. O clipe é gerado localmente e **não é postado** até a Reach responder sobre a regra 11.

Legenda: **[E]** = evidência (li no arquivo ou medi rodando código) · **[H]** = hipótese minha · **[FAZER]** = o executor constrói.
Anexo obrigatório: `docs/planejamento/plano-avancado-clipe.beats.json` (rascunho do `visual_plan/1` do C23 com 50 itens, âncoras e caixas).

Efeito colateral desta rodada de planejamento [E]: rodei `app/run.py clip --id C23 ... --preflight-only` duas vezes. Isso criou `cuts/C23/_fontes/preflight.md` (só esse arquivo). **O id C23 fica reservado para este clipe.**

## Sumário
- §0 Resumo em 10 linhas
- §1 Escolha do clipe (C23) e as 2 alternativas que perderam
- §2 Style pack `papel-meio-tom@1` (style.json completo), 2º estilo proposto, contratos `overlay/1` e `visual_plan/1`, `style-check`
- §3 Biblioteca de 28 elementos
- §4 Storyboard em 18 beats com tempos reais
- §5 Arquitetura de execução (arquivos, assinaturas, bases de tempo, grafo ffmpeg, HyperFrames, fallback, pré-voo/score/compliance)
- §6 10 fatias de implementação
- §7 Teste e avaliação (quadros exatos, A/B)
- §8 Riscos, o que não sei, perguntas ao usuário

---

## 0. Resumo em 10 linhas
1. **Clipe novo: C23**, ~27,6 s a 1,15x. Briggs: *"They think they balling, but they never balled."* como cold open; Zach lista as fases da carreira; Briggs conta mulher aos 22, filho aos 25, "20s e 30s", "Miami life, private planes", fecha com *"I made another run in my 40s."* Base: trecho com **nota 2** no julgamento cego (C05) [E].
2. **Estilo:** `papel-meio-tom@1`: mesa de papel creme, folhas rasgadas, meio-tom, carimbos, fita, letras de resgate, uma régua da vida; **tinta quase preta + acento único amarelo #FFE600**; movimento de recorte "em dois" (15 desenhos/s) com overshoot.
3. **28 elementos** desenhados em código (CSS/SVG + PNG assados por numpy/Pillow, com semente). Nada gerado por IA. Pessoa real só como recorte meio-tom que desliza e assenta.
4. **18 beats**, 7 cenas, 3 modos do podcast (`split`, `full` 9:16 no impacto, `card` = podcast vira foto colada na colagem de Miami), 6 transições (whip, corte no impacto, rasgo, zoom pelo furo, pan de mesa, match cut).
5. **Camadas:** `under` (HyperFrames, mp4 opaco: mesa e palco) → **podcast** (ffmpeg) → `over` (HyperFrames, webm com alfa) → marca d'água → barra → legenda ASS da campanha → sfx → loudnorm.
6. **Tudo depois do concat trabalha em segundos do vídeo FINAL a 30 fps** (o podcast é acelerado e normalizado logo depois do recorte). Isso resolve a fonte de 24 fps [E] e deixa o HyperFrames 1:1 com o quadro de saída.
7. **N1 intocado:** o caminho novo é uma função nova (`graph.build_layered`); `graph.build` não muda, e o golden da `standard` + um golden novo da `split-cards` provam isso.
8. **Fallback:** N3 → (`under` falhou) palco liso + `over` → (`over` falhou) `podcasts/split-cards` com os `fallback_cards` do plano. Sempre sai um MP4.
9. **10 fatias**; a 1 prova o fio inteiro com **1 elemento** (a etiqueta de nome); cada fatia seguinte empilha elementos com um MP4 válido no fim.
10. **A/B:** `advanced-papel-a` (N3) contra `split-cards-a` do **mesmo** clip-a.json (mesmo corte, legenda, título, CTA). Variável única: o pacote visual N3.

---

## 1. Escolha do clipe

### 1.1 Escolhido: C23 "Four careers / Miami life"

**Evidência**
- Julgamento cego: o trecho 1362,57–1387,19 s (C05 do `blind_20261130-010448`, mulher aos 22, filho aos 25, "20s e 30s") levou **nota 2** [E: `rotulos.jsonl` linha 5 + `chave.json`]. Só três trechos têm nota 2: C05, C14 (já feito: Japão) e C15 (UFC, ver 1.2).
- Imagem positiva: sucesso, família, "Miami life". Nenhuma derrota, nenhuma briga (regra 9) [E: texto das unidades].
- Tem o **Mystic Zach** falando e na tela (regra 6) [E: plano de câmera cx 750 de 2,74 a 7,64 s].
- Números e marcos visuais: 22, 21, 25, "three almost four careers", 20s/30s/40s, Miami, private planes. É uma história de **linha do tempo**, ideal para uma régua animada e cenas montadas.
- O pré-voo de código passou com **0 ERRO** na receita `split` [E: rodei `--preflight-only`, roteiro abaixo]. Com `split-cards` deu 2 ERRO `logo_no_quadro` **falsos** (bug: `preflight.crop_window` não trata `split-cards` como split, ver §5.9).
- Nenhum dos clipes feitos (C01 Tyson, C03 10x1, C09 cachorro, C12 profecia, C14 Japão, C22 Foreman) usa unidades de 1340–1404 s [E: segmentos dos clip.json].

**Ids de unidade, na ordem de reprodução** (com cold open)
| ordem | unidade | papel | fala tocada | origem (s) |
|---|---|---|---|---|
| 1 | u0452 | hook (cold open) | They think they balling, but they never balled. | 1395,62–1398,77 |
| 2 | u0432–u0433 (sem "Oh man") | setup (ZACH, depois BRIGGS) | You got the young upstart champion, you got the rebirth, the get title again, you got Let's Go Champ. / I gotta tell you bro, like you said, it's like three almost four careers in one. | 1342,99–1352,58 |
| 3 | u0442–u0443 | tension | I met my wife, Alana, when I was like 22. I think she was 21. | 1373,29–1377,51 |
| 4 | u0446–u0451 | tension | I had my son, Chan. I was 25 years old, my first son. So that was my 20s and then my 30s. And we lived the Miami life. Like you could have imagined balling, private plays, anything you could imagine. People don't even understand like balling, they never balled. | 1382,21–1395,61 |
| 5 | u0455 | payoff/tag | I made another run in my 40s. | 1402,47–1403,89 |

Cortados de propósito: u0431 (pergunta do Zach: a emenda com o gancho deu **ERRO `emenda_em_fala`** −21/−26 dB porque o "Which" encosta no "mean?" [E]); "Oh man" de u0432 e u0453 (lead); u0435–u0441 (Troy Taylor, nome desconhecido); u0444 ("And she, so those are..."); u0445 (repetição "I had my son."); u0453 ("Then I made another run", repete); u0454/u0456–u0460 (shout-outs).

**Comando exato (o executor usa `--segs`, não `--units`, para controlar as bordas):**
```
py -3.12 -I -X utf8 app/run.py clip --campaign shannon-briggs --id C23 --name "four careers / Miami life" --recipe podcasts/split-cards --version a --segs 1395.62-1398.77,1342.99-1352.58,1373.29-1377.51,1382.21-1395.61,1402.47-1403.89 --cards <fallback_cards.json> --title "Shannon Briggs lived the REAL Miami life… “they NEVER balled” 😳🔥" --cta "Which Shannon Briggs chapter was the best one?" --tags "ShannonBriggs,boxing,Miami,heavyweight"
```
(Só depois da fatia 1 consertar o `crop_window` e cadastrar a câmera `wide`; ver §6 F1.)

**Duração:** 31,78 s na origem → **27,635 s final a 1,15x = 829 quadros a 30 fps** [E: `Timeline`]. Primeira palavra em **0,070 s** (meta ≤ 0,3 s) [E].
**Hook literal (≤ 3,5 s):** "They think they balling, but they never balled." = 0,070–2,610 s final (2,54 s) [E].
**Título:** `Shannon Briggs lived the REAL Miami life… “they NEVER balled” 😳🔥` (sem marca; `#DoubleCoverage` entra pelo `base_tags` da receita [E]).
**cta_question:** `Which Shannon Briggs chapter was the best one?` (inglês, ASCII, termina em `?`, < 90, sem pedido de ação [E: regras do `compliance.cta_errors`]).

**Roteiro como o espectador vê (pré-voo de código, variante com u0432) [E]:** 0,0 BRIGGS gancho · 3,2 ZACH lista as fases · 8,1 BRIGGS "four careers in one" · 11,6 mulher aos 22 · 15,2 filho · 16,2 aos 25 · 17,9 20s e 30s · 19,6 Miami life · 21,0 private planes · 24,5 "they never balled" · 29,0 40s. Achados: só AVISO (`corte_em_palavra_incerta` nos "I", `emenda_em_fala` AVISO na emenda 2, `gancho_sem_sujeito`). O `gancho_sem_sujeito` é resolvido pela etiqueta "SHANNON BRIGGS" no quadro 3 (texto de tela conta [E: `hook_findings` recebe `screen_txt`]).

**Plano de câmera [E: `camera.plan` com os segmentos acima]:**
| final (s) | origem | câmera | problema |
|---|---|---|---|
| 0,000–2,739 | 1395,62–1398,77 | **não reconhecido → cx 960** | é o **plano aberto** (os dois no sofá) [E: quadro em 1396,5]; com cx 960 a janela split mostra a planta do meio. Corrigir com câmera `wide` cx **1470** |
| 2,739–7,639 | 1342,99–1348,63 | zach cx 750 | camiseta [patrocinador] fora da janela split [E: caixa y 0,79–0,94 > janela y 0–0,74] |
| 7,639–24,04 | 1348,63–1392,9 | briggs cx 960 | — |
| 24,04–26,40 | 1392,9–1395,61 | **não reconhecido → cx 960** | plano aberto de novo; cx 1470 |
| 26,40–27,635 | 1402,47–1403,89 | briggs cx 960 | — |

**Pré-voo humano antecipado (as 7 perguntas, lidas como espectador frio)**
1. Sobre quem: um ex-campeão dos pesados contando as fases da vida (a etiqueta responde no quadro 3).
2. Pronomes: "they" do gancho = gente que se acha rica (genérico, sem dono necessário); "she" = a esposa nomeada na frase anterior; "him" não aparece. OK.
3. Conhecimento prévio: "Let's Go Champ" é o bordão dele (está no boné [E: quadro]); quem não sabe entende como apelido. Aceitável.
4. Gancho se cumpre: o gancho é a conclusão; o meio mostra o que é "ballar de verdade" (Miami, jatos) e o 24,1 s repete a frase. Cumpre.
5. 3 s iniciais: Briggs rindo + frase provocativa + nome na tela.
6. Imagem negativa: nenhuma; o deboche é dirigido a terceiros genéricos.
7. Emendas: 4 jump cuts; o mais arriscado é 11,08 s (close→close do Briggs); o rasgo `over` cobre.

### 1.2 Alternativas que perderam
| | Alternativa | Evidência | Por que perdeu |
|---|---|---|---|
| A1 | **"O empresário dele quase comprou o UFC"** (u0539–u0567, 1627–1691 s) | nota **2** (C15, 1627,56–1652,1) [E]; LLM m006/m010 [E] | O substantivo da história é **"UFC", que está em `marcas_bloqueadas.json`** [E]. A legenda escreveria "UFC" 4 vezes e o payoff "he could have owned the UFC" não pode ir para a tela. Hoje o `compliance` não checa a legenda [E: `_preflight` só passa título/overlay/cta/cartões], então o erro passaria calado. Os nomes ("Marowitz brothers", "Mark Roberts") parecem mal transcritos [H]. Volta à fila se o usuário decidir que legenda de fala não conta como "marca escrita" (§8, pergunta 5). |
| A2 | **"Campeão aos 25 contra o Foreman, depois o Lennox"** (u0239–u0247, 668–707 s) | nota **1** (C06) [E] | Repete o tema do C22 (Foreman); tem derrota para o Lennox Lewis (regra 9 pede cuidado); o gancho "won the title with one second left" fala de uma luta que não é nomeada no trecho (conhecimento prévio); sem foto do Lewis no `assets/` [E: `_pessoas.json` pasta null]. |
| (fora) | Joe Rogan (C02/C04 nota 1), mão direita do Lennox (C10 nota 1) | [E] | Rogan sem foto e com "smoke a joint" (r9); Lennox é sobre levar o soco (r9) e tem 20 s. |

---

## 2. Style pack

### 2.1 Dois estilos propostos, um implementado
1. **`papel-meio-tom@1` (IMPLEMENTAR).** Colagem editorial em papel: mesa creme, folhas rasgadas, meio-tom a 45°, fita, carimbos, letras de resgate, régua desenhada. Serve a histórias com era, números e listas (ramo 2/3/5 da árvore do A §7). Gramática aprendida do `vintage-collage` e do `halftone-dossier` (lemo, CC BY-NC: **só ideia, nenhum texto copiado** [E: A §0.8]) e da gramática `paper-cutout` (take-one, MIT: nunca deformar peça).
2. **`dossie-campeao@1` (só proposta).** Ficha de caso: papel manila, tinta azul-marinho, número de caso, "EXHIBIT A/B", carimbo vermelho, contador gigante. Serve a recordes e rankings ("50 of 51", "10 vs 1"). Não implementar agora: o A/B precisa de UM estilo novo por vez [E: A §7 desempate d].

### 2.2 `app/editing/styles/papel-meio-tom/style.json` (`stylepack/1`), valores finais
```jsonc
{
 "schema": "stylepack/1",
 "slug": "papel-meio-tom", "version": 1, "nivel": "N3", "nome": "Papel meio-tom editorial",
 "linhagem": [
  {"fonte": "lemo-opuscar/styles/vintage-collage + halftone-dossier", "licenca": "CC-BY-NC-4.0", "uso": "gramática; texto NÃO copiado"},
  {"fonte": "take-one/references/styles/paper-cutout.md", "licenca": "MIT", "uso": "regra: peça rígida, nunca deforma"},
  {"fonte": "gbro-collage-broll Phase 1", "licenca": "MIT", "uso": "1 metáfora por frase, 3-6 objetos, ordem de montagem"}
 ],
 "motores": ["hyperframes"],
 "hyperframes": {"versao": "0.10.2", "gsap": "styles/_vendor/gsap-3.15.0.min.js", "fps": 30, "workers": 2, "quality_under": "looks", "timeout_s": 1200},
 "canvas": {"w": 1080, "h": 1920, "fps": 30},
 "zonas": {                                        // px do canvas; o style-check e o pré-voo usam isto
  "marca_dagua": [20, 100, 350, 275],              // caixa medida do PNG [36,113,335,259] + margem [E]
  "legenda_split": [0, 870, 1080, 1050],           // ASS align 5 em y 960, Arial Black 96 [E: receita split-cards]
  "legenda_full": [0, 1560, 1080, 1720],           // modo full: legenda reposicionada em y 1640
  "barra": [0, 1890, 1080, 1920],
  "palco_split": [0, 960, 1080, 1890],
  "texto_palco": [40, 1070, 1040, 1860]            // texto do palco fica aqui (fora da faixa da legenda)
 },
 "paleta": {
  "papel": "#E9E0C9", "papel_claro": "#F6F0E1", "tinta": "#17161A", "acento": "#FFE600",
  "kraft": "#C8B48C", "borda_corte": "#B8A57E", "sombra": "rgba(23,22,26,0.35)", "flash": "#FFFFFF"
 },
 "regras_cor": [
  "acento único: amarelo; nenhuma outra cor saturada",
  "texto sempre tinta sobre papel/acento, ou papel_claro sobre tinta; nunca amarelo sobre creme",
  "a legenda da campanha continua #FFFF00 no ASS (&H0000FFFF&) e não muda; o acento do pack é #FFE600 (papel amarelo, não texto)"
 ],
 "tipografia": {
  "display": {"familia": "PMT Display", "arquivo": "C:/Windows/Fonts/ariblk.ttf", "licenca": "Microsoft (fonte do sistema; uso local, não redistribuir)", "px": [120, 360], "caixa": "alta"},
  "serif":   {"familia": "PMT Serif", "arquivo": "styles/papel-meio-tom/fonts/EBGaramond-700.woff2", "licenca": "OFL-1.1", "px": [44, 110]},
  "mono":    {"familia": "PMT Mono", "arquivo": "styles/papel-meio-tom/fonts/JetBrainsMono-700.woff2", "licenca": "OFL-1.1", "px": [34, 48]},
  "resgate": ["PMT Display", "PMT Serif", "PMT Mono", "PMT Impact:C:/Windows/Fonts/impact.ttf", "PMT Georgia:C:/Windows/Fonts/georgiab.ttf"],
  "min_px": 34, "max_linhas": 2, "max_chars_linha": 26
 },
 "texturas": {                                      // assadas por app/editing/bake.py (numpy+Pillow), semente = sha1(id do item)
  "papel":   {"ruido_oitavas": 4, "amp": 0.06, "fibras": 180, "manchas": 6, "tile": 1080},
  "rasgo":   {"amp_px": [4, 10], "freq": 0.035, "franja_px": 3, "franja_cor": "#FBF7EC"},
  "meio_tom": {"passo_px": 14, "angulo": 45, "k": 0.68, "tinta": "tinta", "fundo": "papel_claro", "papel_jornal": true},
  "carimbo": {"grao": 0.22, "deslocamento_px": 3, "opacidade": 0.93, "borda_dupla_px": [8, 4]},
  "sombra":  {"luz": "topo_esquerda", "repouso": {"dx": 5, "dy": 7, "blur": 8}, "levantado": {"dx": 12, "dy": 18, "blur": 18}}
 },
 "movimento": {
  "passo": "em_dois",                                // peças de papel em 15 desenhos/s; câmera da mesa a 30 fps
  "presets": {
   "slap":                 {"dur_s": 0.067, "de": {"scale": 1.15, "y": -40}, "ease": "none", "em_dois": true},
   "slide_overshoot_esq":  {"dur_s": 0.38, "de": {"x": -1100}, "ease": "back.out(1.6)", "em_dois": true, "assenta": {"rot_deg": 0.6, "desenhos": 2}},
   "slide_overshoot_dir":  {"dur_s": 0.38, "de": {"x": 1100}, "ease": "back.out(1.6)", "em_dois": true, "assenta": {"rot_deg": 0.6, "desenhos": 2}},
   "slide_overshoot_baixo":{"dur_s": 0.40, "de": {"y": 900}, "ease": "back.out(1.4)", "em_dois": true},
   "drop_bounce":          {"dur_s": 0.38, "de": {"y": -700}, "ease": "bounce.out", "em_dois": true},
   "stamp_slam":           {"dur_s": 0.09, "de": {"scale": 2.6, "rot_extra": 4}, "ease": "power4.in", "depois": {"scale": [1.0, 1.04, 1.0], "dur_s": 0.12}, "flash_quadros": 2, "shake": {"px": 6, "dur_s": 0.15}},
   "type_on":              {"por_char_s": 0.035},
   "draw_on":              {"dur_s": 0.5, "ease": "power2.inOut"},
   "slide_back":           {"dur_s": 0.35, "ease": "back.out(1.4)", "pousa_na_palavra": true},
   "slot_roll":            {"passo_s": 0.07, "ultimo": "back.out(2)"},
   "hinge_swing":          {"dur_s": 0.45, "rot_deg": [-25, 6, 0], "ease": "elastic.out(1,0.6)", "em_dois": true},
   "sobe_em_dois":         {"dur_s": 0.5, "de": {"y": 500}, "ease": "power3.out", "em_dois": true},
   "queda_em_dois":        {"dur_s": 0.6, "de": {"y": -900}, "rot_deg": [-30, 30], "ease": "power2.in", "em_dois": true},
   "lift":                 {"dur_s": 0.2, "y": -8, "ease": "power2.out"},
   "whip":                 {"dur_s": 0.2, "x": 1100, "ease_sai": "power3.in", "ease_entra": "power3.out", "linhas_movimento": true},
   "pan_regua":            {"dur_s": 0.6, "ease": "power2.inOut"},
   "pull_back":            {"dur_s": 0.9, "ease": "power2.inOut"},
   "zoom_furo":            {"dur_s": 0.35, "ease": "power3.in"},
   "rasgo":                {"dur_s": 0.2, "ease": "power2.inOut"},
   "exit":                 {"fator_da_entrada": 0.55, "ease": "power3.in"}
  },
  "proibido": ["fade entre peças (opacity < 1 em peça de papel, exceto flash/rasgo)", "escala suave contínua em título",
               "loop de respiração/flutuação", "repeat:-1", "deformar peça (skew, squash em pessoa real)", "dissolve entre cenas"]
 },
 "ritmo": {"entradas_max_por_s": 4, "texto_min_s": 1.8, "texto_min_regra": "max(1.8, fala+0.6)", "gap_visual_max_s": 4.5,
           "montagem_ordem": ["estrutura", "sujeito", "conexao", "acao", "resultado"], "um_heroi_por_frase": true},
 "som": {
  "pop":          {"arquivo": "{assets}/sons/pop-click/dragon-studio-pop-402324.mp3", "ganho_db": -18},
  "thud":         {"arquivo": "{assets}/sons/impacto/dragon-studio-thud-sound-effect-405470.mp3", "ganho_db": -10},
  "whoosh_curto": {"arquivo": "{assets}/sons/whoosh/dragon-studio-simple-whoosh-382724.mp3", "ganho_db": -14},
  "whoosh_longo": {"arquivo": "{assets}/sons/whoosh/dragon-studio-whoosh-cinematic-376875.mp3", "ganho_db": -16},
  "tape_rip":     {"arquivo": "{assets}/sons/sintetizados/tape_rip.wav", "ganho_db": -18},
  "paper_slide":  {"arquivo": "{assets}/sons/sintetizados/paper_slide.wav", "ganho_db": -20},
  "type_key":     {"arquivo": "{assets}/sons/sintetizados/type_key.wav", "ganho_db": -24},
  "marker":       {"arquivo": "{assets}/sons/sintetizados/marker.wav", "ganho_db": -20},
  "slot_tick":    {"arquivo": "{assets}/sons/sintetizados/slot_tick.wav", "ganho_db": -22},
  "flutter":      {"arquivo": "{assets}/sons/sintetizados/flutter.wav", "ganho_db": -26},
  "antecipa_s": 0.03, "bus_pico_dbfs": -12, "bus_max_lufs_rel_voz": -10
 },
 "legenda": {"herda_da_receita": true, "posicao_por_modo": {"split": [540, 960], "card": [540, 960], "full": [540, 1640]}},
 "pessoa_real": {"acoes_permitidas": ["enter", "settle", "lift", "hold", "exit"], "rot_max_deg": 6, "escala": [1.0, 1.04], "presets_permitidos": ["slide_overshoot_esq", "slide_overshoot_dir", "slide_overshoot_baixo", "lift", "exit"]},
 "proibicoes": ["pessoa_real_animada", "imagem_ia", "logo", "marca_escrita", "texto_inventado_em_citacao", "cobrir_rosto_mais_0.5s",
                "cobrir_legenda_mais_0.3s", "imagem_do_convidado_em_derrota", "rede_no_render", "Math.random_sem_semente", "Date.now"],
 "serve_para": ["historia_com_era", "linha_do_tempo", "numeros_e_idades", "lista_ou_capitulos", "anedota_sem_imagem"],
 "nao_serve_para": ["acao_fisica_do_convidado", "luto_ou_tema_sensivel", "luta_com_derrota"],
 "prova": {"fixture": "app/tests/fixtures/C23.visual_plan.json", "stills_t": [0.5, 2.45, 9.95, 13.2, 20.5, 25.95, 27.3], "sha1": null},
 "custo": {"render_x_tempo_real": null}              // medido na fatia 9, não estimado
}
```
Ao lado: `STYLE.md` com as 9 seções (essência, materiais, cor, tipo, movimento, câmera, som, movimentos nativos, armadilhas) **escritas por nós**; `fonts/` (woff2 OFL + `fonts.json` com origem, licença, sha1); `templates/hyperframes/pack.css` (variáveis CSS da paleta e das fontes) e `templates/hyperframes/presets.js` (funções de ease, ver §5.6); `proof/` (stills golden).

Fontes, sem baixar nada [E: arquivos existem]:
- OFL do próprio pacote HyperFrames: `%LOCALAPPDATA%/npm-cache/_npx/*/node_modules/hyperframes/dist/skills/hyperframes/assets/frame-presets/code-editorial/fonts/{EBGaramond-700,JetBrainsMono-700,Inter-700}.woff2` → copiar para `styles/papel-meio-tom/fonts/`.
- Windows (`C:\Windows\Fonts`): `ariblk.ttf` (mesma família da legenda; o lab já usa [E]), `impact.ttf`, `georgiab.ttf`. Copiadas só para a pasta do projeto HF no `.cache` na hora do build; nunca para o pack.
- GSAP local: `.../hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js` → `app/editing/styles/_vendor/gsap-3.15.0.min.js` [E: existe]. **O `build_overlay.py` do lab carrega o GSAP do CDN** [E: linha 52]: isso é rede no render e fica proibido.
- Família com nome próprio ("PMT ...") via `@font-face`: o HF só busca no Google Fonts as famílias embutidas por nome [E: `format.md` Fonts], então nomes próprios evitam rede [H: confirmar no log do render].

### 2.3 Contrato `visual_plan/1` (no clip.json, chave `visual_plan`)
Rascunho completo no anexo `.beats.json`. Campos:
```jsonc
{
 "schema": "visual_plan/1", "pack": "papel-meio-tom@1", "nivel": "N3",
 "fallback_recipe": "podcasts/split-cards",
 "caption_fixes": {"plays": "planes"},                // só o TEXTO da legenda; o áudio não muda; chave = palavra do Whisper normalizada
 "podcast_track": [{"id", "at":"start" | "say" | "at_src", "align":"start", "lead_s", "mode":"split|full|card|none", "cx": 1470|"camera", "card_box"?}],
 "scenes": [{"id", "nome", "from" | "from_say" | "from_src"}],
 "items": [{
   "id", "scene", "el",                              // el ∈ pack.elementos (§3)
   "layer": "under|over",
   "at":"start" | "say":"<frase tocada>" | "at_src": <s origem>, "occurrence": 1, "lead_s": 0.1, "align": "start|land",
   "until": "end|<scene id>" | "until_say" | "until_src" | "until_t_ref",
   "box": [x0,y0,x1,y1],                              // repouso, px do canvas
   "text": "LINHA 1|LINHA 2",                         // inglês, MAIÚSCULAS, <= 26 chars/linha
   "params": {...}, "motion": {"enter","exit","type_on"}, "extras": ["flash_impacto:stage", ...],
   "sfx": [{"on":"enter|land|cada_letra|cada_passo|cada_peca", "som": "<chave de pack.som>", "ganho_db"?, "max"?}],
   "pessoa_real": false, "r9": "ok", "t_ref": 0.0, "nota": ""
 }],
 "fallback_cards": [ ...itens split_cards/1... ]
}
```
**Regras de tempo:** `align:"start"` → entra em `t(say) − lead_s` (padrão 0,10 s, como C22 [E]); `align:"land"` → o **pouso** (fim da entrada) cai no início da palavra; tudo quantizado em quadro inteiro de 30 fps (`f = round(t·30)`). `at_src` converte com `Timeline.to_final`. `t_ref` é só documentação.

**Validação (`visual_plan.validate`) — ERRO bloqueia:**
1. `schema`, pack existe e versão bate; `el` existe no pack; `layer` válido; ≤ 60 itens.
2. Toda âncora `say` encontrada nas palavras **tocadas**, na ordem de reprodução (`resolve.find_phrase_played`) → `item_sem_say`.
3. Textos (`text`, `fallback_cards`) passam em `compliance.text_findings(..., screen=todos)` → `marca_no_texto`, `menciona_ia`, `japones`.
4. `box` dentro do canvas; item `over` não intercepta `zonas.marca_dagua` (exceto `rasgo_transicao`/`flash_impacto`) → `cobre_marca_dagua`.
5. Item `over` não intercepta a faixa da legenda do modo vigente por > 0,3 s (exceto rasgo/flash) → `cobre_legenda`.
6. `pessoa_real:true` só com presets de `pack.pessoa_real.presets_permitidos`, sem `rot` > 6°, sem `stamp_slam`/`hinge_swing`/`drop_bounce` → `pessoa_real_animada`.
7. Sprite citado existe em `_fontes/sprites.json` com `ia_gerado:false` e licença conhecida → `sprite_nao_liberado`.
8. `podcast_track` cobre [0, dur]; `full` só em tomada cuja janela standard não toca caixa de logo; `card` só com `card_box` cuja caixa de rosto não toque a marca d'água → `full_com_logo` / `card_sob_marca`.
9. `quote` em `fallback_cards` só com fala literal (regra existente [E]).
**AVISO:** item com texto visível < `max(1,8 s, fala+0,6)`; mais de 4 entradas em 1 s; gap visual > 4,5 s; elemento sem template no motor (o compilador o pula e o MP4 sai assim mesmo).

### 2.4 Contrato `motion/1` (`_fontes/<rn>.motion.json`, gerado, nunca escrito à mão)
```jsonc
{"schema":"motion/1","fps":30,"frames":829,"dur":27.633,"pack":"papel-meio-tom@1","plan_sha1":"...",
 "podcast_track":[{"f0":0,"f1":82,"mode":"split","cx":1470}, ...],
 "items":[{"id","el","layer","f_in","f_out","box","text","params","pessoa_real"}],
 "events":[{"f":2,"item":"b01-folha","acao":"enter","preset":"slap","dur_f":2}, ...],   // acao ∈ enter|settle|land|lift|stamp|count|draw|wipe|camera|exit|hold
 "sfx":[{"f":1,"t":0.033,"som":"tape_rip","arquivo":"...","ganho_db":-18}],
 "face_boxes":[{"f0","f1","box"}],                     // do modo + câmera vigentes (§5.8)
 "hash":"sha1 do conteúdo"}
```

### 2.5 Contrato `overlay/1` (`_fontes/<rn>.overlay.json`, manifesto de saída do motor)
```jsonc
{"schema":"overlay/1","engine":"hyperframes@0.10.2","pack":"papel-meio-tom@1","motion_sha1":"...","nivel_entregue":"N3|N2|N1",
 "layers":[
  {"name":"under","file":"<campanha>/.cache/hf/C23-advanced-papel-a/under/renders/under.mp4","format":"mp4","alpha":false,"w":1080,"h":1920,"fps":30,"frames":829,"sha1":"...","render_s":0,"x_tempo_real":0},
  {"name":"over","file":".../over/renders/over.webm","format":"webm","alpha":true, ...}],
 "check":{"under":{"ok":true,"errors":0,"warnings":0},"over":{...}},
 "sprites":[{"id","file","sha1","origem","licenca","ia_gerado":false}],
 "fonts":[{"familia","arquivo","licenca","sha1"}],
 "offline":true,"telemetria":"HYPERFRAMES_NO_TELEMETRY=1","avisos":[]}
```
Aceitação do motor: `frames == round(dur·30)` nas duas camadas; `over` com `TAG:ALPHA_MODE=1` no ffprobe (como o lab [E]); `check.ok`.

### 2.6 `style-check` (`app/run.py style-check papel-meio-tom [--render-fixture]`)
1. `style.json` válido em `stylepack/1`; todas as cores hex; todo preset com `dur_s > 0`.
2. Toda fonte existe, tem `licenca` e sha1; nenhuma família sem `@font-face`.
3. Todo som de `pack.som` existe no `assets/manifesto.json` com `ia_gerado:false` e licença ≠ desconhecida (`render.check_asset` [E]).
4. Lint dos templates/JS: nenhum `http://`/`https://`, `fetch(`, `XMLHttpRequest`, `Math.random(`, `Date.now(`, `performance.now(`, `setTimeout`, `setInterval`, `repeat: -1`, `<img` com `src` fora de `assets/`.
5. Textos de exemplo do pack passam no `compliance.text_findings`.
6. `--render-fixture`: render do `app/tests/fixtures/C23.visual_plan.json` em 7 stills (`stills_t`) duas vezes; sha1 iguais (determinismo) e iguais ao `proof/` quando existir; auditoria de zonas (nenhum texto `over` em `marca_dagua`/`legenda_*`).

---

## 3. Biblioteca de elementos (28)
Desenho: **SVG/CSS no HTML gerado** (cada elemento com `id` estável, `class="clip"`, `data-start`, `data-duration` [E: contrato HF]) ou **PNG assado** em `bake.py` (numpy+Pillow, semente = sha1 do id). GSAP só move/escala/gira peças inteiras. Sons: chaves de `pack.som` (§2.2); os `sintetizados/*.wav` vêm do §5.7.

| # | Elemento (`el`) | Parâmetros | Como é desenhado | Entrada / permanência / saída | Som |
|---|---|---|---|---|---|
| E01 | `mesa_papel` | seed, tom | PNG assado 1080×1920 (+ margem 20% para pan): ruído de 4 oitavas, 180 fibras, 6 manchas | existe desde o quadro 0; só a câmera da mesa a move | — |
| E02 | `folha_rasgada` | cor (acento/papel_claro/tinta/kraft), w, h, rot, seed | PNG assado: borda deslocada por ruído (4–10 px) + franja branca 3 px + sombra | `slap` (2 desenhos) ou `slide_overshoot_*`; parada; sai por `whip`/rasgo | tape_rip ou pop |
| E03 | `fita_adesiva` | cor (kraft/acento), w, rot, texto opcional | div 55% opaca, pontas serrilhadas por `clip-path: polygon` com 9 pontos semeados; texto mono 34 px | `slap`; parada | tape_rip |
| E04 | `etiqueta_texto` | text (1–2 linhas), rot, cor do papel, fita | tira de papel_claro com sombra; mono 700 34–48 px; 2ª linha menor | entra deslizando + `type_on` 0,035 s/char; sai com a cena | type_key por letra (máx. 14) |
| E05 | `letras_resgate` | text, fontes em rodízio, papéis em rodízio, step | 1 chip por letra (papel_claro/acento/tinta invertida), fonte rotativa de `tipografia.resgate`, rot ±7° semeada | `slap` por letra a cada `step`; `lift_em_onda` (stagger 0,04) | pop −24 dB por letra |
| E06 | `carimbo` | text ≤ 16, rot, escala | div borda dupla 8/4 px tinta + PNG de grão (máscara) assado; opacidade 0,93 | `stamp_slam` (2,6→1 em 0,09 s, quique 1,04) + flash + shake | thud (antecipa 0,03 s) |
| E07 | `risco_marcador` | forma (reta/rabisco), cor, espessura | SVG path com `stroke-linecap: round`, 18 px, semente para tremido | `draw_on` 0,18–0,25 s (stroke-dashoffset) | marker |
| E08 | `circulo_marcador` | alvo (caixa), cor | SVG elipse aberta à mão (path com overshoot de 12°) | `draw_on` 0,3 s | marker |
| E09 | `seta_marcador` | origem, aponta_para, cor | SVG path curvo + cabeça em 2 traços | `draw_on` 0,3 s; cabeça entra no último desenho | marker |
| E10 | `ficha_capitulo` | text "CH. N|TÍTULO", rot | cartão papel_claro 680×140, borda 2 px tinta, serif 700 "CH. N" + display 44 px | `slide_overshoot_dir` + assenta 2 desenhos; `lift` quando chega a próxima | pop + paper_slide |
| E11 | `regua_vida` | de, ate (anos), rótulos de década, acao | SVG: linha base 6 px, ticks por ano (16 px) e por 5 anos (40 px), rótulos mono 40 px; faixa de década pintável | `draw_on` dos ticks (stagger 0,01 s); `pinta_decada` por `clip-path inset` 0,3 s | paper_slide / marker |
| E12 | `marcador_regua` | de, ate (idade) | triângulo acento com contorno tinta 4 px + plaquinha mono com a idade | `slide_back` com pouso na palavra | slot_tick no pouso |
| E13 | `contador_rolo` | de, ate, passo_s, fundo | coluna de dígitos (display 280–360 px) com máscara; folha acento por trás | `slot_roll` 0,07 s/passo, último `back.out(2)` pousa na palavra | slot_tick por passo, pop no pouso |
| E14 | `aliancas` | — | SVG: 2 anéis entrelaçados, contorno tinta 14 px, preenchimento meio-tom acento (pattern SVG de pontos) | `drop_bounce` | pop −20 dB |
| E15 | `cartao_anuncio` | text | cartão papel_claro 760×290, filete duplo, serif 700 96 px, estrela SVG de 5 pontas | `slide_overshoot_baixo` | paper_slide |
| E16 | `recorte_meio_tom` | sprite, rot | PNG assado de quadro do episódio (campanha) ou foto PD: cinza → retícula 45°, passo 14, k 0,68; recorte RETANGULAR com borda rasgada (sem máscara de pessoa), keyline 6 px, sombra | só `slide_overshoot_*`, `lift`, `exit` (pessoa real) | paper_slide |
| E17 | `aviao_jato` | de_x, ate_x, dur, rastro | SVG de jato executivo genérico (silhueta própria, sem marcas/janelas com logo) em tinta; rastro tracejado acento | atravessa em 0,8 s `power2.inOut` com linhas de movimento | whoosh_longo |
| E18 | `palmeira` | pino, espelho | SVG silhueta tinta: tronco em 6 segmentos + 7 folhas | `hinge_swing` no pino da base | paper_slide |
| E19 | `sol_meio_tom` | raio | PNG assado: disco de pontos acento com densidade radial (cheio no centro, some na borda) | `sobe_em_dois` 0,5 s | — |
| E20 | `skyline_rasgado` | seed | PNG assado: 14 retângulos de alturas semeadas, borda superior rasgada, tinta | `sobe_em_dois` | paper_slide |
| E21 | `mar_listras` | — | PNG assado: 6 faixas onduladas de meio-tom tinta sobre papel | `sobe_em_dois` | — |
| E22 | `notas_voando` | n, stagger, seed | n cartões papel_claro 220×100 com "$" display e filete duplo (estilizado, não reproduz cédula) | `queda_em_dois` com rotação semeada, pousam e param | flutter por peça |
| E23 | `flash_impacto` | área (stage/full) | div branca 0,85→0 em 2 quadros + estrela SVG acento por 4 quadros | 2–4 quadros | (par do thud) |
| E24 | `rasgo_transicao` | cor, dir, área (stage/full), mantem | PNG de folha rasgada 1,3× a área atravessando | 0,2–0,25 s `power2.inOut`; a troca de cena/modo acontece no meio | whoosh_curto |
| E25 | `zoom_furo` | centro, de_pct, ate_pct | `clip-path: circle()` sobre a cena nova, crescendo de 8% a 160% | 0,35 s `power3.in` | whoosh_longo |
| E26 | `camera_mesa` | move (whip, pan_regua, pull_back, shake, fichas_saem_baixo) | transform no wrapper da cena (nunca no `.clip`) | whip 0,2 s; pan 0,6 s; pull 0,9 s; shake 6 px 0,15 s amortecido por seno determinístico | whoosh no whip |
| E27 | `linhas_movimento` | direção | 5 traços SVG tinta 6 px atrás da peça | 3–5 quadros | — |
| E28 | `moldura_card` | card_box, fitas | 4 tiras papel_claro de 12 px nas bordas do card + 2 `fita_adesiva` nos cantos | `slap` das fitas depois do pouso do card | tape_rip |

---

## 4. Storyboard beat a beat (C23, tempos do vídeo FINAL)
Tempos medidos [E] com as palavras alinhadas e a `Timeline` dos segmentos do §1 (antes do snap acústico; o compilador recalcula). Camadas: **U** = under, **P** = podcast, **O** = over. Legenda da campanha (ASS, Arial Black 96, amarelo por palavra) **sempre por cima**, em y 960 (split/card) ou 1640 (full).

| # | t (s) | Fala | O que se VÊ (camadas, elemento, movimento) | Texto na tela | Som | Metáfora | Por quê |
|---|---|---|---|---|---|---|---|
| B01 | 0,00–1,62 | They think they balling, | **P split cx 1470**: Briggs rindo no plano aberto. **U** mesa + folha amarela `slap` (0,03); letras de resgate B-A-L-L-I-N-G batem uma a cada 0,2 s (0,07→1,29). **O** etiqueta de nome desliza da esquerda e datilografa (0,10) | SHANNON BRIGGS / FORMER HEAVYWEIGHT CHAMP · BALLING | riser (receita), tape_rip 0,03, type_key ×14, pop por letra | a palavra "ballar" montada com recortes de revista | 1ª palavra 0,07 s; quem é nos 3 s (resolve `gancho_sem_sujeito`); quadro 0 já cheio |
| B02 | 1,88–2,74 | but they never balled. | **U** risco de marcador atravessa BALLING (2,00, 0,18 s); carimbo NEVER bate e pousa em **2,40** ("balled") com flash 2 quadros e shake do palco | NEVER | marker 2,00 · thud 2,37 | riscar o "ballar" de mentira | o impacto cai na palavra; payoff do gancho em 2,4 s |
| B03 | 2,60–2,96 | (corte para o Zach) | **U** whip para a esquerda (0,2 s `power3.in`) com linhas de movimento; nova cena entra da direita `power3.out`. **P** corte seco para o Zach em 2,739 | — | whoosh_curto 2,60 | virar a página da mesa | transição com causa: a fala muda de dono |
| B04 | 3,06–7,64 | You got the young upstart champion… the rebirth… title again… Let's Go Champ. | **U** 3 fichas de capítulo entram da direita e assentam, uma por fase (3,06 · 4,47 · 6,80); fita amarela "TITLE AGAIN" bate na ficha 2 (5,91). **O** fita kraft no canto direito da janela do podcast (fora do rosto do Zach) | CH. 1 THE UPSTART CHAMP · CH. 2 THE REBIRTH · TITLE AGAIN · CH. 3 LET'S GO CHAMP | pop ×3, tape_rip 5,91 | arquivo de capítulos de uma vida | um gráfico por frase (guia [E]); Zach na tela (regra 6) |
| B05 | 7,64–9,29 | I gotta tell you bro, like you said, it's like | **U** fichas saem por baixo (0,25 s); régua da vida se desenha (8,56, ticks 18→45, rótulos 20s/30s/40s) | 20s · 30s · 40s | paper_slide 8,56 | a vida como régua | cria a espinha visual do resto do clipe |
| B06 | 9,29–9,94 | three almost four | **U** numeral "3" gigante bate numa folha amarela (9,29); rabisco risca o 3 em "almost" (9,53); rolo 3→4 pousa em **9,944** | 3 → 4 | pop, marker, slot_tick ×1 | corrigir a conta da carreira | número como herói |
| B07 | 9,94–11,08 | careers in one. | **P full** (Briggs 9:16, corte NO impacto em 9,944). **O** carimbo "4 CAREERS IN ONE" bate abaixo do rosto + flash branco 2 quadros (cobre o rosto 0,067 s). Legenda vai para y 1640 | 4 CAREERS IN ONE | thud 9,91 | carimbo oficial | variar escala: o rosto dele grande no clímax do setup |
| B08 | 11,00–11,20 | (jump cut) | **O** rasgo kraft de baixo para cima em tela cheia 0,2 s; no meio, **P volta a split** | — | whoosh_curto 11,00 | virar a folha | esconde o jump cut close→close e a troca full→split |
| B09 | 11,35–12,53 | I met my wife, Alana, | **U** régua volta; alianças caem e quicam (11,35); etiqueta "MET HIS WIFE" datilografa | MET HIS WIFE | pop −20, type_key | aliança = casamento | objeto simples, lido em 1 s |
| B10 | 12,85–13,61 | when I was like 22. | **U** contador rola 18→22 e pousa em **13,190**; marcador da régua desliza até 22 e pousa no mesmo quadro; círculo de marcador no tick 22 | 22 | slot_tick ×4, pop 13,19, marker | idade na régua | número + régua juntos = sem leitura extra |
| B11 | 13,70–14,62 | I think she was 21. | **U** tirinha "SHE WAS 21" torta (+6°) presa com fita | SHE WAS 21 | tape_rip 13,84 | nota de rodapé | humor da correção |
| B12 | 14,63–15,62 | I had my son, Chan. | **U** rasgo amarelo só no palco (14,63, 0,25 s) limpa tudo menos a régua; cartão "FIRST SON" sobe com overshoot (14,93) | FIRST SON | whoosh_curto, paper_slide | anúncio de nascimento | o nome "Chan" não vai para cartão (grafia incerta) |
| B13 | 15,83–17,43 | I was 25 years old, my first son. | **U** marcador desliza 22→25 e pousa em **15,967**; carimbo "AGE 25" bate no mesmo quadro | AGE 25 | thud 15,94 | marco na régua | ritmo de impacto a cada ~2 s |
| B14 | 17,52–19,24 | So that was my 20s and then my 30s. | **U** pan da mesa (17,83, 0,6 s `power2.inOut`) até a década 30s; em "30s" (18,51) a faixa 30s pinta de amarelo | 30s | paper_slide, marker | câmera de mesa percorre a vida | movimento de câmera, não de título |
| B15 | 19,24–20,53 | And we lived the Miami life. | **U** zoom pelo furo: um círculo cortado na faixa amarela cresce 8%→160% (19,84, 0,35 s `power3.in`) e vira a cena Miami: sol meio-tom sobe, mar e skyline sobem, palmeiras giram no pino (20,20/20,30), tirinha "MIAMI LIFE" (20,40). **P card**: o podcast cai como foto colada (19,94, 0,3 s) em [330,140,1000,735]. **O** moldura e 2 fitas no card (20,24) | MIAMI LIFE | whoosh_longo 19,84, pop, tape_rip ×2, paper_slide | entrar na década pelo buraco no papel | camada SOB e SOBRE o podcast; podcast continua visível |
| B16 | 20,61–22,20 | Like you could have imagined balling, | **U** 8 notas estilizadas caem em dois e pousam pelo palco (21,70, stagger 0,06) | — | flutter ×8 | chuva de dinheiro de papel | "balling" visível sem texto |
| B17 | 22,23–23,99 | private planes, anything you could imagine. | **U** jato atravessa o sol (22,13, 0,8 s) com rastro tracejado e linhas de movimento; câmera recua 1→0,94 (22,98, 0,9 s) mostrando a colagem inteira | — | whoosh_longo 22,10 | o jato do "ballar" de verdade | legenda corrige "PLAYS"→"PLANES" |
| B18 | 23,94–27,635 | People don't even understand like balling, they never balled. / I made another run in my 40s. | **O** rasgo amarelo 0,2 s esconde **card→split** na troca de plano (24,04). **P split cx 1470** (plano aberto, callback). **U** match cut: a mesma folha com BALLING riscado volta (whip); seta de marcador **O** aponta para o Briggs sem tocar o rosto (24,52); letras pulam em onda (25,11); carimbo "NEVER BALLED" maior bate em **25,99** com flash e shake. 26,30 whip para a régua; **P split** Briggs close; recorte meio-tom do Briggs rindo desliza (26,54); marcador 25→40 e carimbo "ANOTHER RUN" pousam em **27,196**; segura até 27,635 | NEVER BALLED · 40s · ANOTHER RUN | whoosh ×2, marker, thud 25,96, paper_slide, thud 27,17 | o gancho volta carimbado; a régua fecha a 3ª carreira | loop: termina no mesmo amarelo do quadro 0 |

**Garantias medidas sobre este storyboard [E por cálculo; conferir no render]**
- Podcast visível: em todos os quadros exceto rasgos (11,00–11,20 e 23,94–24,14) e flashes (2 quadros ×4) → **≈ 98%** (meta ≥ 60%).
- Nenhum elemento `over` sobre caixa de rosto por > 0,5 s: rasgos 0,2 s, flash 0,067 s; etiqueta, fitas, seta e carimbo full ficam fora das caixas do §5.8.
- Nenhuma marca escrita: os 22 textos de tela foram checados contra `marcas_bloqueadas.json` (nenhum bate) [E: lista lida]; "LET'S GO CHAMP" é o bordão dele, não está na lista.
- 1ª palavra 0,070 s; loudnorm −14 LUFS/−1,5 TP da receita; legenda da campanha mantida (mesma fonte, cor, tamanho; só a posição muda no modo full).
- Gap visual máximo previsto: 1,6 s (há evento a cada 0,3–1,6 s).

---

## 5. Arquitetura de execução

### 5.1 Árvore de arquivos [FAZER]
```
app/editing/
  graph.py              + build_layered(...)              (build() NÃO muda)
  captions.py           + build_ass_final(...), apply_caption_fixes(...)
  render.py             + render_layered(...) chamado no topo de render() se recipe["overlay"]["engine"] == "hyperframes"
  preflight.py          crop_window: + "split-cards", "split-stage"; + window_for_mode(); + advanced_findings(...)
  scorecard.py          + motion_events(motion), podcast_visible_ratio(motion)
  stylepack.py          NOVO: load, validate, style_check
  visual_plan.py        NOVO: validate, resolve
  motion.py             NOVO: compile
  bake.py               NOVO: texturas e sprites (numpy + Pillow)
  sfx_bus.py            NOVO: mixa todos os sfx num WAV só (numpy + av)
  hf_elements.py        NOVO: um gerador de HTML+GSAP por `el` (28 funções puras)
  overlay_hf.py         NOVO: build_project, check, render_layer, snapshot, run_layers
  styles/
    _vendor/gsap-3.15.0.min.js
    papel-meio-tom/{style.json, STYLE.md, fonts/, fonts.json, templates/hyperframes/{pack.css,presets.js,root.html}, proof/}
  recipes/podcasts/advanced-papel/recipe.json        NOVO
app/factories/cli.py    + style-check, storyboard; clip/render aceitam --visual-plan
app/tests/
  test_advanced.py      NOVO
  fixtures/C23.visual_plan.json   (cópia do .beats.json validado)
  golden/c14_split_cards.filter.txt   (capturado ANTES de qualquer mudança)
assets/sons/sintetizados/{tape_rip,paper_slide,type_key,marker,slot_tick,flutter}.wav + .meta.json
Campanhas/.../shannon-briggs/cameras/{wide.jpg, cameras.json (+ "wide", + face_box por câmera)}
Campanhas/.../shannon-briggs/cuts/C23/
  advanced-papel-a.mp4 / .md        split-cards-a.mp4 / .md   (controle do A/B)
  _fontes/clip-a.json (com visual_plan), advanced-papel-a.{recipe.json,clip.json,motion.json,overlay.json,ass,filter.txt,score.json,storyboard.jpg},
          sprites/ + sprites.json, preflight.md
Campanhas/.../shannon-briggs/.cache/hf/C23-advanced-papel-a/{under,over}/   (projetos HF regeneráveis)
Campanhas/.../shannon-briggs/.cache/sprites/<sha1>.png, .cache/sfx/<sha1>.wav
```

### 5.2 Receita `app/editing/recipes/podcasts/advanced-papel/recipe.json`
Cópia **literal** da `split-cards` (canvas, speed 1.15, zoom 0.2/2.5, captions, progress_bar, watermark, sfx riser, cut_rules, audio.loudnorm, encode, post) com:
```jsonc
"name": "podcasts/advanced-papel", "version": 1,
"layout": {"type": "split-stage", "video_h": 960, "scale": 1.2, "anchor_y_src": 400, "src_h": 1080, "bg": "0xE9E0C9", "lead_s": 0.1},
"overlay": {"engine": "hyperframes", "pack": "papel-meio-tom@1", "layers": ["under", "over"], "fallback": "podcasts/split-cards",
            "card_scale": 0.62, "full_cx_default": 960},
"captions": {..."font":"Arial Black","size":96,"outline":8,"shadow":2,"align":5,"margin_v":520..., "pos_full": [540, 1640]}
```
`layout.type = "split-stage"` entra no `crop_window` como split (janela 900×800 acima da cintura). `graph.build` continua recusando `split-stage` (só `build_layered` o conhece): impossível cair no caminho N1 por engano.

### 5.3 Interfaces Python (assinaturas)
```python
# stylepack.py
def load(ref: str) -> dict                                   # "papel-meio-tom@1" -> style.json validado (SystemExit se versão diferente)
def validate(pack: dict) -> list[str]
def style_check(slug: str, render_fixture: bool = False) -> list[dict]   # achados {nivel, codigo, msg}

# visual_plan.py
def validate(plan: dict, pack: dict, brands: list[str], sprites: dict) -> list[dict]
def resolve(plan: dict, words: list[dict], tl: Timeline, pack: dict, cameras: list, cam_cfg: dict) -> dict
    # -> {"items":[...t_in,t_out em segundos FINAIS], "podcast_track":[...], "warnings":[...]}; ERRO = SystemExit

# motion.py
def compile(resolved: dict, pack: dict, fps: int = 30) -> dict          # motion/1, quantizado em quadros, com hash
def frames(dur_final: float, fps: int = 30) -> int                       # round(dur*fps)

# bake.py  (todas puras e cacheadas por sha1(params); devolvem Path de PNG RGBA)
def paper(w: int, h: int, seed: int, pal: dict, tex: dict) -> Path
def torn_sheet(w: int, h: int, color: str, seed: int, tex: dict, edges: str = "trbl") -> Path
def halftone_clip(src_rgb: Path, crop: tuple[int,int,int,int], tex: dict, seed: int) -> Path
def stamp_grain(w: int, h: int, seed: int) -> Path
def sun_dots(r: int, pal: dict, tex: dict) -> Path
def skyline(w: int, h: int, seed: int, pal: dict) -> Path
def sea(w: int, h: int, pal: dict, tex: dict) -> Path
def frame_grab(video: Path, t_src: float, out: Path) -> Path             # quadro da campanha (raw só LEITURA)
def bake_all(motion: dict, pack: dict, cache: Path, out_dir: Path) -> list[dict]   # sprites.json

# sfx_bus.py
def synth_library(dest: Path) -> list[Path]                              # gera os 6 .wav + .meta.json (uma vez)
def build_bus(events: list[dict], recipe_sfx: list[dict], dur_final: float, out: Path, sr: int = 48000) -> dict  # {file, sha1, peak_dbfs}

# hf_elements.py
def render_item(item: dict, pack: dict, sprites: dict) -> tuple[str, str, str]   # (html, css, js de tweens) de 1 item; puro
REGISTRY: dict[str, Callable]                                                    # el -> função

# overlay_hf.py
def build_project(motion: dict, pack: dict, sprites: list[dict], layer: str, proj: Path) -> Path
def check(proj: Path) -> dict                     # npx hyperframes check --json
def render_layer(proj: Path, layer: str, frames: int, timeout_s: int) -> dict    # mp4 (under) | webm alfa (over)
def snapshot(proj: Path, times: list[float]) -> list[Path]
def run_layers(motion, pack, sprites, cache_dir: Path) -> dict                   # overlay/1

# graph.py
def build_layered(recipe: dict, clip: dict, tl: Timeline, src: Path, ass_name: str, wm: Path,
                  sfx_bus: Path | None, cameras: list, track: list[dict], layers: dict, n_frames: int) -> Plan

# captions.py
def build_ass_final(words, tl, recipe, pos_by_mode: dict, track: list[dict], fixes: dict) -> str
def apply_caption_fixes(txt: str, fixes: dict) -> str                    # troca palavra inteira, mantém caixa alta

# render.py
def render_layered(c, spec, out_dir, recipe, rn, version, dry=False, layers=("under","over")) -> dict
```

### 5.4 Como o `visual_plan` é gerado (determinístico)
1. **Conteúdo (uma vez, por LLM/humano):** o texto, as metáforas, as âncoras `say` e as caixas já estão no `.beats.json` (escrito por mim). O executor **não reescreve**; só ajusta caixas se o style-check acusar.
2. `clip --visual-plan docs/planejamento/plano-avancado-clipe.beats.json` (ou edição do `clip-a.json`) grava o plano dentro do `clip-a.json`.
3. `visual_plan.validate` → `visual_plan.resolve` (palavras alinhadas + `Timeline` + câmeras) → `motion.compile` (quantiza, aplica presets do pack, gera `face_boxes`, `sfx`).
4. Zero tokens daqui para frente; mesma entrada = mesmo `motion.hash`.

### 5.5 Bases de tempo (exatamente onde cada coisa trabalha)
| Coisa | Base | Conversão |
|---|---|---|
| Palavras, unidades, `segments`, `cameras`, `at_src` | segundos da **origem** | — |
| Trim + concat dos trechos (`[cv][ca]`) | segundos **pré-aceleração** (`pre_dur` = 31,78 s; vídeo a 24 fps [E]) | `Timeline.to_pre` |
| Recorte do podcast (`_split_top`, crop standard, `cx_expr`) | pré-aceleração (reusa as funções existentes) | — |
| **Plates do podcast depois do recorte** | **FINAL a 30 fps** | `setpts=PTS/1.15,fps=30` logo após cada plate |
| `visual_plan` resolvido, `motion/1`, HyperFrames (`data-start`, GSAP) | **FINAL**, quadro inteiro de 30 fps, root `data-duration = N/30` (N = 829) | `Timeline.to_final` + `round(t·30)` |
| Overlays no ffmpeg (under, podcast, over, marca d'água, barra) | FINAL | `enable='between(t,a,b)'` em segundos finais |
| Legenda ASS do caminho N3 | FINAL (`captions.events` ÷ 1,15) | `build_ass_final` |
| Áudio: `atempo=1.15` → bus de sfx (`adelay` em ms finais) → loudnorm | FINAL | — |
Motivo: a fonte é **24 fps** [E: ffprobe]; compor o HF (30 fps) na linha pré-aceleração faria o overlay ser amostrado a 27,6 fps e perder quadros. Na base final, cada quadro do HF vira exatamente um quadro de saída.

### 5.6 HyperFrames: projeto e render
- Projeto gerado em `<campanha>/.cache/hf/C23-advanced-papel-a/<layer>/`: `index.html` (root 1080×1920, `data-composition-id="main"`, hosts de cena), `compositions/s1.html … s7.html` (uma cena por arquivo, tudo dentro de `<template>`, `#root` com `inset:0`, `fromTo` sempre [E: format.md]), `assets/{fonts,vendor/gsap.min.js,sprites}`, `hyperframes.json` e `package.json` copiados do `labs/hf-teste` [E].
- Camada `under`: fundo opaco `#E9E0C9` num filho full-bleed; cenas back-to-back numa faixa. Camada `over`: root transparente; só itens `layer:"over"`; uma composição `over`.
- Determinismo: semente por id (`mulberry32(sha1(id))` calculado no Python e escrito como número no HTML); "em dois" via ease função pura `t => base(Math.floor(t*D*15)/(D*15))` em `presets.js`; shake por seno amortecido; **sem** `Math.random`, `Date.now`, timers, rede, `repeat:-1` [E: contrato HF itens 4–6].
- Comandos (cwd = pasta da camada; env `HYPERFRAMES_NO_TELEMETRY=1`; **nunca** `usage`, `events`, `feedback`, `preview`):
  - `npx --yes hyperframes@0.10.2 check --json` → 0 erro, senão fallback.
  - under: `npx --yes hyperframes@0.10.2 render --format mp4 --fps 30 --quality looks --workers 2 -o renders/under.mp4`
  - over: `npx --yes hyperframes@0.10.2 render --format webm --fps 30 --workers 2 -o renders/over.webm`
  - stills: `npx --yes hyperframes@0.10.2 snapshot --at 0.5,2.45,...` (PNG em `.hyperframes/artifacts/snapshots/`).
- Timeout do subprocesso 1200 s por camada; render em sequência (nunca paralelo; princípio 7 [E]).
- Tempo esperado: lab 4,4x tempo real com overlay leve [E]; aqui **under 6–9x [H] (≈ 2,8–4,1 min)**, **over 4–6x [H] (≈ 1,8–2,8 min)**, composição ffmpeg 60–120 s [H] → **≈ 6–8 min por render completo**. Medir e gravar em `overlay.json` e `pack.custo`.

### 5.7 SFX
- `sfx_bus.synth_library` gera, uma vez, com ffmpeg lavfi (DSP determinístico, não IA), 48 kHz mono, e grava `.meta.json` (`licenca: "propria"`, `ia_gerado: false`, `fonte: "ffmpeg lavfi: <expr>"`), depois `app/run.py assets-scan`:
  - `tape_rip`: `anoisesrc=d=0.18:c=white:seed=1:a=0.6,highpass=f=1800,lowpass=f=9000,afade=t=in:d=0.01,afade=t=out:st=0.06:d=0.12`
  - `paper_slide`: `anoisesrc=d=0.22:c=pink:seed=2:a=0.5,bandpass=f=2500:w=1800,afade=t=in:d=0.05,afade=t=out:st=0.10:d=0.12`
  - `type_key`: `anoisesrc=d=0.035:c=white:seed=7:a=0.5,highpass=f=1500,afade=t=out:st=0.005:d=0.03` mixado com `sine=f=2400:d=0.03,afade=t=out:d=0.03`
  - `marker`: `anoisesrc=d=0.2:c=brown:seed=3:a=0.7,bandpass=f=1200:w=900,tremolo=f=28:d=0.7`
  - `slot_tick`: `sine=f=3200:d=0.03,afade=t=out:d=0.03`
  - `flutter`: `anoisesrc=d=0.3:c=pink:seed=11:a=0.4,bandpass=f=3000:w=2500,tremolo=f=18:d=0.9,afade=t=out:st=0.15:d=0.15`
- `build_bus` decodifica cada arquivo (av), aplica ganho do pack, posiciona em `t − antecipa_s` (0,03 s), soma em numpy, inclui o riser da receita (at 0, vol 0,6, skip 1,0 [E]), normaliza o pico do bus a −12 dBFS e grava WAV 48 kHz estéreo. **Uma** entrada no ffmpeg (60 amix em cadeia seria frágil).
- Critério: LUFS do bus ≤ LUFS da voz − 10 dB; a receita aplica `loudnorm I=-14:TP=-1.5:LRA=11` no fim [E].

### 5.8 Composição ffmpeg (`graph.build_layered`) e caixas
Ordem fixa (de baixo para cima): **under → podcast (split | card | full) → over → marca d'água → barra → ASS**; áudio: concat → atempo → + bus → loudnorm. Esboço do filtro:
```
[i:v]setpts=PTS-STARTPTS[v_i]; [i:a]asetpts=...,afade in/out 0.015[a_i]      (igual ao build)
[v0][a0]...concat=n=5:v=1:a=1[cv][ca]
[cv]split=2[cvA][cvB]
[cvA]<_split_top com cx_expr da linha pré>[vtop]; [vtop]setpts=PTS/1.15,fps=30[ptop]
[cvB]scale=w='trunc(1920*16/9... )':... (crop standard Z=1, cx do track)[vfull]; [vfull]setpts=PTS/1.15,fps=30[pfull]
[ptop]split=2[ptopS][ptopC]; [ptopC]scale=670:596[pcard]
[U:v]fps=30,format=yuv420p,setpts=PTS-STARTPTS[und]
[und][ptopS]overlay=0:0:enable='<janelas split>':eof_action=pass[l1]
[l1][pcard]overlay=x=330:y='<queda com back-out>':enable='<janelas card>':eof_action=pass[l2]
[l2][pfull]overlay=0:0:enable='<janelas full>':eof_action=pass[l3]
[O:v]format=rgba,setpts=PTS-STARTPTS[ovr]; [l3][ovr]overlay=0:0:format=auto[l4]        (-c:v libvpx-vp9 ANTES do -i do over.webm)
[W:v]scale=1080:1920,format=rgba[wm]; [l4][wm]overlay=0:0:format=auto[l5]
color=c=white@0.95:s=1080x10:d=<final>,format=rgba[bar]; [l5][bar]overlay=x='-w+w*t/<final>':y=1900[l6]
[l6]ass=advanced-papel-a.ass[v]
[ca]atempo=1.15[cas]; [S:a]anull[sfx]; [cas][sfx]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[am]
[am]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aln]
saída: -map [v] -map [aln] -frames:v 829 -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -r 30 -c:a aac -b:a 160k -movflags +faststart
```
- `cx` por modo: split usa o `cameras` do clip.json (com a câmera `wide` cx 1470 cadastrada); full usa a janela **standard** (1080×1920 de 607×1080 da origem) e só é permitido em tomada cuja janela standard não toca caixa de logo (o close do Briggs passa [E: caixa do canto x ≥ 0,86 fora de 0,342–0,658]).
- **Câmera `wide` [FAZER, medir]:** salvar `cameras/wide.jpg` (quadro de 1396,5 s), `cx 1470`, `logo_boxes`: canto [patrocinador] `[0.86,0.88,1.0,1.0]` + camiseta do Zach no plano aberto ≈ `[0.15,0.47,0.24,0.60]` [H: medir no quadro em resolução cheia]. Janela split com cx 1470 = x 0,531–1,0, y 0–0,74: não toca nenhuma das duas [H até medir].
- **`face_box` por câmera no `cameras.json`** (normalizado na origem; o código projeta no canvas por modo). Valores aproximados [H, medir nos quadros]: briggs `[0.42,0.22,0.62,0.66]`, zach `[0.30,0.14,0.44,0.48]`, wide (Briggs) `[0.78,0.10,0.88,0.42]`. Projeção esperada no canvas: split-briggs ≈ [380,240,820,840], split-zach ≈ [300,150,700,640], split-wide ≈ [540,100,840,600], full-briggs ≈ [260,420,960,1250], card-briggs ≈ [566,289,838,661].
- **Golden:** `graph.build` não é tocado. `render()` só desvia para `render_layered` quando a receita tem `overlay.engine == "hyperframes"`; as 5 receitas existentes não têm a chave → filtro byte-idêntico (teste do golden `standard` [E] + golden novo `c14_split_cards.filter.txt`).

### 5.9 Fallback (nível abaixo, sempre com MP4)
1. `check` ou render da camada `under` falhou → `layers["under"] = None`: `build_layered` usa `color=c=0xE9E0C9:s=1080x1920:r=30:d=<final>` como base (palco liso) + `over` → `nivel_entregue: "N2"`, AVISO no `.md` e no `overlay.json`.
2. `over` também falhou (ou Chrome/npx ausente) → `render()` refaz com a receita `podcasts/split-cards` usando `visual_plan.fallback_cards` como `split_cards` → `nivel_entregue: "N1"`, arquivo `split-cards-<v>.mp4`.
3. Nunca apaga a saída anterior; versão nova = letra nova.

### 5.10 Pré-voo, clip-score e compliance enxergando o N3
- **Bug a consertar na F1 [E]:** `preflight.crop_window` só trata `split` e `split-video` como split; `split-cards` cai na janela standard e gera `logo_no_quadro` falso com o Zach. Incluir `split-cards` e `split-stage`.
- `preflight.advanced_findings(motion, cam_cfg, pack)` (roda no `_preflight` quando a receita tem `overlay`):
  - ERRO `podcast_visivel_min`: fração de quadros com podcast visível (modo ≠ none e sem rasgo/flash `over` cobrindo > 50% da área do podcast) < 0,60 (valor do usuário a confirmar).
  - ERRO `elemento_cobre_rosto`: item `over` (não rasgo/flash) que intercepta `face_boxes` por > 0,5 s acumulado; rasgo/flash por > 0,5 s também é ERRO.
  - ERRO `marca_no_texto`/`menciona_ia`/`japones` em `text` de qualquer item e nos `fallback_cards` (screen = todos).
  - ERRO `cobre_legenda` (> 0,3 s na faixa do modo), `full_com_logo`, `pessoa_real_animada`, `item_sem_say`, `sprite_nao_liberado`, `overlay_rede`, `overlay_nao_deterministico` (lint do HTML gerado), `overlay_duracao` (frames ≠ N).
  - AVISO `texto_curto_na_tela`, `densidade_alta`, `render_lento` (> 10x tempo real), `legenda_sem_correcao` (palavra de `caption_fixes` não achada).
  - O `preflight.md` ganha a tabela "Plano visual" (t, item, texto, camada) para o `/clip-preflight` ler junto com o roteiro.
- `clip-score`: quando existir `_fontes/<rn>.motion.json`, `extra` = eventos `enter|stamp|wipe|camera|mode` do motion (tempo final) → `visual_gap_max_s` real; métricas novas `podcast_visible_ratio`, `overlay_x_realtime`, `nivel_entregue`, `sfx_bus_lufs_rel_voz`.
- Post `.md`: crédito das fotos (se houver PD), "Visual: drawn in code from campaign footage; no AI-generated imagery" **não** vai para o post (metalinguagem de IA é vetada [E: elicitacao-fluxo-video]); vai só para o `_fontes/advanced-papel-a.overlay.json`.

---

## 6. Fatias de implementação
Regras gerais: funções puras + escrita atômica + `schema` em todo JSON + comando em `factories/cli.py` + `app/run.py test` verde ao fim de cada fatia + nada em `raw/` + versão nova nunca sobrescreve entregue. Tokens = estimativa para o Sonnet [H]; máquina = medido onde [E].

| F | Nome | Arquivos | O que faz | Verificação | Aceitação medível | Tokens / máquina |
|---|---|---|---|---|---|---|
| **1** | **Fio fim a fim com 1 elemento** | `tests/golden/c14_split_cards.filter.txt` (capturar PRIMEIRO, com o código atual), `preflight.crop_window`, `cameras/wide.jpg` + `cameras.json` (wide, face_box), `recipes/podcasts/advanced-papel/recipe.json`, `graph.build_layered`, `captions.build_ass_final` + `apply_caption_fixes`, `overlay_hf.py` (só layer over, 1 template), `hf_elements.etiqueta_texto`, `render.render_layered` (+ fallback N1), `styles/_vendor/gsap`, fontes copiadas, `tests/test_advanced.py` (golden, ASS final, ordem do grafo) | Cria o C23 (comando do §1 + controle `split-cards-a`), põe no `clip-a.json` um `visual_plan` mínimo com **só** `b01-etiqueta` e `podcast_track` só split; base `under` = cor lisa | `app/run.py test`; `render --spec cuts/C23/_fontes/clip-a.json --recipe podcasts/advanced-papel --version a`; `ffprobe` do over.webm (ALPHA_MODE=1) e do mp4; still em 1,0 s | suíte verde com os 2 goldens byte-idênticos; `advanced-papel-a.mp4` com **829 quadros**, 27,63 ± 0,04 s; etiqueta visível no still 1,0 s; marca d'água visível; legenda em y≈960 com "PLANES" em 22,5 s; pré-voo do `split-cards-a` sem `logo_no_quadro` | 120–150 k · ~4 min |
| **2** | **Contratos e compilador** | `stylepack.py`, `styles/papel-meio-tom/{style.json,STYLE.md,fonts.json,templates/hyperframes/{pack.css,presets.js}}`, `visual_plan.py`, `motion.py`, `cli style-check`, `tests/fixtures/C23.visual_plan.json`, testes | Plano completo do `.beats.json` validado e compilado; itens sem template = AVISO e pulados | `app/run.py style-check papel-meio-tom`; `app/run.py render ... --version a` | 0 ERRO no plano real; testes: âncora `balled` occurrence 2 → 25,99 ± 0,034 s; `align:land` pousa no quadro da palavra; plano com "[patrocinador]" no texto → ERRO `marca_no_texto`; `pessoa_real` com `stamp_slam` → ERRO; motion.hash estável em 2 execuções | 100–130 k · s |
| **3** | **Bake + camada under + cena 1** | `bake.py`, `hf_elements` (mesa_papel, folha_rasgada, letras_resgate, risco_marcador, carimbo, flash_impacto, camera_mesa, linhas_movimento), `overlay_hf` (layer under, mp4) | B01–B03 completos no palco | `render`; stills 0,5 / 1,62 / 2,45 / 2,80 | 2 bakes = mesmo sha1; `check` 0 erro; letras e carimbo NEVER visíveis nos stills; carimbo pousa no quadro 72 (2,40 s ±1 quadro) | 130–160 k · ~7 min |
| **4** | **SFX** | `sfx_bus.py`, `assets/sons/sintetizados/*` + meta, `assets-scan`, bus na entrada do grafo | sons das cenas 1–3 por evento | `clip-score --clip C23 --recipe advanced-papel-a` | LUFS −14 ± 1, TP ≤ −1,0; bus ≤ voz − 10 LU; thud a 2,37 s (pico no espectrograma ±30 ms) | 60–80 k · ~7 min |
| **5** | **Capítulos e régua** | `hf_elements` (ficha_capitulo, fita_adesiva, regua_vida, marcador_regua, contador_rolo, aliancas, etiqueta_texto under, cartao_anuncio, circulo_marcador, rasgo_transicao stage) | B04–B06, B09–B14 (sem o modo full) | stills 3,1 / 4,5 / 6,9 / 8,6 / 9,9 / 11,4 / 13,2 / 14,2 / 15,1 / 16,0 / 18,6 | contador pousa "22" no quadro 396 (13,19 s ±1) e "25" no 479 (15,97 s ±1); texto ≥ 34 px; nada do palco na faixa 870–1050 com texto | 140–170 k · ~8 min |
| **6** | **Modos do podcast** | `build_layered` (full, card), `build_ass_final` (pos por modo), `preflight.advanced_findings` (+ `window_for_mode`, face boxes, visibilidade), `hf_elements` (carimbo over, rasgo full, moldura_card), cx `wide` | B07, B08, B15-card, B18-rasgo | stills 9,95 / 10,5 / 11,10 / 20,3 / 24,05; `preflight.md` | 0 ERRO no pré-voo; `podcast_visivel_min` ≥ 0,95 neste clipe; legenda em y≈1640 em 10,5 s; nenhum `logo_no_quadro` com cx 1470 e no full; card com fitas fora da marca d'água | 140–170 k · ~8 min |
| **7** | **Miami** | `bake` (sun_dots, skyline, sea), `hf_elements` (zoom_furo, sol_meio_tom, mar_listras, skyline_rasgado, palmeira, notas_voando, aviao_jato, pull_back) | B15–B17 | stills 19,90 / 20,2 / 20,6 / 21,9 / 22,6 / 23,6 | jato atravessa o quadro entre 22,13 e 22,93; 8 notas pousadas em 22,4; nenhuma peça com fade | 130–160 k · ~8 min |
| **8** | **Callback e fecho** | `hf_elements` (seta_marcador, recorte_meio_tom com `frame_grab` + `sprites.json`), b17/b18 | B18 completo; plano inteiro sem itens pulados | stills 24,1 / 24,6 / 25,99 / 26,6 / 27,2 / 27,6 | 0 AVISO "sem template"; recorte do Briggs só desliza (lint `pessoa_real` ok); carimbo ANOTHER RUN no quadro 816 (27,20 s ±1) | 90–120 k · ~8 min |
| **9** | **QA e storyboard** | `scorecard` (motion_events, visibilidade), `cli storyboard`, brief do revisor frio em `.claude/skills/clip-preflight/` (seção N3) ou `docs/skills/revisor-n3.md`, `style-check --render-fixture` | storyboard 30 quadros (§7.2) do MP4 final; determinismo | `storyboard --clip C23 --recipe advanced-papel-a`; `style-check papel-meio-tom --render-fixture` | sheet gerada; 2 renders da fixture com sha1 iguais nos 7 stills (ou SSIM ≥ 0,999 se o VP9 variar [H]); `render_x_tempo_real` gravado no pack | 80–100 k · ~15 min |
| **10** | **Pacote do A/B** | `split-cards-a` (refeito se o clip-a mudou), `.md` dos dois, `avaliacao/publicados.csv` (2 linhas "não postado"), seção curta em `app/ARCHITECTURE.md` | controle e variante prontos, só a variável visual difere | diff dos `.clip.json` (só `visual_plan` difere); `clip-score --clip C23 --all` | título, CTA, legenda (mesmo ASS de eventos), corte e loudnorm iguais nos dois; os dois com 0 ERRO | 40–60 k · ~3 min |

Total: **≈ 1,0–1,3 M tokens [H]** e ~70 min de máquina somados. Se o crédito acabar, parar ao fim de qualquer fatia: existe MP4 válido desde a F1. Ordem de corte se precisar reduzir: F7 (Miami vira cartão "MIAMI LIFE" + jato só) → F8 (sem recorte meio-tom) → F6-card.

---

## 7. Teste e avaliação

### 7.1 O que o pré-voo e o clip-score devem dizer neste clipe
| Checagem | Esperado |
|---|---|
| `first_word_s` | 0,07 (≤ 0,3) |
| `dur_s` | 27,6 (20–45) |
| `lufs_i` / `true_peak_db` | −14 ± 1 / ≤ −1,0 |
| `visual_gap_max_s` | ≤ 1,8 (meta 4,5) |
| `wpm` | dentro de 160–330 (medir) |
| `podcast_visible_ratio` | ≥ 0,95 (mínimo 0,60) |
| ERRO | 0 (`logo_no_quadro`, `elemento_cobre_rosto`, `marca_no_texto`, `cobre_legenda`, `pessoa_real_animada`, `emenda_em_fala`) |
| AVISO aceitos | `corte_em_palavra_incerta` nos "I"; `emenda_em_fala` AVISO da emenda 2; `card_duracao` no controle split-cards |
| `/clip-preflight` (7 perguntas) | respostas do §1.1 sem incerteza |

### 7.2 Quadros a conferir no MP4 final (tempos exatos, s)
`0.10` etiqueta entrando · `0.50` · `1.62` BALLING completo · `2.40` carimbo NEVER pousado · `2.80` whip/Zach · `3.20` ficha 1 · `4.60` ficha 2 · `5.95` fita TITLE AGAIN · `6.95` ficha 3 + rosto do Zach livre · `8.70` régua desenhando · `9.55` rabisco no 3 · `9.95` FULL + carimbo + flash · `10.50` legenda em y 1640 · `11.10` rasgo no meio · `11.50` alianças · `13.20` 22 pousado + marcador · `14.20` SHE WAS 21 · `15.10` FIRST SON · `15.97` AGE 25 · `18.20` pan · `18.65` 30s pintado · `19.95` furo abrindo · `20.40` card + Miami montando · `21.90` notas · `22.60` jato sobre o sol · `23.60` pull back · `24.05` rasgo/troca de plano · `24.70` seta (rosto livre) · `25.99` NEVER BALLED · `26.60` recorte do Briggs · `27.20` ANOTHER RUN · `27.60` último quadro.
Em cada um: marca d'água inteira visível; legenda legível; nenhum texto sobre rosto; nenhuma marca; sem quadro vazio; nada cortado na borda (90% action-safe).
Comando: `ffmpeg -ss <t> -i advanced-papel-a.mp4 -frames:v 1 -q:v 2 _fontes/qa_<t>.jpg` → `storyboard` monta a folha 6×5.

### 7.3 Revisor frio (subagente separado, só leitura)
Recebe: storyboard, 30 stills, roteiro com tempos, público ("homem 18–34 EUA, fã de boxe, rolando o feed sem som"). Dá nota 1–10 em: gancho 3 s, leitura no celular (360 px), clareza da história, movimento, variedade, sincronia, "parece feito por IA?" (quanto menor melhor). Lista os 3 piores problemas com tempo. Barra: ≥ 7 em todos e ≤ 3 em "parece IA" [H]. No máximo 2 rodadas de correção.

### 7.4 A/B proposto
- **Controle:** `cuts/C23/split-cards-a.mp4` (N1; cartões ASS dos `fallback_cards`). **Variante:** `cuts/C23/advanced-papel-a.mp4` (N3).
- **Variável única:** o pacote visual (palco animado + modos do podcast + sfx de evento). Iguais: corte (mesmos `segments`), legenda (mesmos eventos ASS), título, CTA, marca d'água, loudnorm, horário de post, conta.
- `standard-cards` fica fora: o close do Zach com a camiseta reprova a janela standard [E: regra do pré-voo].
- **Métrica:** retenção média e % "viewed vs swiped" do YouTube Studio em D+1 e D+7, mesma idade; views só como secundária. n=1 par não prova nada [E: B §0]: registrar com `variavel_testada = "nivel_N3_papel"` e decidir só após ≥ 3 pares [E: A E13].
- **Quando postar:** só depois da resposta da Reach (regra 11). Até lá, as duas linhas em `publicados.csv` com `observacao = "laboratorio; aguardando Reach regra 11"`.

---

## 8. Riscos, o que não sei, perguntas

### 8.1 Riscos
| # | Risco | Prob./impacto | Mitigação |
|---|---|---|---|
| R1 | Aprovador da Reach lê o estilo como "vídeo de IA" (regra 11, banimento permanente) | média / catastrófico | modo laboratório; podcast visível ~98%; pessoa real nunca animada; nada de imagem gerada; manifesto `overlay.json` como prova de origem; perguntar antes de postar |
| R2 | Render HF lento ou trava (Chrome sem tela, 4 núcleos) | média / médio | `--workers 2`, timeout 1200 s, uma camada por vez, fallback N2/N1; medir na F3 |
| R3 | Excesso de elementos vira ruído (o espectador perde a fala) | alta / médio | barra do revisor frio; `densidade_alta`; ordem de corte do §6 |
| R4 | Legenda escreve "ALANA"/"CHAN" com grafia errada | média / baixo | ouvir; `caption_fixes`; nomes nunca em cartão |
| R5 | `wide` mal medido → logo do Zach na janela | baixa / alto | medir no quadro cheio na F1; `logo_findings` roda com a câmera nova |
| R6 | VP9 com alfa decodificado sem alfa (esqueceu `-c:v libvpx-vp9` antes do `-i`) | média / alto | teste de grafo checa a posição do decoder; still com transparência na F1 |
| R7 | Mudança no `render()` quebra N1 | baixa / alto | desvio só por `overlay.engine`; 2 goldens |
| R8 | GSAP/fontes do cache npx mudam de caminho | baixa / médio | copiar uma vez para `styles/` com sha1 |
| R9 | Meio-tom de quadro do podcast parece "filtro barato" | média / baixo | só 1 recorte (B18); revisor frio decide |
| R10 | Excesso de sfx cansa | média / baixo | bus ≤ voz − 10 LU; cortar `type_key` e `flutter` primeiro |

### 8.2 Hipóteses marcadas (o que eu não sei)
- [H] A fala de 2,79–7,56 s é do **Zach** (o plano é o close dele e o Briggs responde "like you said"); confirmar ouvindo.
- [H] "private **plays**" é "private **planes**"; ouvir antes de ativar o `caption_fixes`.
- [H] Grafias "Alana" e "Chan".
- [H] Caixas de rosto e de logo do plano aberto (valores do §5.8 estimados em quadro de 640 px).
- [H] Custo de render 6–9x (under) e 4–6x (over); só o 4,4x do overlay leve é medido.
- [H] O HF não busca rede com famílias de nome próprio via `@font-face` e com GSAP local; conferir o log do primeiro render.
- [H] `npx --yes hyperframes@0.10.2` resolve do cache sem rede.
- [H] O encode VP9 do HF é determinístico entre dois renders; senão, comparar por SSIM.
- [H] Licença GSAP 3.15 permite uso comercial grátis (desde 3.13 é "free for all"); confirmar o arquivo de licença no pacote.
- [H] `podcast_visivel_min = 0,60` é palpite herdado do A.
- [H] Arial Black/Impact/Georgia: uso local do sistema para renderizar pixels está coberto pela licença do Windows; não redistribuímos o arquivo.

### 8.3 Perguntas que só o usuário decide
1. **Reach:** mandar a pergunta sobre "animação e colagem desenhadas em código, sem imagem/voz/vídeo de modelo" antes ou depois de ver o C23 pronto?
2. **Fontes:** OK usar Arial Black/Impact/Georgia do Windows (uso local) + EB Garamond/JetBrains Mono OFL do pacote do HyperFrames? Ou prefere baixar OFL de "período" (IM Fell, Courier Prime)?
3. **Recorte meio-tom do Briggs** feito de um quadro do próprio episódio (rindo, positivo): pode? (é material da campanha; só desliza e assenta).
4. **Modo full** (podcast 9:16 por 1,1 s com a legenda descida para y 1640): aceita a legenda mudar de altura por 1 s?
5. **Legenda conta como "marca escrita"?** Se não contar, o clipe do UFC (nota 2) volta para a fila; se contar, precisamos de um filtro na legenda também (hoje não existe [E]).
6. Confirmar `podcast visível ≥ 60%` e a regra "pessoa real nunca animada" como regras duras do projeto.
7. Ouvir 3 trechos (2,8 s, 11,7 s, 22,5 s) e confirmar Zach/Alana/planes.
