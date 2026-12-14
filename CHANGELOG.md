# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project aims to adhere to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Open-source readiness: English `README.md` (with `README.pt-BR.md` preserved),
  `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `SUPPORT.md`,
  `GOVERNANCE.md`, `ROADMAP.md`, `CHANGELOG.md`, `CITATION.cff` and `.editorconfig`.
- GitHub community health files: issue forms, pull request template, Dependabot
  config, and a CI workflow (test matrix on Ubuntu and Windows + lint).
- Contributor-oriented English overview at `docs/architecture/overview.md`.
- PRD for open-source token/benefit programs at
  `docs/prds/opensource-token-programs/`.

### Changed

- `pyproject.toml`: SPDX license expression and `license-files`, expanded
  classifiers and project URLs, `ruff` and `pytest` configuration.

## [0.1.0] - 2026-12-13

Initial public baseline.

### Added

- CPU-only pipeline to download/ingest episodes, transcribe with Whisper, build
  timed units, find candidate moments, and assemble vertical clips with FFmpeg.
- Mandatory pre-flight ("cold viewer") check before rendering.
- Declarative editing recipes and an automatic factory-based command system.
- Optional LLM agent swarm (moment discovery, scoring, B-roll planning, SEO).
- `clippia test` suite (1300+ tests) and schema-validation tooling.

[Unreleased]: https://github.com/matheusmaiberg/clippia/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/matheusmaiberg/clippia/releases/tag/v0.1.0
