---
role: Product
schema: interludes/1
version: 1
source: docs/planejamento/05_interludios/interludios-swarm-C24.md
---
# Interlúdios do C24 criados pelo swarm (tipos novos de animação, 2026-12-01)

> HISTÓRICO: o comando `swarm interludes`, o agente `interlude_designer` e as capacidades `interlude_plan/design/critic` foram REMOVIDOS em 2026-12-10 (PRD swarm-simplificacao rev. 5). Este registro descreve o que existiu.

Comando: `py -3.12 -I -X utf8 app/run.py swarm-interludes --campaign shannon-briggs --clip C24 --candidates 2 --new-types 3 [--render]`. Registro completo por chamada: `Campanhas/podcast/double-coverage/campanhas/shannon-briggs/runs/20261130-234201_swarm/interludes_swarm.json`. Status: LAB (regra 11 da Reach; ninguém assistiu ao clipe).

## Arquitetura entregue
- **Contrato `interlude-template/1`** (`app/factories/motion/ai_templates.py`, JSON em `motion/catalog_ai/<tipo>.json`, somado ao CATALOG por `interludes.py`): html/css/js como TEMPLATE com `{{param}}`, `{{ID}}`, `{{T0}}`, `{{DUR}}`, `{{C_*}}` (pack). O código valida: tokens proibidos, tags, seletores CSS com ID, fontes, tamanho, textos A-Z + compliance, cues de som, fixture `proof`, zonas (marca d'água [20,100,350,275]; faixa de legenda y 1180-1460) e **sonda do JS em node:vm** (tl/gsap falsos: só tweens com tempo absoluto T0+x dentro da janela). Nenhum código Python de modelo é executado.
- **Prova** (`ai_proof.py`, `interlude-proof [--type|--file]`): lint + sonda + stills (HyperFrames snapshot) + `hyperframes check` (overflow/contraste viram ERRO) + medidas (contraste, preenchimento, movimento, luminância da zona da marca) + JPEGs compostos sobre quadro real com guias para o crítico de visão.
- **Agente** `interlude_designer` (3 prompts `interlude_*_v1.md`; capacidades `interlude_plan/design/critic` no routing): planejador (2 candidatos em paralelo) -> designer (best-of-2 em paralelo por tipo) -> 1 crítica visual + 1 reparo -> montagem + pré-voo com reparo. Fase opcional `interludes` no swarm.json.

## O que o swarm propôs (plano escolhido: ultra-550b, 2 voltas)
Candidatos: ultra-550b (power-meter, sparring-tag, age-badge; 0 erros após 1 reparo) e super-vl (champ-stamp, math-roll, round-bell; 0 erros); ganhou o primeiro por desempate de código. Itens finais no clip-i-swarm.json: **i1 power-meter** em «the power is the last thing to go» (1,8 s), **i2 sparring-tag** em «with a young lion…» (2,0 s), **i3 speech-bubbles** com a fala literal «how could you hit this hard at this age» (1,8 s); lower-cards: quote «THAT'S WHAT KEEPS ME GOING» e card «NO SPARRING PARTNERS»; gancho «SHANNON BRIGGS 54 / COMEBACK POWER». age-badge foi removido (recusado).

## Tipos novos
| tipo | resultado | tentativas | por quê |
|---|---|---|---|
| power-meter | ACEITO | 2 slots, 1 e 2 rodadas | 0 erros de código, nota visual 6; crítica: contraste e composição fracos |
| sparring-tag | ACEITO | 4 rodadas (slot 1) | 0 erros após reparos (texto na marca d'água, sem animação, vazio); nota 6 |
| age-badge | RECUSADO | 2 slots x 4 rodadas | sempre 1-3 erros duros (textos_de_tela, texto na faixa de legenda, overflow, js_estoura) |

Contact sheets: `Campanhas/podcast/double-coverage/campanhas/shannon-briggs/runs/20261130-234201_swarm/interludes_swarm/power-meter-sheet.jpg`, `sparring-tag-sheet.jpg`; recusado em `.../recusados/`; miniaturas do MP4 em `.../interludes_swarm/miniaturas/`.

## Requisições
Contador diário foi de 11 para 189 neste trabalho (~178, incluindo runs que quebraram por bugs meus e, possivelmente, outros agentes). Último run (cache reaproveitado): 67 = ultra-550b 23, super-vl (crítico de visão) 4, 40 de falhas/cadeia; por fase: designer 21, crítico 4, reparo do plano 2. **gemma-4-31b deu HTTP 429** em todo slot 2, que caiu para o ultra: o best-of-2 NÃO teve diversidade de modelo.

## Vereditos de visão e pré-voo
Crítico (super-vl) nos stills: nota 6/10 nos dois aceitos, problemas `media` (baixo contraste, composição fraca, legenda). Pré-voo: **0 ERRO**, 7 AVISO (card de 11,8 s > 5 s, emenda em fala, gancho sem sujeito...). MP4: `Campanhas/podcast/double-coverage/campanhas/shannon-briggs/cuts/C24/standard-interludes-c.mp4` (render 98 s). clip-score: LUFS -16,7 e buraco visual máx. 6,07 s (avisos). visual_check do MP4: `revisar` (camiseta com DraftKings no quadro 0, texto sobre o rosto no gancho) — o problema da camiseta é do corte (cameras), não do interlúdio.

## Honestidade de qualidade
Os dois tipos aceitos são fracos: power-meter é uma barra de gradiente com rótulo pequeno e muito vazio azul; sparring-tag é uma etiqueta de papel pequena (quase não aparece no corte). O speech-bubbles (existente) ficou o melhor. O i2 (sparring-tag) não aparece nas miniaturas amostradas. Falta: re-crítica visual após o reparo, diversidade real de modelos, ensinar o designer a ocupar o quadro (composição) e métricas de pixel de composição.
