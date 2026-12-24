# Retirement (tl186) — breakdown completo pra gerar uma nova versão

> **Prompt pro Claude que vai montar a nova versão:** Recrie um Short sobre
> [MOMENTO] seguindo EXATAMENTE a receita abaixo (mesma estrutura de lanes,
> headline, legendas palavra-a-palavra, B-roll, transições, música e logo).
> Primeiro monte a base merged com os cortes do raw; depois empilhe os
> overlays nos tempos relativos indicados. Troque só as variáveis marcadas
> como [VAR]. Não adicione SFX, shapes ou efeitos que não estejam aqui —
> este Short não tem nenhum dos três.

Fonte dos dados: timeline `tl186` ("Retirement") do projeto Concat
`DC 002` (`C:\Users\mathe\Desktop\Concat\DC 002`), lida via MCP em 2026-12-20.
Tempos em segundos na timeline. Publicado: `DA0tntT6Rvg`
("Jake Paul Retires If He Loses to Cedric Doumbe #doublecoverage").

## 1. Canvas e projeto

- Projeto: `DC 002`, 1080×1920 (vertical), 60 fps, fundo preto
- Duração final: **13,3167s**
- Episódio-fonte: ep001 (Jake Paul, Double Coverage), arquivo
  `C:\Users\mathe\Videos\Cortes\podcast\double-coverage\jake-paul\bruto\raw.mp4` (1920×1080)

## 2. Mídias usadas

| MediaId | Arquivo | Tamanho/duração | Uso aqui |
|---|---|---|---|
| m272 | `DC 002\media\merged-1797732138792092600\merged.mp4` | 1080×1920, 13,317s, 60fps | **Base inteira** (vídeo+áudio do podcast já cortado e verticalizado) |
| m420 | `assets\...\jet-goc2KOZiaHk.mp4` | 608×1080, 15,574s | B-roll "jet" (2 inserts) |
| m418 | `assets\...\doumbe-faceoff-SY00fMehkDg.mp4` | 608×1080, 11,294s | B-roll faceoff com Cedric Doumbe (1 insert) |
| m124 | `Music for Shorts\...\polozhenie guitar.mp3` | 150,071s | Música de fundo, trecho a partir de 13,6833s |
| m530 | `identidade\logo-overlay-1080x1920.png` | 1080×1920 (frame cheio) | Logo Double Coverage, overlay full-frame |

## 3. Mapa de lanes (de cima pra baixo)

| Lane | Index | Papel | Muted |
|---|---|---|---|
| t532 | 0 | Logo overlay (imagem full-frame) | não |
| t496 | 1 | Headline (caixa de texto no topo) | não |
| t487 | 2 | Transições Fade to Black | não |
| t475 | 3 | Áudio destacado da base ("Merged clips" take sound) | não |
| t190 | 4 | Legendas palavra-a-palavra | não |
| t189 | 5 | B-roll (vídeos de insert) | **sim (lane mutada)** |
| t188 | 6 | Vídeo principal merged (picture) | não (clip muted/vol 0) |
| t187 | 7 | Música | não |

Estrutura-base (importante): a picture principal (t188) está **muted
(vol 0)** e o som vem **destacado** numa lane própria (t475, clip c486,
`take: sound`, link `sound_of` → c271), em duração cheia 0–13,3167s.
A lane de B-roll (t189) é mutada inteira — B-roll entra só como imagem.

## 4. Clips principais (picture, áudio, B-roll, música, logo)

| Clip | Lane | Timeline | Mídia | SourceStart | Notas |
|---|---|---|---|---|---|
| c271 | t188 | 0–0,6594 | m272 merged | 0 | muted, vol 0 |
| c476 | t189 | 0,6594–1,6617 | m420 jet | 11,5932 | vol 0; cobre o corte do merged |
| c491 | t188 | 1,6617–13,3167 | m272 merged | 1,6617 | muted, vol 0 |
| c419 | t189 | 2,5402–4,4592 | m418 doumbe-faceoff | 9,3750 | sem áudio (lane mutada) |
| c422 | t189 | 6,4897–7,7365 | m420 jet | 2,5479 | sem áudio (lane mutada) |
| c486 | t475 | 0–13,3167 | m272 (sound) | 0 | áudio do podcast, vol default 1.0, sem fade |
| c266 | t187 | 0–13,3167 | m124 polozhenie guitar | 13,6833 | **volume 0,1585**, sem fade in/out |
| c531 | t532 | 0–13,3167 | m530 logo-overlay | 0 | imagem full-frame, sem transform |

Regra dos B-rolls: os 3 inserts **sem ganho de áudio nenhum** e sem
transform de picture (scale/offset default). Eles entram exatamente
sobre cortes da base merged ou sobre menção de nome — função visual,
não sonora. O jet cobre dois cortes (0,6594–1,6617 e 6,4897–7,7365);
o faceoff cobre a menção "Cedric Doumbe" (2,5402–4,4592).

## 5. Headline (t496) — receita exata

