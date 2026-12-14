# Roadmap

This is a short, honest roadmap. Dates are intentions, not commitments, and
priorities shift with real usage. See [`CHANGELOG.md`](CHANGELOG.md) for shipped
work and [`GOVERNANCE.md`](GOVERNANCE.md) for how direction is set.

Legend: **Now** = actively being worked on · **Next** = queued · **Later** =
wanted, not scheduled.

## Now

- **Make the project genuinely open.** Public repository, English entry-point
  docs, community health files, CI green on Linux and Windows. (Most of this
  lands with the current change set.)
- **Stabilize the interfaces.** Freeze the `clip.json` spec, `factory/1`
  contract and `recipe/1` schema before 1.0.

## Next

- **First tagged release (1.0).** A version that a stranger can install and run
  end to end without reading the internals.
- **Grow the lint baseline.** TODAY `ruff` enforces only `E9`, `F63`, `F7`; the
  wider ruleset reports a large pre-existing backlog (~1.5k findings). Adopt
  rules incrementally (`F401` unused imports, then `B`, `UP`, `SIM`) without
  breaking `main`.
- **Fix real latent bugs found by lint.** Several `F821` undefined-name reports
  point at genuine lazy-import/annotation gaps in `app/`; fix them with tests.
- **Windows and Linux parity in CI** for the media path (transcription and render
  smoke tests using generated fixtures, so no campaign data is required).

## Later

- **Packaging.** Publish to PyPI and add a `pipx`/`uv` install path.
- **Plugin surface.** Document the factory contract so third parties can ship
  recipes and effects without forking.
- **More recipes and styles.** Community-contributed editing looks.

## Explicit non-goals

- A GUI or a hosted service. Clippia is a local, scriptable CLI.
- Bundling media or campaign data in the repository.
- Generating faces, voices, or brand marks with AI (see the campaign rules).
