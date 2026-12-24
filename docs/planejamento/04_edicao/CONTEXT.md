# CONTEXT.md — Fluxo de Edição Assistida (04_edicao)

> **Caminho principal (2026-12-20):** edição fina de clipe novo = **Concat via skill `concat`** (`.claude/skills/clipper/concat/`); este fluxo (fábrica/receitas) é o **legado opcional congelado** — ver `../../prds/apoio-ao-editor/prd.md` (D1). O MP4 editado no Concat volta pela ponte (`cortes/00# titulo/` + `_fontes/post.yaml`) e fecha com `clippia post-send`/`contentrewards-links`.

## Inputs
- **Comandos (via skill `/clippia`):** `clippia clip --campaign <c> --id C## ... --recipe podcasts/split --preflight-only` → ler `_fontes/preflight.md` (`/clip-preflight`) → `clippia render --campaign <c> --spec <clip.json> --recipe <receita>` → `clippia clip-score --campaign <c> --clip C##`
- Referência só para desenhar estilo/nível novo: `processo-replicavel-A.resumo.md`, `processo-replicavel-B.resumo.md` (não os originais de 46/41 KB)
- `cortes/C##/_fontes/clip-*.json` — spec do clipe (id, start, end, score, motivo, palavras)
- `cortes/C##/_fontes/moments.json` — momentos (schema `moments/1`)
- `cortes/C##/_fontes/preflight.md` — storyboard do clipe (roteiro como espectador frio vê)
- `app/factories/edit/recipes/<receita>/recipe.json` — receita (engine, stages, params, interludes)
- `docs/planejamento/03_estilo/guia-de-estilo.md` — shelf (medianas + qualitativo)
- `docs/clipper/estilo-edicao.md` + `retencao-brainrot.md` — manual do editor no Concat (densidade, manchetes, legendas, comentários de reação); ponteiro em `03_estilo/CONTEXT.md`
- `.clippia/campanha.json` — regras da campanha (marca_dagua, t_min, checklist, imagem_negativa_criterio)

## Processo (4 passos)
1. **Configuração**: pasta `Campanhas/.../raw/` (só leitura), `referencias/<slug>/`, `cortes/C##/` (+ `_fontes/`)
2. **Ferramentas**: FFmpeg (cortes, split, ASS), Whisper + wav2vec2 (legendas/alinhamento), yt-dlp (`ref-add`), **HyperFrames (motion)** — adapter via `recipe.json` campo `engine`
3. **Estilo**: skill `/estudo-de-referencia` + `ref-add/analyze/style` → `guia-de-estilo.md` (shelf)
4. **Edição**:
   - `preflight.md` = storyboard do clipe (roteiro como espectador frio vê); **render só depois do OK**
   - Receitas de podcast: 3 raízes (`simple`, `interlude`, `split`) + variantes (`simple/title`, `simple/plus`, `interlude/cards`, `interlude/plain`, `split/cards`, `split/video`, `split/papel`); nomes antigos (`standard`, `split-cards`, `advanced-papel`...) são apelidos. Gaming: `gaming/split-uefn`. `clippia recipe [nome]` lista/resolve. Detalhes (lar canônico desde 2026-12-14): `../arquitetura/19-receitas-podcast-e-regras.md`
   - Interlúdios via `recipe.json` → `interludes/1` items (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler)
   - **B-roll** (`simple/plus`): pré-voo bloqueia sem B-roll, com lacuna > 15 s ou B-roll > 2 s; slots sugeridos na mensagem (`edit/broll_slots.py`); `clippia download-asset --campaign <c> --clip C## --url <link> --start <s> --dur <s>` -> `cortes/C##/assets/` + `_manifest/<arquivo>.meta.json` + `_manifest/<arquivo>.frames.jpg` (a pasta assets/ fica só com os vídeos) (ler a folha, preencher `visual.tags`/`visual.description`, `defaults.ai_generated`, `visual.read_by` — v2 em inglês); `broll[].file` = nome do arquivo. PRD: `docs/prds/broll-momentos-prd.md`
   - Normalização loudness: **-14 LUFS** (todas receitas)
   - Versões `-a/-b` para comparar; sobrescrita na raiz do clipe não permitida

## Outputs
- `cortes/C##/<receita>.mp4` — clipe final recodificado (corte exato, não keyframe)
- `cortes/C##/post.md` — texto de postagem derivado de `_fontes/post.yaml` (metadados da versão ficam em `_fontes/<v>/`: spec, `saida.json`, preflight, score)
- `cortes/C##/_fontes/preflight.md` — storyboard validado (7 perguntas espectador frio)
- `cortes/C##/_fontes/clip-audit.md` — auditoria pós-render (ERRO/AVISO)
- `cortes/C##/_fontes/clip-score.json` — métricas (lufs, wpm, dur_s, hook, compliance)

## Check
- **Pré-voo obrigatório**: `clippia render --spec ... --preflight-only` → `preflight.md` gerado
  - Leitura fria responde 7 perguntas: gancho cumpre? sujeito claro? imagem negativa? conhecimento prévio? marca/IA/japonês? texto inglês? duração 25-60 s (`core/contracts.py::DUR_MIN/DUR_MAX`)?
  - **ERRO bloqueia render**; `--ignore-preflight` só com decisão explícita do usuário
- **Pós-render**:
  - `clip-audit` → 0 ERRO (AVISOs permitidos: `sem_janela_camera`, `interludio_colado`, `interludio_linha_fora`)
  - `clip-score` ≥ threshold da campanha (lufs_i alvo -14±1, wpm 160-330, hook_features_min ≥1; `dur_s` 20-45 é meta de estilo de `03_estilo/metas.json` e só gera aviso — a janela oficial do corte é 25-60 s)
  - `compliance.text_findings` → 0 `rotulo_nao_ingles`, 0 `marca_bloqueada`, 0 `ia_gerada`, 0 `japones`
- Corte estendido (≥4 trechos e ≥40s) sem `phases` → ERRO `fases_obrigatorias`
- `python docs/planejamento/_tools/links.py --graph` → links válidos para receitas, guia, preflight

## Próximas Stages
- **Interlúdios**: [05_interludios](../05_interludios/CONTEXT.md) — catálogo + tipos integrados via recipe.json
- **Swarm**: [06_swarm](../06_swarm/CONTEXT.md) — Swarm v4 (nota → `moments.md`), contratos swarm/1, roteador por capacidade (NVIDIA direto)
- **Advanced**: [07_avancado](../07_avancado/CONTEXT.md) — advanced-papel N3, style pack papel-meio-tom
- **Ferramentas**: [08_ferramentas](../08_ferramentas/CONTEXT.md) — adapters ffmpeg-skill, remocn, hyperframes-cli