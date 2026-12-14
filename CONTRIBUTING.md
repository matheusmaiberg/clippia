# Contributing to Clippia

Thanks for taking the time to contribute. This document explains how to set up the project, run the tests, and get a change merged.

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

- **Report a bug** — open an issue with the bug report form.
- **Request a feature** — open an issue with the feature request form.
- **Improve docs** — typos, clearer examples, missing steps; all welcome.
- **Send code** — bug fixes, tests, new recipes or factories (see below).

If you are unsure whether a change is in scope, open an issue first and ask. Small, focused PRs are much easier to review than large ones.

## Development setup

Requirements: **Python 3.12+**, `ffmpeg`, `ffprobe` (and optionally `yt-dlp` for downloads).

```powershell
git clone https://github.com/matheusmaiberg/clippia.git
cd clippia
py -3.12 -m pip install -e ".[dev]"
clippia --help
```

`.[dev]` installs `pytest`, `ruff`, `Pillow`, `numpy` and `jsonschema`. The optional extras (`.[transcribe]`, `.[cutout]`, `.[vision]`, `.[tts]`, ...) are only needed for the features they unlock.

## Running the tests

```powershell
clippia test            # unittest discovery — the same suite CI's merge gate runs
py -3.12 -m pytest -q   # the same suite through pytest, with better output
py -3.12 -m pytest app/tests/test_core.py -q      # a single file
```

The suite is offline and pure-Python by default. Tests that need `ffmpeg`, a campaign on disk, `node`, or the network are skipped automatically when the dependency is missing (`unittest.skipUnless(...)`), so a clean checkout stays green.

Lint:

```powershell
py -3.12 -m ruff check .
```

CI enforces a small, stable rule set (`E9`, `F63`, `F7`). A wider ruleset currently reports a large pre-existing backlog; tightening it is tracked in [`ROADMAP.md`](ROADMAP.md). Please keep new code clean even where the linter is still lenient.

## Architecture in one line

Layers are strictly `cli -> factories -> core`. `core/` must not import `factories` or `cli`; a factory must not import another factory's `cli.py`. This is enforced by `app/tests/test_arquitetura.py` (it walks imports by AST). See [`app/ARCHITECTURE.md`](app/ARCHITECTURE.md) for the full contract and [`docs/architecture/overview.md`](docs/architecture/overview.md) for an English overview.

Adding a command means adding a factory, not a manual registration:

1. Create `app/factories/<name>/` (add `__init__.py` if it has code).
2. Add `factory.json` (contract `factory/1`) declaring the subcommands.
3. Add `cli.py` with `register(sub)` that creates the subparsers.

Nothing else: the command appears in `clippia --help` on its own.

## Commit guidelines

Use short, imperative, [Conventional-Commits](https://www.conventionalcommits.org/)-style subjects. One idea per commit; small thematic commits are preferred.

```
feat(edit): add podcasts/standard-title recipe
fix(transcribe): retry on 503 from the model host
docs: clarify the pre-flight step
ci: install ffmpeg on the Windows runner
test: cover the empty-units case
```

Within a PR, keep commits reviewable; maintainers may ask for a rebase or squash.

## Pull request flow

1. Fork the repository (or create a branch if you have write access).
2. Branch from **`main`**: `git checkout -b fix/short-description`.
3. Make your change. Add or update tests. Run `clippia test` and `ruff check .`.
4. Update docs if user-visible behavior changes (README, `app/README.md`, `app/ARCHITECTURE.md`).
5. Open a PR against `main` and fill in the pull request template.
6. Wait for CI (test matrix on Ubuntu and Windows; lint) to be green.

Never push directly to `main`; all changes go through a pull request.

## What not to commit

- **Secrets.** No API keys, tokens or `.env` content. `.env` and `.env.*` are gitignored (only `.env.example` is tracked). If you accidentally commit a secret, see [`SECURITY.md`](SECURITY.md).
- **Local data.** `content/` (campaigns, assets, references), `bruto/` and `.clippia/` are local-only and must stay out of the tree.
- **Generated media** and large binaries. Keep the repo runnable in a clean checkout.
- **`graphify-out/`** is versioned on purpose — do not untrack it; regenerate it with the project workflow when relevant.

A pre-submit check:

```powershell
git status --short
git diff --cached            # read every staged line before committing
```

## Style

- **Comments and internal docs are written in Brazilian Portuguese (pt-BR); public-facing docs (this file, README, templates) are in English.** Do not translate the codebase.
- Four-space indentation, one statement per line, no unused imports in new code.
- Prefer pure functions separated from I/O so they can be tested without a model or the network.
- Long-running work must be resumable and write atomically (`.tmp` + rename).
- Do not add a CLI flag that changes the output directory; output paths live in `settings/*.yaml`.

## Reviewing and merging

Maintainers review for correctness, tests, and fit with the architecture. A change is mergeable when CI is green and at least one maintainer approves. See [`GOVERNANCE.md`](GOVERNANCE.md) for how decisions are made.
