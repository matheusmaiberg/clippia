---
role: Product
schema: advanced/1
version: 1
source: docs/planejamento/07_avancado/plano-avancado-C24.md
---
# Plano avançado C24: "comeback at 54" (`advanced-papel`, LAB)

Spec: `Campanhas/podcast/double-coverage/campanhas/shannon-briggs/cuts/C24/_fontes/clip-adv.json` (cópia do `clip-ai-draft.json` + `visual_plan/1`).
Corte igual ao rascunho (3 trechos, cold open do Zach); 25,68 s finais a 1,15x (770 quadros). Layout split-stage: podcast em cima o tempo todo, mesa de papel embaixo.
Mudanças no rascunho: `recipe` passou a `podcasts/advanced-papel`; `hook: []`, porque a receita desliga o hook e "COMEBACK ANNOUNCED" exagerava (ele diz *hopefully*); `interludes` removido (não é lido por esta receita).

## Narrativa (diferente do C23)
O C23 era uma linha do tempo (régua de idades, capítulos). O C24 é uma **prova de força em 4 tempos**: quem ele é e quantos anos tem → a volta (datas) → a tese do Zach ("o poder é a última coisa a ir") → a prova (sparring com jovens, "como você bate tão forte nessa idade?", contador crava 54) → payoff "I STILL HAVE IT".

## Storyboard (tempos do vídeo FINAL, resolvidos pelo `advanced.resolve` nas palavras tocadas; 0 avisos de âncora)
| beat/cena | t (s) | âncora `say` | o que entra na mesa | som |
|---|---|---|---|---|
| s1 gancho | 0,00 | (início) | folha rasgada amarela + etiqueta datilografada **SHANNON BRIGGS, 54 / FORMER HEAVYWEIGHT CHAMP** | tape_rip, type_key |
| s1 | 0,93 | "knockouts" (pouso) | carimbo **1ST ROUND KO** + flash + tremor | thud |
| s2 a-volta | 3,33 | "last two weeks" | ficha **THE LAST / TWO WEEKS** | paper_slide |
| s2 | 5,39 | "back in the gym" | ficha **I'M BACK / IN THE GYM** | pop |
| s2 | 7,13 | "january" | ficha **HOPEFULLY / JANUARY, FEBRUARY** | pop |
| s3 o-poder | 7,93 | "the power is" | letras de resgate **POWER** (uma a cada 0,07 s) | pop por letra |
| s3 | 8,83 | "go" (1ª tocada, pouso) | carimbo **LAST THING TO GO** + flash + tremor | thud |
| s4 a-rotina | 10,07 | "do the math" | fita **DO THE MATH** | tape_rip |
| s4 | 11,56 | "i go to the gym" | etiqueta **I GO TO THE GYM / ONCE EVERY OTHER MONTH** | type_key |
| s4 | 14,10 | "spar" (pouso) | carimbo **I SPAR** | thud |
| s5 o-sparring | 16,27 | "i hold my own" | recorte meio-tom do Briggs rindo desliza da esquerda (pessoa real: só desliza, rot 4°) | paper_slide |
| s5 | 18,50 | "yo champ" | etiqueta amarela com fita **"YO CHAMP, / IT'S NOT FAIR"** | tape_rip, type_key |
| s6 a-idade | 20,67→22,27 | "how could you" → pouso "age" | contador rola 47→54 (1 número a cada 0,2 s enquanto ele fala) e crava **54**, que fica até o fim | slot_tick, thud |
| s7 ainda-tenho | 23,53 | "i can't get sparring" | etiqueta **CAN'T GET SPARRING. / CAN'T GET WORK.** | type_key |
| s7 payoff | 25,20 | "still" (pouso) | carimbo **I STILL HAVE IT** + flash + tremor | thud |