Texto (todas as 4 instâncias): `Jake Paul retirement from boxing`
[VAR: claim declarativa curta, máx. ~32 caracteres]

Estilo (title):
- base color `#000000`, **plate `#ffffff`** (caixa branca atrás do texto),
  `plate_radius: 0.021`, `shadow: false`
- `font_size: 0.04`, `font_weight: 600`, fonte default (Hanken Grotesk)
- `max_width: 0.94068`, `max_height: 0.10817` (bloco medido: 0,9407 × 0,1083 da frame)
- picture: `scale: 0.88899`, `offset_x: -0.01815`, `offset_y: -0.28477`
  (centro ~28,5% acima do centro → caixa no topo)
- runs: **primeiras 9–10 letras em vermelho `#ed0000`** ("Jake Paul"),
  resto preto. Na 1ª instância o run vermelho vai até a posição 10
  (inclui o espaço) + run preto explícito 10–32; nas outras 3 só o run
  vermelho 0–9 e o resto herda a cor base.

Instâncias (liga/desliga junto com os B-rolls):

| Clip | Timeline | Duração | Observação |
|---|---|---|---|
| c515 | 0–0,6594 | 0,6594 | abertura (com a palavra "going") |
| c523 | 1,6617–2,5402 | 0,8784 | volta com "boxing. If I lose to..." |
| c518 | 4,4592–6,4897 | 2,0305 | volta quando o faceoff acaba ("...ended me") |
| c522 | 7,7365–13,1618 | 5,4253 | bloco final longo (frase do venture capital) |

Padrão: headline **some** enquanto B-roll está na tela e **volta** quando
a base volta limpa. Nunca headline + B-roll ao mesmo tempo.

## 6. Legendas palavra-a-palavra (t190) — receita exata

Uma palavra por clip, ordem falada, sem folga entre elas. Estilo:
- `case: upper`, `font_size: 0.032`, `font_weight: 900`,
  `stroke_width: 0.005` (contorno), cor default branca, fonte default
- `word_looks.motion: pop em 0.12s` (palavra entra com pop)
- picture `offset_y: 0.15` (abaixo do centro), altura do bloco ≈ 0,0417 da frame
- De `boxing.` em diante as legendas são **linked ("heard") ao clip
  principal c491** — o Concat mantém a sincronia com a fala. As duas
  primeiras (`you're`, `going`) e a última (`either.`) são manuais.
- Correções aplicadas pelo editor (não "corrigir" de novo):
  `to` (não "the"), `Doumbe,` (não "Dumbay"), e a legenda final é
  **"either."** embora o áudio diga "neither" — o cauda falada
  ("If you don't...") foi **removida**; o vídeo termina em "Me either."

Tabela completa (41 palavras):

| # | Palavra | Início–Fim | # | Palavra | Início–Fim |
|---|---|---|---|---|---|
| 1 | you're | 0,1371–0,4771 | 22 | on | 6,7400–6,9100 |
| 2 | going | 0,5163–0,8063 | 23 | into | 6,9100–7,2500 |
| 3 | boxing. | 1,6617–1,9200 | 24 | just | 7,2500–7,5900 |
| 4 | If | 1,9200–2,0600 | 25 | focusing | 7,5900–8,3600 |
| 5 | I | 2,0600–2,1300 | 26 | on | 8,3600–8,4200 |
| 6 | lose | 2,1300–2,4100 | 27 | my | 8,4200–8,5400 |
| 7 | to | 2,4100–2,6600 | 28 | venture | 8,5400–9,0200 |
| 8 | Cedric | 2,6600–3,0400 | 29 | capital | 9,0200–9,5200 |
| 9 | Doumbe, | 3,0400–3,5400 | 30 | fund, | 9,5200–9,8500 |
| 10 | I'll | 3,5400–3,6200 | 31 | but | 9,8500–10,0100 |
| 11 | just | 3,6200–3,8900 | 32 | I | 10,0100–10,0600 |
| 12 | wrap | 3,8900–4,1300 | 33 | just | 10,0600–10,3600 |
| 13 | it | 4,1300–4,2800 | 34 | don't | 10,3600–10,5500 |
| 14 | up. | 4,2800–4,4400 | 35 | think | 10,5500–10,8400 |
| 15 | Cedric | 4,4400–4,9200 | 36 | that's | 10,8400–11,1900 |
| 16 | can | 4,9200–5,2800 | 37 | going | 11,1900–11,3200 |
| 17 | say | 5,2800–5,4000 | 38 | to | 11,3200–11,4900 |
| 18 | he | 5,4000–5,5600 | 39 | happen. | 11,4900–11,8400 |
| 19 | ended | 5,5600–5,9500 | 40 | Me | 11,8400–12,0200 |
| 20 | me. | 5,9500–6,4000 | 41 | either. | 12,0200–12,5900 |
| 21 | Move | 6,4000–6,7400 | | | |

Frase montada (legível como legenda):
"you're going boxing. If I lose to Cedric Doumbe, I'll just wrap it up.
Cedric can say he ended me. Move on into just focusing on my venture
capital fund, but I just don't think that's going to happen. Me either."

