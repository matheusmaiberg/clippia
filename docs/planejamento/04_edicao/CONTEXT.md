# CONTEXT.md — Fluxo de Edição Assistida (04_edicao)

## Inputs
- `cortes/C##/_fontes/clip-*.json` — spec do clipe (id, start, end, score, motivo, palavras)
- `cortes/C##/_fontes/moments.json` — momentos (schema `moments/1`)
- `cortes/C##/_fontes/preflight.md` — storyboard do clipe (roteiro como espectador frio vê)
- `app/factories/edit/recipes/<receita>/recipe.json` — receita (engine, stages, params, interludes)
- `docs/planejamento/03_estilo/guia-de-estilo.md` — shelf (medianas + qualitativo)
- `.clippia/campanha.json` — regras da campanha (marca_dagua, t_min, checklist, imagem_negativa_criterio)

## Processo (4 passos)
1. **Configuração**: pasta `Campanhas/.../raw/` (só leitura), `referencias/<slug>/`, `cortes/C##/` (+ `_fontes/`)
2. **Ferramentas**: FFmpeg (cortes, split, ASS), Whisper + wav2vec2 (legendas/alinhamento), yt-dlp (`ref-add`), **HyperFrames (motion)** — adapter via `recipe.json` campo `engine`
3. **Estilo**: skill `/estudo-de-referencia` + `ref-add/analyze/style` → `guia-de-estilo.md` (shelf)
4. **Edição**:
   - `preflight.md` = storyboard do clipe (roteiro como espectador frio vê); **render só depois do OK**
   - Receita define stages: `split`, `standard`, `split-cards`, `split-video`, `standard-interludes`, `standard-cards`, `advanced-papel`, `gaming/split-uefn`
   - Interlúdios via `recipe.json` → `interludes/1` items (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler)
   - Normalização loudness: **-14 LUFS** (todas receitas)
   - Versões `-a/-b` para comparar; sobrescrita na raiz do clipe não permitida

## Outputs
- `cortes/C##/<receita>.mp4` — clipe final recodificado (corte exato, não keyframe)
- `cortes/C##/<receita>.md` — metadados (receita, versão, params, clip-score, preflight hash)
- `cortes/C##/_fontes/preflight.md` — storyboard validado (7 perguntas espectador frio)
- `cortes/C##/_fontes/clip-audit.md` — auditoria pós-render (ERRO/AVISO)
- `cortes/C##/_fontes/clip-score.json` — métricas (lufs, wpm, dur_s, hook, compliance)

## Check
- **Pré-voo obrigatório**: `clippia render --spec ... --preflight-only` → `preflight.md` gerado
  - Leitura fria responde 7 perguntas: gancho cumpre? sujeito claro? imagem negativa? conhecimento prévio? marca/IA/japonês? texto inglês? duração 20-60s?
  - **ERRO bloqueia render**; `--ignore-preflight` só com decisão explícita do usuário
- **Pós-render**:
  - `clip-audit` → 0 ERRO (AVISOs permitidos: `sem_janela_camera`, `interludio_colado`, `interludio_linha_fora`)
  - `clip-score` ≥ threshold da campanha (lufs_i alvo -14±1, wpm 160-330, dur_s 20-45, hook_features_min ≥1)
  - `compliance.text_findings` → 0 `rotulo_nao_ingles`, 0 `marca_bloqueada`, 0 `ia_gerada`, 0 `japones`
- Corte estendido (≥4 trechos e ≥40s) sem `phases` → ERRO `fases_obrigatorias`
- `python docs/planejamento/_tools/links.py --graph` → links válidos para receitas, guia, preflight

## Próximas Stages
- **Interlúdios**: [05_interludios](../05_interludios/CONTEXT.md) — catálogo + tipos integrados via recipe.json
- **Swarm**: [06_swarm](../06_swarm/CONTEXT.md) — 10 fases, contratos swarm/1, roteador modelos free
- **Advanced**: [07_avancado](../07_avancado/CONTEXT.md) — advanced-papel N3, style pack papel-meio-tom
- **Ferramentas**: [08_ferramentas](../08_ferramentas/CONTEXT.md) — adapters ffmpeg-skill, remocn, hyperframes-cli