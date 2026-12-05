# Clippia Repository - Code Structure

## Overview
This is the local clippia repository at `C:\Users\mathe\Videos\clipping`, a Python project for podcast/video clipping automation with AI-assisted workflows.

## Excluded Directories (media/audio)
- `referencias/` - Reference videos and audio
- `assets/` - Media assets (images, audio files)
- `Campanhas/` - Campaign data
- `graphify-out/cache/ast/**` - Graphify cache files

## Code Directory Structure

### Root Level
- `clippia.py` - Main module
- `run.py` - CLI entry point
- `pyproject.toml` - Project config ( Poetry )
- `README.md` - Project documentation
- `AGENTS.md` - Agent instructions
- `CLAUDE.md` - Claude configuration
- `.env.example` - Env vars template
- `.env` - Environment variables
- `.gitignore` - Git rules
- `LICENSE` - License

### `app/` - Main Application Code
#### `app/core/` - Core Modules
- `llm_client.py` - LLM client wrapper
- `llm_catalog.py` - Model catalog
- `llm_cache.py` - LLM response cache
- `llm_budget.py` - Budget tracking
- `hashing.py` - Content hashing
- `experiment.py` - Experiment management
- `contracts.py` - Data contracts
- `cliargs.py` - CLI argument parsing
- `campaign_cfg.py` - Campaign configuration
- `atomicio.py` - Atomic file I/O
- `units_index.py` - Unit index
- `paths.py` - Path utilities
- `stage.py` - Stage management
- `naming.py` - Naming conventions
- `prompt_store.py` - Prompt storage
- `phases.py` - Phase definitions
- `llm_setup.py` - LLM initialization

#### `app/factories/` - Factory Modules
- `edit/` - Video editing recipes and effects
  - `recipe.py`, `cards.py`, `captions.py`, `camera.py`
  - `compliance.py`, `preflight.py`, `post.py`
  - `advanced.py`, `timeline.py`, `graph.py`
  - `people.py`, `seams.py`, `scorecard.py`
  - `resolve.py`, `render.py`, `sfx_bus.py`
- `transcribe/` - Transcription factory
  - `transcribe.py`, `factory.json`, `cli.py`
- `stages/` - Processing stages
  - `units.py`, `factory.json`, `cli.py`, `align.py`
- `moments/` - Moment detection
  - `windows.py`, `llm.py`, `legacy.py`, `heuristic.py`, `features.py`
  - `factory.json`, `cli.py`
- `cutout/` - Video cutout processing
  - `cutout.py`, `factory.json`, `cli.py`
- `motion/` - Motion and transitions
  - `ai_templates.py`, `ai_proof.py`
- `agents/swarm/` - Multi-agent system
  - `runner.py`, `postpack.py`, `make.py`, `cli.py`
  - `swarm.json`, `factory.json`
  - `exemplos/` - Example visual plans
- `assets/` - Asset management
  - `meta.py`, `manifest.py`, `commons.py`, `cli.py`

#### `app/cli/` - Command-Line Interface
- `main.py` - Main CLI entry
- `registry.py` - Command registry
- `output.py` - Output handling
- `factory_contract.py` - Factory contracts

#### `app/prompts/` - Centralized Prompts
- `moment_finder_v3.md`, `moment_finder_v2.md`, `moment_finder_v1.md`
- `moments_v1.md`
- `interlude_designer_v1.md`, `interlude_critic_v1.md`
- `creator_v3.md`, `creator_v2.md`, `creator_v1.md`
- `critic_v3.md`, `critic_v2.md`, `critic_v1.md`
- `arbiter_v3.md`, `arbiter_v2.md`, `arbiter_v1.md`
- `visual_planner_v1.md`, `visual_check_v1.md`
- `smoke_v1.md`, `ping_v1.md`
- `episode_map_v3.md`, `episode_map_v2.md`, `episode_map_v1.md`
- `dur_rule_v2.md`, `dur_rule_v1.md`
- `rules_reviewer_v1.md`, `index.json`

#### `app/tests/` - Test Files
- `test_core.py`, `test_arquitetura.py`, `test_assets.py`
- `test_cli_output.py`, `test_cli_registry.py`
- `test_factories_tools.py`
- `test_editing.py`, `test_advanced.py`, `test_phases.py`
- `test_parts.py`, `test_interludes.py`, `test_scorecard_cards.py`

### `.claude/skills/` - Agent Skills
- `clip-preflight/` - Pre-flight check skill
- `graphify/` - Knowledge graph extraction
- `media-use/` - Media processing utilities
- `estudo-de-referencia/` - Reference study skill
- `elicitacao/` - Problem elicitation skill
- `skill-creator/` - Skill creation tool
- `solucionador/` - Problem solver skill
- `style-sampling/` - Style sampling skill

### Other Code Files
- `extract-audio-data.py` - Audio extraction utility
- `lyria-recipe.py` - Lyria recipe script
- `trusted_program.py` - Program verification

## Key Concepts
- **Factory pattern**: Each factory in `app/factories/<nome>/` has `factory.json` + `cli.py`
- **Campaigns**: `Campanhas/<tipo>/<nome>/` with `raw/`, `transcricao/`, `runs/`, `avaliacao/`, `identidade/`, `cuts/` subdirectories
- **Swarm AI**: Multi-agent workflow with moment_finder → critic → porte → fit → creator
- **Recipes**: Editing recipes in `app/factories/edit/recipes/`
- **Interludios**: Motion transitions in `app/factories/motion/`