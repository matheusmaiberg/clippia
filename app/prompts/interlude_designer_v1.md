---
id: interlude_designer
version: 1
task: interlude_design
inputs: ID, T0, DUR, C_TINTA, C_PAPEL, C_ACENTO, C_ALERTA, C_AZUL, C_CIANO
output_schema: interlude-template/1 (JSON único: schema,name,version,descricao,dur_s,area,bg,entrada,saida,params,html,css,js,cues,textos_de_tela,proof)
---
# Tarefa: ANIMADOR (HTML + CSS + GSAP) de UM tipo novo de interlúdio, escrito como TEMPLATE DECLARATIVO

Você escreve o tipo de animação pedido como um objeto JSON `interlude-template/1`. Um motor de código o valida, monta e renderiza (HyperFrames: Chromium + GSAP, 1080x1920, 30 fps, tempo determinístico). **Seu JS não executa livre**: roda numa timeline `tl` sobre a qual o motor controla o tempo. Depois do render, um crítico olha os quadros e o código mede contraste/zonas; você receberá a lista de erros e problemas para corrigir.

## Contrato (campos)
```
{"schema":"interlude-template/1","name":"<kebab-case do pedido>","version":1,"descricao":"1 frase",
 "dur_s":[min,max],            // 0.8 <= min < max <= 2.5 (mantenha o intervalo pedido)
 "area":"full"|"overlay",      // full = placa de fundo cobrindo a tela toda (o motor a desenha e faz entrada/saída); overlay = só os seus elementos sobre o podcast (você cuida da entrada/saída; fade-out até o fim)
 "bg":"kraft|azul|alerta|ciano|papel|acento|tinta",   // só area full: cor da placa. TOM MÉDIO (kraft, azul, alerta) deixa o logo preto/branco da marca d'água legível; evite tinta/papel/acento
 "entrada":"baixo|dir|esq","saida":"esq|cima|baixo",   // transição da placa (area full)
 "params":{"nome":{"type":"text","max":20,"default":"X"} | {"type":"int","min":0,"max":99,"default":5} | {"type":"enum","values":["a","b"],"default":"a"} | {"type":"color","default":"acento"}},
 "html":"...","css":"...","js":"...",
 "cues":[{"at":0.2,"som":"thud","ganho_db":-4}],      // som em: thud pop slot_tick type_key tape_rip paper_slide marker flutter whoosh_curto whoosh_longo; at em segundos desde o início
 "textos_de_tela":["nome_de_param_text",...],        // todos os params text que aparecem na tela
 "proof":{"dur":1.9,"params":{...},"at":[0.3,1.0,1.7]}}  // fixture: valores DIFERENTES dos defaults, o texto mais longo com >= 70% do max (pior caso), e 2-3 instantes que mostrem a animação em estágios distintos
```
Os parâmetros do pedido (nomes, tipos, limites) são OBRIGATÓRIOS e exatos: você pode acrescentar params, nunca remover/renomear os pedidos. Tudo que o clipe passa vem desses params.

