> Fonte original: `app/ARCHITECTURE.md` (seções "Pipeline alvo (o que existe × o que vem)", "Regra de entrada de método de descoberta" e "Riscos conhecidos da rodada 1"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Pipeline alvo (o que existe × o que vem)
| Estágio | Estado | Origem hoje |
|---|---|---|
| ingest (áudio 16 kHz) | futuro | comando ffmpeg manual |
| **transcribe** (faster-whisper, blocos retomáveis) | **pronto** | `factories/transcribe` (`app/run.py transcribe`) |
| **units** | **pronto** | — |
| signals (loudness, pausas, risada, heatmap) | futuro | (o antigo rank_candidates foi apagado; só resta `runs/candidatos_pre.json`) |
| diarize (quem fala) | futuro | não existe |
| **moments** (A legacy, B heurística, C LLM) | **em teste** | `factories/moments` |
| snap (borda em silêncio/palavra) | futuro | — |
| export (csv/.llc para LosslessCut) | futuro | — |
| **render** (receitas standard/split, MD do post) | **pronto** | `app/factories/edit` |
| conformity (checklist da campanha) | futuro | `REGRAS.md` |
| registry de publicação (views, horário do link) | futuro | — |

Diretórios só são criados quando têm código. Um estágio novo = um arquivo em `factories/stages/` com `@stage(nome, versão)`.

## Regra de entrada de método de descoberta
Experimento novo nasce como factory em `app/factories/<nome>/` (nunca como script solto). Vira o método padrão quando: (1) rodou em >= 2 episódios sem editar o código;
(2) lê e grava os contratos; (3) vence o método atual no julgamento cego em >= 2 episódios que não foram usados para ajustá-lo.

## Riscos conhecidos da rodada 1
- Gabarito fraco: os 14 cortes do `.llc` cobrem 78% de 0–434 s (divisão por assunto, não seleção); a prata tem 3–4 itens aproximados.
- `ten_vs_one` na prata foi escolhido pelo usuário a partir de leitura de texto feita pelo agente principal: **contaminado**.
- Um episódio só: nada aqui prova generalização. O LLM é executado por subagente (sem temperatura/lote): reprodutibilidade parcial.
- Texto não vê energia, risada nem quem fala; bordas de unidade dependem da pontuação do Whisper.
