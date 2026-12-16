> Fonte original: `app/ARCHITECTURE.md` (seções "Árvore do app (FINAL)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Árvore do app (FINAL)
```
app/
  run.py                  entrada fina: clippia <comando> (ou app/run.py) -> cli.main.main
  ARCHITECTURE.md  README.md
  cli/                    núcleo da CLI: main.py (argparse, comando test), registry.py (descobre factories/*/cli.py), factory_contract.py (factory/1)
  core/                   paths, atomicio, hashing, contracts (units/1, moments/1), stage (cache), experiment (registro), cliargs, units_index. Não importa factories nem cli
  prompts/                prompts centralizados (moments_v2, smoke_v1, ping_v1) + index.json + README; carregados só por core/prompt_store
  tests/                  unittest (stdlib): app/run.py test  (golden/: filtros aprovados, NÃO mudar; test_arquitetura.py guarda as camadas)
  factories/              o pacote Python das factories (cada pasta: factory.json + cli.py + código)
    stages/               units.py, align.py + cli.py: comandos units, align
    moments/              windows, features, heuristic (B), legacy (A), mining (frases: R1–R11), llm (C; prompt em app/prompts/) + cli.py: find, llm-prepare, llm-ingest
    eval/                 metrics, silver (gabarito prata), blind (julgamento cego e rótulos) + cli.py: eval, blind, score
    assets/               manifest.py (biblioteca de elementos, ver abaixo), meta, commons, describe, catalog + api.py (porta pública, só imports) + cli.py: assets-* (incl. assets-describe: visão NVIDIA no bloco visual; assets-catalog: catálogo por sha1)
    reference/            reference.py (referências de estilo) + cli.py: ref-*
    edit/                 FÁBRICA DE EDIÇÃO (ver seção abaixo): cli.py + helpers.py (clip, render, seams, clip-score, post-build, post-check, post-seo alias) e o motor:
                          recipe timeline captions graph camera resolve post render preflight seams scorecard compliance people cards advanced sfx_bus seo
      recipes/<tipo>/<nome>/recipe.json    o formato (podcasts/standard, split, split-cards, advanced-papel...)
    vision/               face.py + cli.py (faces): detecção LOCAL de rosto (MediaPipe, modelo versionado), contrato faceboxes/1
    transcribe/ cutout/ inspecao/   comandos transcribe, cutout, words
    sources/llc.py        leitura do .llc do LosslessCut (só leitura; sem factory.json: biblioteca, não comando)
    agents/<nome>/            swarm de IA (NVIDIA direto), mesmo contrato factory/1
```
