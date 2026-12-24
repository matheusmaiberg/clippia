# Resumo e índice — `prd.md` (biblioteca de efeitos, caminhos e aprovação)

`prd.md` tem ~93 KB (a maior parte são exemplos JSON completos). Leia isto antes; abra o original só com offset/limit pelas linhas abaixo.

**Status:** proposto, aguardando OK (revisão 3, 2026-12-07).

**Em uma frase:** tirar os efeitos do `graph.py` e transformá-los em pastas com contrato (`effect/1`), com ordem/tempo num mapa de slots, composição por macros e uma camada de intenção que deixa a IA escolher efeito pelo assunto da fala. Na mesma revisão o PRD também define:
- pasta de clipe legível com migração reversível;
- assets por episódio;
- gatilhos por campanha;
- registro de aprovação do usuário.

## Mapa de seções (linha inicial)

| § | Seção | Linha |
|---|---|---|
| — | Mudanças das revisões 2 e 3 (respostas do usuário) | 11 |
| 1 | Problema: inventário real, defeitos P1-P12 | 26 |
| 2 | Objetivos O1-O12 | 73 |
| 3 | Não-objetivos | 90 |
| 4 | Personas | 103 |
| 5 | Requisitos RF1-RF18, RNF1-RNF7 | 114 |
| 6 | Arquiteturas candidatas (A/B/C/D) | 153 |
| 7 | Arquitetura: pastas, slots, contrato, 5 `effect.json` completos | 169 |
| 8 | Composição: 3 macros completos, validação, schema | 493 |
| 9 | Camada de intenção, formato `semantics`, avaliação | 679 |
| 10 | Gatilhos por campanha (`gatilhos.yaml`, quem escreve, léxico legado do `david-benavidez`) | 739 |
| 11 | Assets por episódio (layout, id, resolução, migração) | 783 |
| 12 | Registro de aprovação (`clip-review/1`, estados, rótulos, viés) | 827 |
| 13 | Layout de clipe (`NNN Título/_fontes/<v>/`, id/título, porta única, migração, ordem das fases) | 892 |
| 14 | Métricas | 1023 |
| 15 | Riscos R1-R27 | 1046 |
| 16 | Decisões D1-D19 | 1080 |
| 17 | Perguntas em aberto | 1106 |
| 18 | Encaixe automático de música e SFX 80/20 (resolver no spec/`montar`) | 1116 |

## Decisões principais
- **D1:** pasta + `effect.json` + `build.py` puro.
- **D2:** slots com `chain_rank`/`input_rank`.
- **D3:** cinco tipos de efeito (filter, layer, modifier, event, macro).
- **D4:** o motor converte o tempo.
- **D6:** macro sem aritmética.
- **D7:** âncora `unit + word`.
- **D9/D12:** gatilhos só por tipo no efeito; o dado fica em `documentos/gatilhos.yaml` da campanha, e sem esse arquivo nada semântico dispara.
- **D13:** som desconhecido é AVISO e vira ERRO na F7, com varredura limpa.
- **D14:** overlay duplo é ERRO imediato, sem junção. Cobre overlay.engine vs interlúdio (bloco ou macro); `fonte_unica` em V30 não vale contra `motion.*` (mesma página HyperFrames).
- **D15:** assets por episódio.
- **D16:** `clip-review/1` escrito só pelo usuário.
- **D18:** pasta `NNN Título` que congela; o id `C##` continua.
- **D19:** a trilha de caminhos vem antes da F1.
- **D20 (§18):** encaixe automático de música/SFX no spec via resolver no `montar` (IA só sugere intenção); legado único no MVP, sem tocar o `graph.py` no piloto.

## Fases (detalhe em `plano-implementacao.md`)
Ordem: F0 → P1 → P2 → (P3, P4 [dados do usuário] em paralelo com F1-F8) → R1 → F9 → F10 → P5.

P5 é a última (remoção do leitor legado); não há P0.
