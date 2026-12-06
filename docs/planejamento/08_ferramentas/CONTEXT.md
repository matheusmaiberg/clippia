# CONTEXT.md — Shelf Adapters Ferramentas (08_ferramentas)

## Inputs
- `app/factories/edit/adapters/ffmpeg_skill.py` — wrappers para ffmpeg-skill (cut, caption, overlay, loudness, audio, fit, render, export, sync, seams)
- `app/factories/edit/adapters/remocn/` — factories mapeando interludes/motion → componentes remocn (Typography, Numbers, Logo Stings, Transitions, Media & Collage, Social, Product Scenes)
- `app/factories/edit/adapters/hyperframes.py` — delega `hf render/check/preview` + registry blocks
- `app/factories/edit/recipes/*/recipe.json` — campo `engine: "ffmpeg-skill" | "remocn" | "hyperframes" | "internal"` por etapa
- `~/.claude/skills/ffmpeg-skill/scripts/` — scripts ffmpeg-skill (cut.py, caption.py, render.py, etc.)
- `~/.claude/skills/remocn/scripts/remocn.py` — CLI remocn (add, list, generate)
- `~/.claude/skills/hyperframes-cli/scripts/hf.py` — CLI hyperframes (render, check, preview)

## Processo
1. **Adapter ffmpeg-skill**: cada wrapper chama `subprocess` para script correspondente em `~/.claude/skills/ffmpeg-skill/scripts/`; entrada/saída via JSON/stdin/stdout
   - `cut.py` → `ffmpeg_skill.cut(input, start, end, output)`
   - `caption.py` → `ffmpeg_skill.caption(input, srt/transcribe, animate, karaoke, output)`
   - `overlay.py` → `ffmpeg_skill.overlay(input, logo/pip/chromakey, output)`
   - `loudness.py` / `audio.py` → `ffmpeg_skill.loudness/audio(input, target_lufs, output)`
   - `fit.py` → `ffmpeg_skill.fit(input, aspect 9:16, fit crop, output)`
   - `render.py` → `ffmpeg_skill.render(template, input, cues, output)`
   - `export.py`, `sync.py`, `seams.py` — etapas de finalização
2. **Adapter remocn**: cada tipo interlude/motion → componente remocn 1:1
   - `stat-counter` → `@remocn/numbers` (contador animado)
   - `quote-torn` → `@remocn/typography` + `@remocn/transitions` (rasgado + reveal)
   - `photo-collage` → `@remocn/media-collage` (face_box → crop + slide)
   - `headline-stack` → `@remocn/typography` (stack linhas + pop)
   - `timeline-ruler` → `@remocn/product-scenes` (linha tempo + marcas)
   - Factory gera `.tsx` Remotion → compila via `hyperframes-cli` → WebM
3. **Adapter hyperframes**: delega `hf render/check/preview` + usa `hyperframes-registry` blocks (450+ blocos prontos)
   - `advanced-papel` receita usa `engine: "hyperframes"` nas 10 fatias
   - Registry blocks: CRT scanlines, glitch, film grain, charts, map overlays, 3D, camera moves
4. **Recipe.json engine field**: cada stage da receita declara `engine`; fallback `engine: "internal"` só para legacy
   - Ex: `standard-interludes` → interludes usam `engine: "remocn"`, cortes usam `engine: "ffmpeg-skill"`
   - `advanced-papel` → todas fatias `engine: "hyperframes"`

## Outputs
- MP4 renderizado via adapters (idêntico a golden para receitas cobertas)
- `cortes/C##/_fontes/adapter-log.json` — log de qual adapter executou cada stage
- Paridade SSIM validada por clipe golden

## Check
- **Paridade C14 (split-cards)**: `clippia render --spec cuts/C14/_fontes/clip-a.json --recipe podcasts/split-cards --version a` via adapters → **SSIM 1.0** vs golden atual
- **Paridade C23 (advanced-papel)**: `clippia render --spec cuts/C23/_fontes/clip-a.json --recipe podcasts/advanced-papel --version a` via adapters → **SSIM ≥ 0.99** vs golden
- **Paridade C02 (gaming/split-uefn)**: `clippia render --spec cuts/C02/_fontes/clip-a.json --recipe gaming/split-uefn --version a` via adapters → **preflight 0 ERRO**
- **Grep `ffmpeg`/`filter_complex` em `app/factories/edit/`** → só em `adapters/ffmpeg_skill.py` (não no código legacy)
- `python docs/planejamento/_tools/links.py --graph` → links válidos para adapters, skills, receitas
- `clippia test` passa (202+ testes) com adapters ativos

## Próximas Stages
- **Branches**: [09_branches](../09_branches/CONTEXT.md) — System Map para merge controlado
- **Workflow**: [10_workflow](../10_workflow/CONTEXT.md) — main protegido, worktree isolado, tags release