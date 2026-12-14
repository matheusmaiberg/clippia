# Governance

Clippia is a small, single-maintainer project. This document describes how it is
run and how that can change.

## Model

- **Benevolent maintainer.** The project has one maintainer, who has final say
  over scope, design, releases, and merges: Matheus Maiberg
  ([@matheusmaiberg](https://github.com/matheusmaiberg)).
- **Pull requests.** Anyone may propose a change. Merges require review and a
  green CI run; the maintainer decides. See [`CONTRIBUTING.md`](CONTRIBUTING.md).
- **Decisions.** Significant design decisions are recorded in
  [`app/ARCHITECTURE.md`](app/ARCHITECTURE.md) and the PRDs under `docs/prds/`,
  with the reasoning and alternatives considered.
- **Licensing.** Contributions are accepted under the project's
  [MIT license](LICENSE) (inbound = outbound).

## Roles

| Role | Can |
| ---- | --- |
| **Users** | Open issues, ask for help, reproduce bugs. |
| **Contributors** | Everything users can, plus send pull requests. |
| **Maintainer** | Merge, release, triage, set direction, manage repository settings. |

## Becoming a maintainer

There is no formal committee process. The path is a track record:

1. Land several high-quality, well-tested contributions over time.
2. Show good judgement in reviews and issue discussions.
3. Be a positive presence under the [Code of Conduct](CODE_OF_CONDUCT.md).

The current maintainer will invite proven contributors to take on a maintainer
role (starting with triage/review rights, later merge rights). If you want more
responsibility, say so in an issue or on a PR — it does not have to be a secret.

## Changing governance

If Clippia grows beyond one maintainer, this document should be replaced with one
that describes a small maintainer team: lazy consensus on routine changes, a
majority for larger decisions, and a documented escalation path. Any such change
is itself a pull request to this file.