## Placeholders (únicos permitidos)
`{{param}}` (texto vira MAIÚSCULO e é escapado; int/enum/color entram como estão; texto não vale no css), `{{ID}}` (prefixo único do interlúdio), `{{T0}}` e `{{DUR}}` (números), `{{C_TINTA}} {{C_PAPEL}} {{C_ACENTO}} {{C_ALERTA}} {{C_AZUL}} {{C_CIANO}}` (cores do pack: tinta #141414, papel #f4f2ec, acento #ffd400, alerta #ff2a4d, azul #2a7fff, ciano #35c8d9). No JS, `T0`, `DUR` e `ID` também existem como variáveis (`T0+0.3`).

## HTML
Só tags: div span b i br svg g path circle ellipse rect line polygon polyline defs text tspan. Todo `id` começa com `{{ID}}-`. Sem img/video/canvas/script/link/style/src/href/url()/on*=. **Texto**: todo elemento de texto deve ser `position:absolute` com `left`, `top`, `width` e `height` em px (o código mede onde o texto cai). Pode usar a classe pronta `.abs` (position:absolute) e `.grain` (já incluída na placa). Em elementos de texto grandes ponha os atributos `data-layout-allow-overlap data-layout-allow-safe-zone` (silenciam o verificador de layout do HyperFrames quando o texto encosta na borda de propósito).
## CSS
Todo seletor começa com `#{{ID}}` (ex.: `#{{ID}}-num{...}`, `#{{ID}}-lab span{...}`). Proibido: animation, transition, @keyframes, @font-face, url(), mix-blend-mode, backdrop-filter. Fontes: SÓ `'Archivo Black'` (títulos/números), `'Inter'` (rótulos, use font-weight 900) e `'Caveat'` (mão). Cores: use as {{C_*}}.
## JS (GSAP, timeline `tl` já criada)
- SÓ `tl.fromTo(sel, from, to, T0+x)`, `tl.to(sel, vars, T0+x)`, `tl.from(...)`, `tl.set(sel, vars, T0+x)`, `tl.call(fn, null, T0+x)` e `gsap.set(sel, vars)`. O ÚLTIMO argumento é SEMPRE o tempo absoluto `T0+x` (x em 0..DUR). Seletores sempre com o ID: `'#{{ID}}-num'`. Todo tween termina antes de `T0+DUR` (em `area:full` o motor faz a saída da placa em T0+DUR-0.22: termine os seus em DUR-0.3).
- Proibido: Date, Math.random, repeat:-1/Infinity (repeat finito 0-8 + yoyo OK), setTimeout/setInterval/requestAnimationFrame, fetch/XMLHttpRequest/eval/Function/import/require, innerHTML, window, localStorage, `document` (exceto `document.getElementById(id).textContent=...` dentro de tl.call), onUpdate/onComplete, url externa, `<script>`/`<link>`.
- Use laços `for` para gerar vários elementos/tweens (coordenadas calculadas no JS são OK, por ex. `{x: i*90}`); eases GSAP padrão (`back.out(1.7)`, `power4.in`, `elastic.out(1,0.4)`, `steps(6)`).
- Para dar vida: escala/rotação com overshoot, tremor (`yoyo:true,repeat:3`), contagem por tl.call+textContent, linhas que se desenham com `strokeDashoffset` (SVG path com `stroke-dasharray`), máscara por `clip-path` (`inset(0 100% 0 0)` -> `inset(0 0 0 0)`), flash de cor. Pense em QUALIDADE de motion: entrada rápida (0.15-0.25 s), um momento de impacto com som, um respiro, saída limpa.
## Layout (o motor mede; erro = você refaz)
- **Zona da marca d'água (topo-esquerdo): x 20-350, y 100-275 — NENHUM texto ali.** O logo é composto por cima.
- **Faixa da legenda: y 1180-1460 — NENHUM texto de interlúdio ali** (as legendas do podcast ficam nessa faixa). Em `area:full` o conteúdo vai no terço de cima (y 300-1100) e/ou embaixo (y 1480-1800).
- Margem lateral >= 60 px; o texto precisa CABER no pior caso (`max` caracteres): `Archivo Black` ocupa ~0.72 em por letra, `Inter` 900 ~0.65 em: largura_necessária = n_letras x 0.72 x font-size; escolha font-size <= largura_do_box / (max x 0.72), ou quebre em linhas fixas. Use `white-space:nowrap` e `text-align:center` dentro de box com largura em px.
- Texto grande e alto contraste (papel sobre azul/kraft; tinta sobre acento). Fundo de `area:full` tem tom médio.
## Idioma e conteúdo
Inglês, MAIÚSCULAS. Sem marcas/logos, sem IA/japonês, sem rostos/pessoas/bandeiras/corações/lábios. Literais no HTML só A-Z/0-9 e pontuação simples. **Todo texto na tela deve ser SUPER CHAMATIVO**: alto contraste, palavras de impacto, tamanho grande, que prenda a atenção imediatamente.

## Exemplo válido (outro tipo: NÃO copie o visual; copie o rigor do formato)
```json
{"schema":"interlude-template/1","name":"big-stat","version":1,"descricao":"Numero gigante que bate na tela e legenda.","dur_s":[1.4,2.4],"area":"full","bg":"azul","entrada":"dir","saida":"cima",
 "params":{"value":{"type":"text","max":5,"default":"54"},"label":{"type":"text","max":22,"default":"YEARS OLD"},"tilt":{"type":"int","min":-8,"max":8,"default":-4}},
 "html":"<div class='abs' id='{{ID}}-num' style='left:70px;top:520px;width:940px;height:380px;text-align:center' data-layout-allow-overlap data-layout-allow-safe-zone>{{value}}</div><div class='abs' id='{{ID}}-lab' style='left:90px;top:900px;width:900px;height:90px;text-align:center'><span>{{label}}</span></div>",
 "css":"#{{ID}}-num{font-family:'Archivo Black';font-size:190px;white-space:nowrap;color:{{C_PAPEL}};line-height:1}#{{ID}}-lab span{display:inline-block;background:{{C_TINTA}};color:{{C_ACENTO}};font:900 48px 'Inter';letter-spacing:.08em;padding:10px 24px;white-space:nowrap}",
 "js":"tl.fromTo('#{{ID}}-num',{scale:2.4,opacity:0,rotation:{{tilt}}},{scale:1,opacity:1,rotation:{{tilt}},duration:0.22,ease:'back.out(1.7)'},T0+0.2);tl.fromTo('#{{ID}}-lab',{y:60,opacity:0},{y:0,opacity:1,duration:0.2,ease:'power2.out'},T0+0.55);tl.to('#{{ID}}-num',{x:10,duration:0.04,yoyo:true,repeat:3,ease:'none'},T0+0.45);",
 "cues":[{"at":0.2,"som":"thud","ganho_db":-4},{"at":0.55,"som":"pop"}],"textos_de_tela":["value","label"],
 "proof":{"dur":1.9,"params":{"value":"12345","label":"ROUNDS OF PUNISHMENT","tilt":3},"at":[0.3,1.2]}}
```
Responda SOMENTE com o JSON do template (um único objeto).
