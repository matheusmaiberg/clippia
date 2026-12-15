# CONTEXT.md — Pipeline Geral (00_contexto)

## Inputs
- `bruto/raw.mp4` — vídeo fonte do episódio (download ou exportado)
- `bruto/edited.mp4` — versão editada do episódio (se aplicável)
- `clippia download-episode --campaign <c> --url <link>` — baixa o episódio para `bruto/` (pedido explícito; factory `download`, mesma porta do `download-asset`)
- `documentos/fontes.yaml` — declaração de episódios da campanha (ids, arquivos, offsets)
- `.clippia/campanha.json` — política da campanha (falantes, hashtags, marcas, regras, sinais, swarm)
- `docs/prds/unified-reformulation-prd.md` — PRD diretor (RF-ICM-01, RF-ICM-02); catálogo dos PRDs em `docs/prds/prds.resumo.md`

## Processo
1. **Descoberta da campanha**: `Campaign.find` resolve alias/sufixo → pasta `C:\Users\mathe\Videos\Cortes\<tipo>\<influenciador>\<campanha>\` (raiz em `settings/paths.yaml`)
2. **Seleção do episódio**: se `fontes.yaml` tem 2+ lives, `--episode` obrigatório; lê `raw.mp4` ou `edited.mp4` + offsets do YAML
3. **Extração ([01_extracao](../01_extracao/CONTEXT.md))**: transcrição 1× com palavras + hotwords → sinais virais → LLM top-30 devolve IDs → snap/padding → `cortes/C##/_fontes/`
4. **Exportação ([02_exportacao](../02_exportacao/CONTEXT.md))**: pivô JSON próprio → CSV/.llc (LosslessCut), OTIO/FCPXML (DaVinci), SRT/ASS, `draft_content.json` (CapCut congelado)
5. **Estilo ([03_estilo](../03_estilo/CONTEXT.md))**: skill `estudo-de-referencia` sobre vídeos de referência + `metas.json` + `marcas_bloqueadas.json` → `guia-de-estilo.md` (shelf)
6. **Edição ([04_edicao](../04_edicao/CONTEXT.md))**: 4 passos (config → ferramentas → estilo → edição) usando `recipe.json` + `guia-de-estilo.md` → `preflight.md` storyboard → render → clip-audit → clip-score
7. **Interlúdios ([05_interludios](../05_interludios/CONTEXT.md))**: catálogo `catalogo.md` + `tipos/*.md` integrados via `recipe.json` (ex: `standard-interludes`, `split-cards`)
8. **Swarm ([06_swarm](../06_swarm/CONTEXT.md))**: Swarm v4 (episode_map → pool → nota → `documentos/moments.md`; `swarm make --ids` em `simple-plus` com `broll.md`) com contratos `swarm/1`
9. **Avançado ([07_avancado](../07_avancado/CONTEXT.md))**: receita `advanced-papel` (N3, C23+), style pack papel-meio-tom, 3 camadas, 28 elementos, 18 beats, A/B contra `split-cards`
10. **Ferramentas ([08_ferramentas](../08_ferramentas/CONTEXT.md))**: adapters para ffmpeg-skill, remocn, hyperframes-cli via `recipe.json` campo `engine`
11. **Branches ([09_branches](../09_branches/CONTEXT.md))**: System Map (objects/, verbs/, impact-index.md) para merge controlado
12. **Workflow ([10_workflow](../10_workflow/CONTEXT.md))**: main protegido, feature branches = ICM stages, worktree isolado, tags release

## Outputs
- `cortes/C##/<receita>.mp4` — clipe final recodificado
- `cortes/C##/post.md` — texto de postagem, derivado de `_fontes/post.yaml` (fonte única; ver `arquitetura/21-seo-postagem.md`)
- `cortes/C##/_fontes/` — specs, pivô JSON, preflight.md, clip-audit, clip-score
- `transcricao/*.json` — transcrição completa com palavras (fonte da verdade)
- `documentos/guia-de-estilo.md` — shelf consumido por `reference.py`

## Check
- `python docs/planejamento/_tools/links.py --graph` → exit 0, 0 broken links
- `python docs/planejamento/_tools/viz.py` → `viz.html` navegável, sem órfãos
- `python docs/planejamento/_tools/index.py` → lista Contract/Factory/Product/Dead por pasta, contagens batem
- `clippia render --preflight-only` em clipe smoke → 0 ERRO
- `clip-score` ≥ threshold da campanha
- `graphify update .` roda sem erro