Breathing room zero: entre o fim de uma palavra e o início da próxima
não há respiro — exceto o buraco proposital 0,8063–1,6617 (B-roll jet
sobre "to retire from", sem legenda) e os 0,727s finais de cauda
(legenda acaba em 12,59; headline até 13,1618; timeline até 13,3167).

## 7. Transições (t487) — 6× Fade to Black

Package `concat.fade-black`, **0,29s cada**, sem params extras.
Posições: 0,5163 / 1,5303 / 2,4100 / 4,2800 / 6,3450 / 7,5900.
Coincidem com fronteiras de palavra/frase: início de "going" (0,5163),
volta do jet (1,5303), "to" (2,4100), "up." (4,2800), fim de "me."
(6,3450), "focusing" (7,5900). Função: marcar batida/corte sem elemento
novo na tela.

## 8. Beat a beat (o que acontece na tela)

1. **0,000–0,659** — Gancho: base limpa, headline ligada, legendas
   "you're going". Fade to Black em 0,5163.
2. **0,659–1,662** — B-roll jet cobre o corte; headline desliga;
   sem legenda (áudio continua "to retire from"). Transição em 1,5303.
3. **1,662–2,540** — "boxing." + headline volta; começa a condição
   "If I lose to Cedric Doumbe".
4. **2,540–4,459** — B-roll faceoff Doumbe sobre o nome; headline
   desliga; legenda segue "...I'll just wrap it up." Transição em 4,28 ("up.").
5. **4,459–6,490** — Headline volta; "Cedric can say he ended me."
   Transição em 6,345 (fim de "me.").
6. **6,490–7,736** — B-roll jet cobre a virada de frase; headline
   desliga. Transição em 7,59 ("focusing").
7. **7,736–13,317** — Headline final (bloco longo): "Move on into just
   focusing on my venture capital fund, but I just don't think that's
   going to happen. Me either." Legenda acaba 12,59; cauda de respiro
   zero até 13,3167 com música + logo.

## 9. Montagem da base a partir do raw (frases editadas → ep001)

A base merged **não é um trecho contínuo**: o editor montou a frase
juntando pedaços e removendo pausas/correções. Mapa (tempos do raw,
transcrição ep001.yt.json):

| Frase no Short | Raw ep001 | Corte feito dentro da frase |
|---|---|---|
| you're going boxing. | 389,455–391,255 | host: "you're going **to retire from** boxing." — o trecho em negrito sai da legenda (coberto pelo jet) |
| If I lose to Cedric Doumbe, | 393,815–395,535 | contínuo; removidos "Correct. That is 100%" (391,255–393,815) antes |
| I'll just wrap it up. | 412,595–413,475 | da repetição tardia ("I'll just wrap it up"); pulado o "I'm done. I will wrap it up and..." de 395,5–398,6 |
| Cedric can say he ended me. | 413,715–415,675 | contínuo após a frase acima; removido o "and" (413,475–413,715) |
| Move on into just focusing on my venture capital fund, | 398,615–402,655 | removidos ", and" antes e "you know," (399,855–400,375) no meio |
| but I just don't think that's going to happen. | 415,675–417,475 | contínuo após "ended me," |
| Me either. | 417,475–418,755 | áudio: "Me neither." — legenda trocada pra "either." e corte logo após |

## 10. O que este Short NÃO tem

- Sem SFX (nada de vine boom/impact — Guacamole e Titanium Jaw têm)
- Sem shapes, sem layer effects (nada de prism shake/motion blur)
- Sem speed change nos overlays; sem fades de áudio (música entra cheia
  em 0,1585 e sai no fim da timeline)
- Sem texto de tela além da headline e das legendas (sem marca escrita
  extra; o logo é a imagem overlay full-frame)

## 11. Receita pra nova versão ([VAR] = trocar)

1. Escolher [MOMENTO] no raw e montar a **base merged vertical** com os
   cortes de jump-cut (remover pausa, filler e correção no meio da frase;
   juntar setup do host + resposta do convidado se render melhor).
2. Destacar o áudio da base pra lane de som própria; picture mutada.
3. Música de fundo em volume ~0,16 durante toda a timeline.
4. Headline [VAR: claim curta] em caixa branca no topo, 1ª palavra+
   nome em vermelho `#ed0000`; ligar/desligar conforme B-roll/beat.
5. B-roll mudo sobre: corte da base, menção de nome próprio, virada de
   frase. Headline desliga enquanto B-roll está na tela.
6. Legenda palavra-a-palavra (pop 0.12s, upper, peso 900, contorno
   0.005, offsetY 0.15), linked ao áudio quando possível; corrigir
   nomes próprios na legenda (playside: "Doumbe", não o que o ASR ouve).
7. Fade to Black (0,29s) nas fronteiras de frase/palavra-chave.
8. Logo overlay full-frame do início ao fim.
9. Cauda final curta (~0,7s) depois da última palavra, sem legenda.
10. Exportar 1080×1920 e publicar (título com claim + `#DoubleCoverage`;
    ver docs de upload do canal).
