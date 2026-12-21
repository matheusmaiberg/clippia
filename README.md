# Clippia

[![CI](https://github.com/matheusmaiberg/clippia/actions/workflows/ci.yml/badge.svg)](https://github.com/matheusmaiberg/clippia/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)](#requirements)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

**Turn podcasts and interviews into publish-ready vertical clips — on CPU, offline, and reproducibly.**

Clippia is a command-line tool that finds moments in long-form audio/video, transcribes them,
and assembles vertical clips (YouTube Shorts / Reels / TikTok) from declarative recipes.
It runs on CPU — no GPU and no cloud account — using FFmpeg + Whisper, with an optional
LLM-agent pipeline for moment discovery and scoring.

> **Editor-support model (2026-12-20):** Clippia prepares and publishes; the hand edit happens
> in the [Concat](https://concat-editor.com) editor via its MCP, driven by the project skill
> [`concat`](.claude/skills/clipper/concat/SKILL.md) — the **main editing skill**. The FFmpeg recipe
> factory stays available as a frozen legacy path. See
> [`docs/prds/apoio-ao-editor/prd.md`](docs/prds/apoio-ao-editor/prd.md).

> Português? Veja o [`README.pt-BR.md`](README.pt-BR.md). Code comments and the deep
> architecture notes stay in Brazilian Portuguese by design; everything aimed at outside
> contributors is in English.

---

## Why this exists

Turning a two-hour podcast into ten good vertical clips is still surprisingly painful:

- **Cloud editors charge by the minute** and want your raw footage uploaded to someone else's server.
- **"AI clipping" tools are black boxes** — you get a clip, not a recipe you can inspect, version and fix.
- **Most pipelines assume a GPU**, which rules out laptops and cheap CI runners.

Clippia takes the opposite position. The whole pipeline is local, deterministic and auditable:
transcription runs on CPU, clips are produced by declarative FFmpeg recipes you can read and
edit, and every clip has to pass a **cold-viewer pre-flight** before it is allowed to render.

Since 2026-12-20 the project leans editor-support: the hand edit lives in Concat (skill
`concat`), and Clippia handles collection, transcription, moment discovery and assets before
the edit, then registration, posting (Postiz) and Content Rewards after it. The recipe factory
is legacy-optional and frozen for new features — see the PRD above.

That makes it useful for the creator long tail — solo podcasters, small editors and community
channels — who need reproducible output without a per-minute bill or a GPU.

## How it works

```
download ──► transcribe ──► units ──► find moments ──► clip spec ──► pre-flight ──► render
 (yt-dlp)     (Whisper,     (timed    (heuristic or     (clip.json)   (cold-viewer   (FFmpeg
               CPU)         segments)  LLM agents)                     check)        recipe)
```

Every stage is a separate, cacheable command, so you can re-run one step without redoing the
whole pipeline.

## Highlights

- **CPU only.** No GPU and no cloud service required for the core pipeline.
- **Privacy-preserving by default.** Audio is transcribed locally; only text ever reaches a model,
  and the agent layer is entirely optional.
- **Reproducible.** A `clip.json` spec plus a recipe produces the same clip on any machine.
- **Declarative editing.** Recipes (`app/factories/edit/recipes/`) describe the FFmpeg graph —
  they are data, not code, so they can be contributed, versioned and diffed.
- **A quality gate, not just a renderer.** The mandatory pre-flight reads the script as a cold
  viewer and flags pronoun references with no referent, mid-conversation starts, sponsor patch
  leftovers and more.
- **Extensible by construction.** Commands are discovered automatically from
  `app/factories/<name>/`; there is no central command registry to keep in sync.
- **Offline-friendly tests.** The suite is pure Python and skips cleanly when `ffmpeg`, media
  files or the network are unavailable — so CI is reproducible on a fresh checkout.

## Requirements

- **Python 3.12+**
- `ffmpeg` and `ffprobe` on `PATH`
- `yt-dlp` on `PATH` (only needed to download episodes)

## Installation

```bash
python -m pip install -e .
clippia --help
```

Optional features are installed on demand:

```bash
python -m pip install -e ".[transcribe]"   # faster-whisper, ctranslate2, av
python -m pip install -e ".[cutout]"       # rembg, Pillow
python -m pip install -e ".[dev]"          # pytest + lint
```

## Quick start

Commands are discovered from `app/factories/<name>/` — nothing is registered by hand.

```bash
clippia --help                      # every command
clippia transcribe --help           # help for one command
clippia test                        # the test suite
```

A typical run (non-versioned data lives in a local `content/` tree — campaigns, `assets/` and `referencias/`):

```bash
clippia transcribe --campaign <campaign>
clippia units      --campaign <campaign>
clippia find       --method heuristic --campaign <campaign>
clippia clip       --id C01 --name "..." --units u0010-u0020 --hook "LINE 1|LINE 2" --title "..."
clippia render     --campaign <campaign> --spec <clip.json> --recipe podcasts/standard --preflight-only
clippia render     --campaign <campaign> --spec <clip.json> --recipe podcasts/standard
```

**Hand-edit path (main):** the final edit happens in Concat via MCP — see the `concat` skill
below. The exported MP4 is registered back into the campaign
(`cortes/00# title/` + `_fontes/post.yaml`) and posted with `post-send` /
`contentrewards-links`.

### The pre-flight gate is mandatory

Before rendering, run with `--preflight-only`. The pre-flight reads the script **as a cold viewer**
and flags pronouns with no referent, ambiguous referents, clips that start mid-conversation,
leftover sponsor reads and similar mistakes. An `ERROR` blocks the render; `--ignore-preflight`
requires an explicit human decision. See `.claude/skills/clip-preflight/SKILL.md`.

### Editing skill: `concat` (main)

The hand edit lives in the Concat editor. The [`concat`](.claude/skills/clipper/concat/SKILL.md) skill
drives it over MCP — layered phases (brief → cuts → captions → B-roll → titles → effects →
QA/export), the editor's caption/timing preferences, and the close/save rule so the project
lock is always released. The repo copy is the source of truth; installing/updating the global
copy is one command:

```powershell
.\.claude\skills\clipper\concat\install.ps1           # dry-run (shows what would change)
.\.claude\skills\clipper\concat\install.ps1 -Apply    # repo -> ~/.claude/skills/concat
.\.claude\skills\clipper\concat\install.ps1 -Check     # verify the two copies match
```

The `clippia` skill follows the same pattern (`.\.claude\skills\clipper\clippia\install.ps1`).

### Optional: LLM agents

The agent swarm proposes and scores moments. It is off by default and never required. It reads an
API key from the environment or a local `.env` file (never committed) and defaults to
free/allow-listed models:

```bash
clippia llm-models-refresh
clippia llm-ping
clippia swarm-run  --campaign <campaign> --until critic
clippia swarm-make --campaign <campaign> --clips C01,C02 --recipes standard,standard-interludes --render --post
```

Secrets are read from the environment only, never printed and never committed. See [`SECURITY.md`](SECURITY.md).

## Architecture

```
app/              all the code (cli -> factories -> core), prompts and tests
  run.py            the single entry point (also reached through `clippia`)
  ARCHITECTURE.md   contracts, recipes and architecture decisions (pt-BR)
content/          LOCAL DATA — gitignored: campaigns/, assets/ and referencias/
docs/             plans and process documentation
  architecture/     contributor-oriented overview (English)
settings/         locked output paths and naming (settings/*.yaml)
.claude/skills/   project skills (clipper/{concat,clippia} — main editing skills, clip-preflight, ...)
```

Output roots and naming are declared in `settings/*.yaml` — **no CLI flag changes the output
directory**. Edit the YAML; do not pass `--out`/`--dir`. This is deliberate: it keeps renders
reproducible and prevents campaigns from being written to unexpected places.

For the command list see [`app/README.md`](app/README.md); for contracts, recipes and decisions
see [`app/ARCHITECTURE.md`](app/ARCHITECTURE.md) (pt-BR); for an English contributor overview see
[`docs/architecture/overview.md`](docs/architecture/overview.md).

## Testing and quality

```bash
clippia test            # unittest discovery (what the merge gate runs)
python -m pytest -q     # same suite through pytest
```

The suite is pure-Python and offline by default. Anything that needs `ffmpeg`, a campaign on disk
or the network is skipped cleanly when the dependency is missing, so a fresh checkout is green on
both Ubuntu and Windows CI.

## Status and roadmap

Clippia is **pre-1.0** and under active development. Priorities are tracked in
[`ROADMAP.md`](ROADMAP.md) and notable changes in [`CHANGELOG.md`](CHANGELOG.md).

## Contributing

Contributions are welcome — recipes, tests, docs and bug reports are all valuable.

- Start with [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup and the PR flow.
- The project follows the [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
- Report security issues privately via [`SECURITY.md`](SECURITY.md).
- Questions and help requests: [`SUPPORT.md`](SUPPORT.md).

If you add an editing recipe, it is just data — open a PR with the recipe and a short note on what
it produces; see `app/factories/edit/recipes/` for examples.

## License

MIT — see [`LICENSE`](LICENSE).