# CONTEXT.md — Estudo de Referência e Guia de Estilo (03_estilo)

## Inputs
- `referencias/<slug>/` — vídeos de referência baixados (3–5 por campanha) via `clippia ref-add`
- `docs/planejamento/03_estilo/metas.json` — schema `style-targets/1` (first_word_s, lufs_i, true_peak_db, visual_gap_max_s, wpm, pauses, dur_s, hook_features_min)
- `docs/planejamento/03_estilo/marcas_bloqueadas.json` — schema `blocked-brands/1` (16 marcas globais + campanha)
- `.clippia/campanha.json` — `marcas_bloqueadas` da campanha (adiciona às globais), `hashtags_base`, `seo_foco`

## Processo
1. **Adicionar referências**: `clippia ref-add "<url>" --slug <criador-assunto>` baixa vídeo + metadados para `referencias/<slug>/`
2. **Analisar referências**: `clippia ref-analyze <slug>` roda análise determinística (cortes/min, mudanças visuais/min, intervalo mediano, palavras/min, pausas ≥350ms, LUFS, gancho 3s) → contact sheets
3. **Gerar guia**: `clippia ref-style` consolida medianas quantitativas de todas as referências → `docs/planejamento/03_estilo/guia-de-estilo.md`
4. **Preencher qualitativo**: skill `/estudo-de-referencia` lê contact sheets (quadros 3-4s) e preenche seção "Observações qualitativas" no guia (legenda, motion/gráficos, layout, ritmo, áudio, copiar/não copiar)
5. **Consumo**: `guia-de-estilo.md` é **shelf** — consumido por:
   - `app/factories/reference/reference.py` (factory `ref-style`)
   - `clip-score` valida metas do `metas.json` contra clipe renderizado
   - `compliance.py` valida `marcas_bloqueadas.json` em texto de tela

## Outputs
- `docs/planejamento/03_estilo/guia-de-estilo.md` — shelf (medianas + observações qualitativas)
- `referencias/<slug>/contact_sheet_*.png` — contact sheets (quadros 3-4s) para leitura visual
- `referencias/<slug>/analysis.json` — métricas brutas por referência

## Check
- `guia-de-estilo.md` existe e tem: tabela de medianas + seção "Observações qualitativas" preenchida
- `reference.py` consome guia sem erro (factory `ref-style` roda)
- `clip-score` roda em clipe renderizado e valida metas do `metas.json` (lufs_i, wpm, dur_s, etc.)
- `compliance.py` valida `marcas_bloqueadas.json` → 0 ocorrências de marcas bloqueadas em texto de tela
- `python docs/planejamento/_tools/links.py --graph` → links de `03_estilo/CONTEXT.md` para `metas.json`, `marcas_bloqueadas.json`, `guia-de-estilo.md` válidos

## Próximas Stages
- **Estilo pessoal do editor**: `../../clipper/estilo-edicao.md` (Concat/densidade) + `../../clipper/retencao-brainrot.md` (sinais, manchetes, comentários). Títulos seguem `titulos-cadeia-de-pensamento.md` desta pasta.
- **Edição**: [04_edicao](../04_edicao/CONTEXT.md) — 4 passos, recipe.json, preflight.md, clip-audit, clip-score
- **Interlúdios**: [05_interludios](../05_interludios/CONTEXT.md) — catálogo + tipos integrados via recipe.json
- **Advanced**: [07_avancado](../07_avancado/CONTEXT.md) — style pack papel-meio-tom, 3 camadas
- **Ferramentas**: [08_ferramentas](../08_ferramentas/CONTEXT.md) — adapters ffmpeg-skill, remocn, hyperframes-cli