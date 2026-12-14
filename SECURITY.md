# Security Policy

## Supported versions

Clippia is pre-1.0 and ships from a single line of development. Security fixes
are made on `main` and released as new patch versions.

| Version | Supported |
| ------- | --------- |
| 0.1.x (latest `main`) | ✅ |
| older   | ❌ |

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Use GitHub's private vulnerability reporting: open the repository's **Security**
tab and choose **Report a vulnerability**. That creates a private thread visible
only to the maintainers.

If private reporting is unavailable, contact the maintainer, Matheus Maiberg,
through GitHub ([@matheusmaiberg](https://github.com/matheusmaiberg)) and ask for
a private channel.

Please include:

- a description of the issue and its impact;
- steps to reproduce (a minimal example if possible);
- the affected version or commit;
- any suggested fix.

### What to expect

- **Acknowledgement** within 5 working days.
- **Assessment** and a first response with a plan within 10 working days.
- **Fix and disclosure**: coordinated with you; credit given if you want it.
  Please allow a reasonable window before public disclosure.

## Scope

In scope:

- The Clippia code in this repository (the `clippia` CLI, `app/` factories).
- Issues that leak secrets, execute untrusted input, or write outside the
  documented output paths.

Out of scope:

- Vulnerabilities in third-party dependencies (report them upstream; we will
  still bump the version). See Dependabot for tracked updates.
- The local-only data trees (`content/`, `bruto/`, `.clippia/`), which are not
  distributed with the project.
- Social engineering and physical attacks.

## How Clippia handles secrets

- API keys are read **only** from environment variables or a local `.env` file
  at the project root. `.env` and `.env.*` are gitignored; only `.env.example`
  (with empty values) is tracked.
- Keys are never written to logs, error messages, caches, or committed files.
  The LLM client masks the key in any diagnostic output.
- Only text is ever sent to a model host; media files never leave the machine
  through the LLM pipeline.
- The test suite runs offline; live API calls require a key to be present and are
  opt-in.

If you find a key committed to the repository or its history, treat it as
compromised: rotate it first, then report it privately so the history can be
cleaned.

## Dependency hygiene

Third-party Python dependencies are listed in [`pyproject.toml`](pyproject.toml)
and monitored by [Dependabot](.github/dependabot.yml) (weekly, pip and
GitHub Actions). All current runtime dependencies use permissive licenses
(MIT / BSD / Apache-2.0) compatible with this project's MIT license.
