# Handoff OTIO — gerador real (desenho curto, 2026-12-18)

## Decisão

Formato vencedor do spike: **OTIO** (OpenTimelineIO tipada). O gerador real
entrega `.otio` + `.fcpxml` do mesmo objeto tipado; o `.kdenlive` manual por
molde é aposentado (o Kdenlive ≥ 25.04 importa OTIO nativamente; o `raw.mp4`
entra **cortado na timeline** — um Clip por trecho com `source_range` da
origem, cold open primeiro, `available_range` = mídia inteira).

## Comando

`clippia handoff --campaign <c> --clip C## [--version <v>]`

- Sem `--template`/molde e sem `--kdenlive-version` (exclusivos do spike).
- Resolve a versão do spec pela mesma cadeia do `handoff-spike`
  (explícita → promovida → única → legada flat → última com spec).
- Substitui o `handoff-spike` (descartável): parser, `factory.json` e o
  contrato em `test_cli_registry.py` passam a expor só `handoff`.
- `--episode` (de `add_campaign_args`) divergente do spec: aviso impresso,
  nunca troca silenciosa.

## Pacote

Em `_fontes/<v>/` da versão resolvida (sem subpasta, sem sufixo):

- `C##.otio` — `otio.schema.Timeline` V2 (b-roll com Gaps) / V1 / A1
  espelhadas; `target_url` como caminho Windows simples com barras
  (o import OTIO do Kdenlive junta URI `file:///` como caminho relativo ao
  projeto — regressão coberta por teste).
- `C##.fcpxml` — adapter oficial `fcpx_xml` sobre timeline enxuta V1/A1
  (o adapter achata V2/lanes; b-roll fica só no `.otio`, avisado no roteiro).
- `legendas.srt` — tempos finais (o OTIO não tem primitiva de legenda;
  importa-se no editor).
- `roteiro-kdenlive.md` — título/hook, tabela de trechos, b-roll, avisos e
  checklist. Título e música resolvida continuam só como referência no
  roteiro (fora dos projetos), avisados explicitamente.

Escrita só depois de montar e validar **todos** os conteúdos em memória
(lib presente, adapter presente, pacote montado); qualquer falha nomeada
antes do primeiro write — nunca pacote parcial.

## Herdado do spike (sem refazer)

Núcleo puro `montar_pacote` (segmentos origem→final via offsets, legenda
por trecho sem busca global, jitter de borda preso ao trecho, hook string
legado), guardas da v1 (velocidade ≠ 1, preroll, interlúdios recusam
nomeado), validações de segmento/b-roll (faixa, sobreposição) e writers
OTIO/FCPXML tipados com import lazy do extra `handoff`
(`OpenTimelineIO==0.18.1`, `otio-fcpx-xml-adapter==1.0.0`).

## Fora desta entrega

Título como clipe de texto, música em A2, layout/split automático, estilo
de legenda, loudnorm, interlúdios renderizados, proxy/base cortada,
CapCut direto (só via `capcut-cli` sobre o mesmo `.otio`). Nenhuma fase
nova no `workflow` — plugar como fase manual só depois do gate do Kdenlive
(import do `.otio` final) verde. Render/`clip` intactos.

## Critério de aceite

- `clippia handoff --help` mostra o comando; sem o extra instalado, erro
  nomeado pede o `pip install` do extra.
- Pacote regenerado de um clipe real relê pela lib com starts/durações
  idênticos ao spec e `target_url` sem `file://`.
- Suíte do handoff verde com e sem a lib (skip só nos testes de formato);
  contrato de comandos verde.