Medido na validação em memória (`resolve`, `validate`, `preflight.advanced_findings`, `build_html`, sem render): 16 itens, 0 ERRO, 0 aviso de âncora, podcast visível 100% (nenhum item `over`: rosto e marca d'água livres), maior lacuna visual 2,4 s (0,93→3,33, coberta pelo corte de câmera Zach→Briggs em 1,6 s), 165 eventos de som (~140 são teclas de datilografia).

## Reaproveitado do C23
Folha amarela no quadro 1, etiqueta datilografada, carimbo com flash/tremor nos pousos, fichas com slide, letras de resgate, fita, contador com slot_tick, o mesmo sprite `briggs_riso_wide` e o banco de sons. **Não** reaproveitados: régua da vida (a régua do motor vai só de 18 a 45, e 54 cairia fora do quadro), Miami (sol/mar/skyline/palmeiras), notas e jato.

## Riscos
1. **Regra 11 / LAB:** a receita é laboratório; **não postar até a Reach responder** se overlay em código conta como "AI-generated". Controle do A/B: renderizar também `split-cards-a` do mesmo corte.
2. **"54" não é dito no trecho.** É fato do episódio (~2245 s: "Here I am now, 54"). Pela data de nascimento que eu lembro (4/12/1971, **conferir**), ele faz 55 em 4/12/2026: postado depois disso, "54" no título, na etiqueta, no contador e na CTA fica errado.
3. **Pré-voo do corte (já existente):** AVISO `marcador_orfao` ("I mean..." abre emenda) e `emenda_em_fala` (emenda 1 em -40/-21 dB). O cold open "You got the most first round knockouts ever" só se explica pela etiqueta; o carimbo evita o "most ever" (alegação do Zach). Rodar `/clip-preflight` e responder as 7 perguntas antes do render.
4. **Sprite de outro momento:** o recorte é o Briggs rindo em 1396,5 s (cena do C23), não deste trecho. É positivo, mas os sprites ficam em `recipe.json` (globais, todos assados em todo render). Isso é dívida: deveriam morar no `clip.json`.
5. Carimbos longos (15-16 letras) foram com `escala 0.9`, porque a fórmula de fonte do `carimbo` subestima a largura da Arial Black. Conferir no storyboard se não vaza da borda.
6. Datilografia: o `sfx` `cada_letra` soa 1 tecla por caractere; usei `step_s 0.02` (no C23 o padrão de 0,2 s espalhou teclas por ~8 s).

## Como renderizar (o Sonnet executa; ~4 min de máquina: check ~1 min + overlay ~2,5 min + ffmpeg ~20 s)
```
py -3.12 -I -X utf8 app/run.py render --campaign shannon-briggs --spec Campanhas/podcast/double-coverage/campanhas/shannon-briggs/cuts/C24/_fontes/clip-adv.json --recipe podcasts/advanced-papel --version a --preflight-only
# ler cuts/C24/_fontes/preflight.md com a skill /clip-preflight; se não houver ERRO:
py -3.12 -I -X utf8 app/run.py render --campaign shannon-briggs --spec Campanhas/podcast/double-coverage/campanhas/shannon-briggs/cuts/C24/_fontes/clip-adv.json --recipe podcasts/advanced-papel --version a --out Campanhas/podcast/double-coverage/campanhas/shannon-briggs/cuts/C24/advanced-papel-a.mp4
```
Depois: conferir `advanced-papel-a.overlay.json` (`nivel_entregue: N3`, `check_ok: true`) e o storyboard, e rodar `clip-score`. Se o motor falhar, sai N2 (palco liso), nunca sem MP4.
Sem `--out`, o `--version a` já grava `cuts/C24/advanced-papel-a.mp4`. Se o snap mexer nas emendas, as âncoras `say` acompanham sozinhas (o `t_ref` é só reserva).

## 3 decisões para o usuário
1. **16 itens em vez de 8-14?** Com 14 (sem a folha do gancho e sem a ficha "JANUARY, FEBRUARY") o ritmo continua ≤ 2,5 s, mas a data da volta, que é a notícia, sai da tela. Recomendo 16.
2. **Idade na tela:** manter "54" (título, etiqueta, contador, CTA) e postar até 3/12, ou trocar por algo sem número ("AT THIS AGE?") para não envelhecer. Recomendo conferir a data de nascimento e decidir antes de renderizar.
3. **Sprite próprio do C24:** aceitar o `briggs_riso_wide` (rápido, já provado) ou assar um quadro deste trecho (ex.: ~457 s, "yo champ"). A segunda opção exige mexer em `recipe.json`, o que é código e precisa do seu OK. O ideal seria mover `sprites` para o `clip.json`.
