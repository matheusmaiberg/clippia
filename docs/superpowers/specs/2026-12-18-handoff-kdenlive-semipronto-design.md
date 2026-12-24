# Handoff semi-pronto para o Kdenlive — desenho (2026-12-18)

## Intenção e porquê

A IA não entrega mais o corte finalizado. Ela entrega o clipe **semi-pronto**:
momento achado, trechos cortados/emendados e trilhas prontas num projeto de
editor; o usuário termina (layout, estilo, export) na mão no Kdenlive.

Motivo: seleção de momento e tempos exatos já funcionam (transcrição +
snap em palavra). O que não se extrai da IA de forma confiável é o
acabamento visual iterativo — pedir outra vez via prompt/receita não chega
no resultado querido. A IA para antes do render; o acabamento volta a ser
humano.

## Base existente (por que é mudança leve)

- O spec montado (`montar_spec`, `app/factories/edit/montar.py`) já guarda
  `segments` origem→final, `partes` (cold open primeiro), `words`, `broll`
  e a fonte. `Timeline` (`app/factories/edit/timeline.py`) converte tempo
  de origem para tempo final.
- Exportação para editores era só o plano `02_exportacao` (pivô JSON →
  CSV/.llc/OTIO/FCPXML/SRT/draft). No `app/` só existe leitura de `.llc`
  do LosslessCut — nenhum gerador OTIO/FCPXML/Kdenlive implementado.

## Abordagens consideradas

1. **Spike comparativo de formato (escolhida).** Gerar 1 clipe mínimo em
   `.kdenlive` (MLT XML via molde da versão instalada), OTIO e FCPXML;
   o usuário abre os 3 no seu Kdenlive e escolhe o que manteve cortes,
   trilhas e tempos. Gerador real só no formato vencedor.
   - Custo: o spike descartável. Ganho: não construir o gerador no formato
     errado (o doc 02 registra o adapter OTIO do Kdenlive como instável
     e o `.kdenlive` como gerável porém versionado).
2. **Direto no `.kdenlive` nativo.** Mais fiel no Kdenlive, mas trava na
   versão instalada e uma incompatibilidade só apareceria na primeira
   abertura real — tarde demais.
3. **Direto no OTIO padrão.** Portátil (Resolve importaria depois), mas
   legenda/título tendem a se perder ou deformar no import do Kdenlive.

## Escopo do spike (passo 1)

Input do usuário: 1 clipe real já com spec montado (ideal: 2+ trechos com
cold open, b-roll, velocidade 1x); molde `.kdenlive` da versão instalada
(projeto vazio + um com legenda/título) e o nº da versão do Kdenlive.

Output em `_fontes/<v>/handoff-spike/` do clipe: os 3 projetos mínimos +
`legendas.srt` (convertida para a timeline final via `Timeline`) +
`roteiro-kdenlive.md` com checklist do que conferir (tempos, ordem,
posições, caminhos).

Critério de aceite do formato vencedor: abre sem erro no Kdenlive do
usuário; in/out conferem com o spec (< 1 frame); ordem com cold open
primeiro; legenda/b-roll nos tempos do spec; caminhos de fonte e assets
resolvendo (paths absolutos, episódio somente leitura — nada é copiado).

## Escopo do gerador real (passo 2, após o spike)

- Comando novo `clippia handoff --campaign <c> --clip C##`: lê o spec da
  versão e escreve o pacote final em `_fontes/<v>/` (sem sufixo `-spike`),
  no formato vencedor, com roteiro ao lado.
- Pacote: cortes V1/A1 com nome por trecho (origem + unidades), legenda
  SRT na timeline final, b-roll posicionado onde o spec manda, título
  como clipe de texto no início, música de fundo em A2 se o spec declarar
  o arquivo.
- Spec com velocidade ≠ 1x, preroll ou interlúdio declarado: **recusa
  com erro claro** (v1 não cobre) em vez de gerar projeto torto em silêncio.
- Render e `workflow` intactos. Plugar no `workflow` como fase manual só
  depois que o spike provar o formato.

## Fora da v1 (não-objetivos)

Split/reframe automático, estilo/karaokê de legenda, interlúdios
renderizados (motion), loudnorm, proxy H.264 do episódio, CapCut. Se o
Kdenlive engasgar no VP9 da fonte, proxy vira fase 2.

## Riscos pendentes

- Formato `.kdenlive` muda entre versões — molde amarra o gerador à
  versão instalada do usuário.
- Decodificação VP9 no Kdenlive não confirmada (registrado no doc 02
  para o Resolve; aqui vale testar no spike).
- Campos exatos de tempo do b-roll/título no spec: validados no spike.
