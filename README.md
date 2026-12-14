# Clippia — Open Source CLI clipping tool

[![CI](https://github.com/matheusmaiberg/clippia/actions/workflows/ci.yml/badge.svg)](https://github.com/matheusmaiberg/clippia/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

A command-line tool that **finds moments, transcribes and assembles vertical clips** (YouTube Shorts / Reels / TikTok) from podcasts and interviews. It runs on CPU — no GPU — with FFmpeg + Whisper, plus an optional LLM-agent pipeline.

> Português? Veja o [`README.pt-BR.md`](README.pt-BR.md). Internal code comments and the deep architecture notes stay in Brazilian Portuguese by design; everything aimed at outside contributors is in English.

## Highlights

- **CPU only.** No GPU, no cloud service required for the core pipeline.
- **Resumable stages.** Transcription, unit building, moment search and render are separate, cacheable commands.
- **Mandatory pre-flight.** Every clip passes a "cold viewer" check before it can be rendered (see [Pre-flight](#pre-flight-is-mandatory)).
- **Factory architecture.** Commands are discovered automatically from `app/factories/<name>/` — there is no manual command list to maintain.
- **Extensible editing.** Declarative recipes (`app/factories/edit/recipes/`) turn a `clip.json` spec into an FFmpeg graph.
- **Optional agents.** A swarm of LLM agents can propose and score moments; it is off by default and never required.

## Requirements

- **Python 3.12+**
- `ffmpeg` and `ffprobe` on `PATH`
- `yt-dlp` on `PATH` (only to download episodes)

## Installation

```powershell
py -3.12 -m pip install -e .
clippia --help
```

The `clippia` entry point is put on `PATH`. Optional features are installed on demand:

```powershell
py -3.12 -m pip install -e ".[transcribe]"   # faster-whisper, ctranslate2, av
py -3.12 -m pip install -e ".[cutout]"       # rembg, Pillow
py -3.12 -m pip install -e ".[dev]"          # pytest + lint
```

## Quick start

Commands are discovered automatically from `app/factories/<name>/` — nothing is registered by hand.

```powershell
clippia --help                      # every command
clippia transcribe --help           # help for one command
clippia test                        # the test suite
```

A typical run (non-versioned data lives in a local `content/` tree — campaigns, `assets/` and `referencias/`):

```powershell
clippia transcribe --campaign <campaign>
clippia units      --campaign <campaign>
clippia find       --method heuristic --campaign <campaign>
clippia clip       --id C01 --name "..." --units u0010-u0020 --hook "LINE 1|LINE 2" --title "..."
clippia render     --campaign <campaign> --spec <clip.json> --recipe podcasts/standard --preflight-only
clippia render     --campaign <campaign> --spec <clip.json> --recipe podcasts/standard
```

### Pre-flight is mandatory

Before rendering any clip, run with `--preflight-only`. The pre-flight reads the script **as a cold viewer** and flags pronouns with no referent, ambiguous referents, a clip that starts mid-conversation, sponsor patches, and more. An `ERROR` blocks the render; `--ignore-preflight` requires an explicit human decision. See `.claude/skills/clip-preflight/SKILL.md`.

### Optional: LLM agents

The swarm uses an API key from the environment (`.env`, never versioned) and defaults to free/allow-listed models:

```powershell
clippia llm-models-refresh
clippia llm-ping
clippia swarm-run  --campaign <campaign> --until critic
clippia swarm-make --campaign <campaign> --clips C01,C02 --recipes standard,standard-interludes --render --post
```

Secrets are read from the environment or a local `.env` file only; they are never printed or committed. See [`SECURITY.md`](SECURITY.md).

## How it fits together

```
app/          all the code (cli -> factories -> core), prompts and tests
  run.py           the single entry point (also reached through `clippia`)
  ARCHITECTURE.md  contracts, recipes and architecture decisions (pt-BR)
content/      LOCAL DATA — gitignored: campaigns/, assets/ and referencias/
docs/         plans and process documentation
.claude/skills/  project skills (clip-preflight, estudo-de-referencia, ...)
settings/     locked output paths and naming (settings/*.yaml)
```

Rendered output goes to `C:\Users\mathe\Videos\Cortes\<type>\<creator>\<campaign>\` with `bruto/`, `cortes/C##/<recipe>.mp4`, `transcricao/` and `documentos/`. **No CLI flag changes the output directory** — paths are locked in `settings/*.yaml`; edit the YAML, never pass `--out`/`--dir`.

Read [`app/README.md`](app/README.md) for the command list and [`app/ARCHITECTURE.md`](app/ARCHITECTURE.md) for contracts, recipes and decisions (pt-BR). A contributor-oriented English overview lives in [`docs/architecture/overview.md`](docs/architecture/overview.md).

## Tests

```powershell
clippia test            # unittest discovery (what CI's merge gate runs)
py -3.12 -m pytest -q   # same suite through pytest
```

Tests are pure-Python and offline by default. Anything that needs `ffmpeg`, a campaign on disk, or the network is skipped cleanly when the dependency is missing.

## Contributing

Contributions are welcome. Start with [`CONTRIBUTING.md`](CONTRIBUTING.md); the project follows the [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Security issues go through [`SECURITY.md`](SECURITY.md). For everything else, see [`SUPPORT.md`](SUPPORT.md).

## License

MIT — see [`LICENSE`](LICENSE).
