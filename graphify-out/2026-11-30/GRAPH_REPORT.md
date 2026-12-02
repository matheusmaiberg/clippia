# Graph Report - app  (2026-11-30)

## Corpus Check
- Corpus is ~46,253 words - fits in a single context window. You may not need a graph.

## Summary
- 839 nodes · 2218 edges · 44 communities (35 shown, 9 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 181 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Assets e Commons
- Compliance e Textos
- Elementos HyperFrames
- Câmera e Planos
- GSAP (vendor)
- Scorecard e Gancho
- Nível Avançado
- Momentos por LLM
- Emendas Acústicas
- Contratos e Units
- Hashing e Cache
- Resolução de Cortes
- Contratos de Momentos
- Índice de Unidades
- Pessoas e Fotos
- Roteiro do Pré-voo
- Render
- Pré-voo
- Cartões
- GSAP (vendor)
- Grafo ffmpeg
- Legendas ASS
- Receitas
- GSAP (vendor)
- GSAP (vendor)
- Métricas de Avaliação
- Features de Gancho
- GSAP (vendor)
- Citação e Menções
- Achados Avançados
- Split-video
- GSAP (vendor)
- Testes Pré-voo
- Texto do Post
- GSAP (vendor)
- GSAP (vendor)
- Testes Pessoas
- Testes Golden
- Testes Split-video
- Unit
- GSAP (vendor)
- GSAP (vendor)

## God Nodes (most connected - your core abstractions)
1. `Timeline` - 74 edges
2. `Campaign` - 48 edges
3. `read_json()` - 47 edges
4. `UnitIndex` - 46 edges
5. `_preflight()` - 32 edges
6. `render()` - 29 edges
7. `write_json()` - 27 edges
8. `wrap()` - 26 edges
9. `vid()` - 24 edges
10. `main()` - 23 edges

## Surprising Connections (you probably didn't know these)
- `_preflight()` --calls--> `photo_findings()`  [EXTRACTED]
  factories/cli.py → editing/preflight.py
- `_preflight()` --calls--> `structural_findings()`  [EXTRACTED]
  factories/cli.py → editing/preflight.py
- `identity_dir()` --uses--> `Campaign`  [INFERRED]
  editing/recipe.py → factories/core/paths.py
- `resolve_path()` --uses--> `Campaign`  [INFERRED]
  editing/recipe.py → factories/core/paths.py
- `find_source()` --uses--> `Campaign`  [INFERRED]
  editing/render.py → factories/core/paths.py

## Import Cycles
- None detected.

## Communities (44 total, 9 thin omitted)

### Community 0 - "Assets e Commons"
Cohesion: 0.05
Nodes (41): _api(), fetch(), _plain(), search(), slugify(), load(), probe(), s3_key() (+33 more)

### Community 1 - "Compliance e Textos"
Cohesion: 0.06
Nodes (39): cta_errors(), has_ai_term(), load_brands(), text_findings(), next_clip_id(), _approved_examples(), _chapter_ranges(), cmd_align() (+31 more)

### Community 2 - "Elementos HyperFrames"
Cohesion: 0.15
Nodes (35): age_x(), aliancas(), aviao_jato(), box(), carimbo(), cartao_anuncio(), contador_rolo(), enter() (+27 more)

### Community 3 - "Câmera e Planos"
Cohesion: 0.08
Nodes (17): classify(), load_refs(), plan(), scene_cuts(), snap_edges(), thumb(), trim_ad_edges(), build_bus() (+9 more)

### Community 4 - "GSAP (vendor)"
Cohesion: 0.06
Nodes (15): ia(), ie(), ja(), Mc(), Nd(), oa(), Oc(), Od() (+7 more)

### Community 5 - "Scorecard e Gancho"
Cohesion: 0.10
Nodes (14): hook_findings(), gaps(), grade(), hook_features(), hook_text(), measure_audio(), pauses(), played_words() (+6 more)

### Community 6 - "Nível Avançado"
Cohesion: 0.10
Nodes (13): anchor(), apply_caption_fixes(), bake_sprite(), build_html(), hf(), q(), resolve(), run() (+5 more)

### Community 7 - "Momentos por LLM"
Cohesion: 0.11
Nodes (11): _clean_overlay(), ingest(), parse_raw(), render_prompt(), Ingest, LeadWords, make(), parts() (+3 more)

### Community 8 - "Emendas Acústicas"
Cohesion: 0.14
Nodes (10): Audio, is_bad(), kept_db(), _overlaps(), relocate(), seam_levels(), snap(), snap_segments() (+2 more)

### Community 9 - "Contratos e Units"
Cohesion: 0.12
Nodes (10): make_moments_doc(), validate_moments_doc(), build_units(), split_spans(), CampaignFind, Methods, Stage, transcript() (+2 more)

### Community 10 - "Hashing e Cache"
Cohesion: 0.13
Nodes (11): sha1_bytes(), sha1_file(), sha1_json(), sha1_text(), run_stage(), stage(), deco(), stage_key() (+3 more)

### Community 11 - "Resolução de Cortes"
Cohesion: 0.10
Nodes (10): find_phrase(), flat_words(), load_words(), normalize_segments(), segments_from_parts(), segments_from_units(), trim_lead(), trim_lead_words() (+2 more)

### Community 12 - "Contratos de Momentos"
Cohesion: 0.15
Nodes (7): make_moment(), norm(), part_indices(), parts_duration(), validate_moment(), Contracts, MomentParts

### Community 13 - "Índice de Unidades"
Cohesion: 0.17
Nodes (8): UnitIndex, find_moments(), unit_features(), find_moments(), build_input(), iter_windows(), overlaps(), pick_non_overlapping()

### Community 14 - "Pessoas e Fotos"
Cohesion: 0.15
Nodes (9): all_mentions(), cover_images(), _entry(), first_mentions(), load_registry(), plan_photos(), plan_pops(), pop_image() (+1 more)

### Community 15 - "Roteiro do Pré-voo"
Cohesion: 0.16
Nodes (9): build_script(), _line(), logo_findings(), Timeline, GraphTests, TimelineTests, AdEdgesAndOverlayNames, CaptionWindow (+1 more)

### Community 16 - "Render"
Cohesion: 0.19
Nodes (10): cards_cfg(), check_asset(), credits_for(), find_source(), make_overlay(), render(), resolve_cards(), resolve_pops() (+2 more)

### Community 17 - "Pré-voo"
Cohesion: 0.13
Nodes (11): cards_markdown(), crop_window(), is_protected(), photo_findings(), played_words(), seam_findings(), sentence_changes(), speaker_at() (+3 more)

### Community 18 - "Cartões"
Cohesion: 0.16
Nodes (9): ass_events(), resolve(), _rrect(), style_lines(), tidy(), ts(), validate_items(), _wrap() (+1 more)

### Community 20 - "GSAP (vendor)"
Cohesion: 0.18
Nodes (16): cb(), dc(), Fo(), gb(), hb(), jb(), kb(), ob() (+8 more)

### Community 21 - "Grafo ffmpeg"
Cohesion: 0.21
Nodes (7): build(), cx_expr(), Plan, _split_cards_layout(), _split_layout(), _split_top(), _split_video_layout()

### Community 22 - "Legendas ASS"
Cohesion: 0.22
Nodes (7): build_ass(), clean(), events(), no_overlap(), ts(), CaptionTests, words()

### Community 23 - "Receitas"
Cohesion: 0.21
Nodes (4): deep_merge(), identity_dir(), load(), resolve_path()

### Community 24 - "GSAP (vendor)"
Cohesion: 0.21
Nodes (13): _assertThisInitialized(), Hc(), Ic(), jc(), t(), ta(), Timeline(), Tween() (+5 more)

### Community 25 - "GSAP (vendor)"
Cohesion: 0.23
Nodes (12): _a(), Be(), $d(), de(), fe(), ka(), ma(), me() (+4 more)

### Community 26 - "Métricas de Avaliação"
Cohesion: 0.32
Nodes (6): border_error(), hit_at_k(), inter(), iou(), matches(), Metrics

### Community 27 - "Features de Gancho"
Cohesion: 0.35
Nodes (7): hook_score(), host_question(), marks(), payoff_score(), story_starts(), words_n(), Features

### Community 28 - "GSAP (vendor)"
Cohesion: 0.28
Nodes (9): Aa(), Animation(), Ca(), Da(), la(), na(), Ua(), Va() (+1 more)

### Community 29 - "Citação e Menções"
Cohesion: 0.29
Nodes (4): quote_ok(), overlay_mentions(), tok(), findings()

### Community 30 - "Achados Avançados"
Cohesion: 0.33
Nodes (3): advanced_findings(), project_face(), Compose

### Community 31 - "Split-video"
Cohesion: 0.29
Nodes (3): probe_video(), resolve_video_clips(), find_phrase_played()

### Community 32 - "GSAP (vendor)"
Cohesion: 0.33
Nodes (6): Context(), Db(), Eb(), fb(), ib(), Jw()

### Community 34 - "Texto do Post"
Cohesion: 0.60
Nodes (3): hashtags(), make_md(), title_from()

### Community 35 - "GSAP (vendor)"
Cohesion: 0.40
Nodes (5): ae(), ga(), ha(), oe(), pe()

### Community 36 - "GSAP (vendor)"
Cohesion: 0.40
Nodes (5): Sd(), Wd(), Xd(), zd(), ze()

## Knowledge Gaps
- **9 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Timeline` connect `Roteiro do Pré-voo` to `Compliance e Textos`, `Testes Pré-voo`, `Scorecard e Gancho`, `Nível Avançado`, `Testes Golden`, `Testes Split-video`, `Momentos por LLM`, `Testes Pessoas`, `Pessoas e Fotos`, `Render`, `Pré-voo`, `Cartões`, `Entrada e Timeline`, `Grafo ffmpeg`, `Legendas ASS`, `Achados Avançados`, `Split-video`?**
  _High betweenness centrality (0.127) - this node is a cross-community bridge._
- **Are the 36 inferred relationships involving `Timeline` (e.g. with `resolve()` and `build_ass()`) actually correct?**
  _`Timeline` has 36 INFERRED edges - model-reasoned connections that need verification._
- **Should `Assets e Commons` be split into smaller, more focused modules?**
  _Cohesion score 0.05198537095088819 - nodes in this community are weakly interconnected._
- **Why does `read_json()` connect `Compliance e Textos` to `Assets e Commons`, `Câmera e Planos`, `Scorecard e Gancho`, `Contratos e Units`, `Hashing e Cache`, `Resolução de Cortes`, `Pessoas e Fotos`, `Render`, `Receitas`?**
  _High betweenness centrality (0.050) - this node is a cross-community bridge._
- **Are the 30 inferred relationships involving `Campaign` (e.g. with `identity_dir()` and `resolve_path()`) actually correct?**
  _`Campaign` has 30 INFERRED edges - model-reasoned connections that need verification._
- **Should `Compliance e Textos` be split into smaller, more focused modules?**
  _Cohesion score 0.055600106923282544 - nodes in this community are weakly interconnected._
- **Why does `UnitIndex` connect `Índice de Unidades` to `Assets e Commons`, `Compliance e Textos`, `Momentos por LLM`, `Unit`, `Contratos e Units`, `Resolução de Cortes`, `Contratos de Momentos`, `Entrada e Timeline`, `Features de Gancho`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._