# PRD — Applying Clippia to open-source token/benefit programs (OpenAI & Anthropic)

**File:** `docs/prds/opensource-token-programs/prd.md`
**Status:** proposed — awaiting maintainer decision
**Date:** 2026-12-13
**Sibling document:** [`checklist.md`](checklist.md) (actionable per-program checklists)
**Research date:** all program facts below were read on **2026-12-13**. Programs change; re-verify before submitting.

> **Honesty statement (read first).** Both programs target projects with *significant
> use, broad adoption, or clear ecosystem importance*. Clippia today (v0.1.0, a
> single maintainer, a private repository, no measurable adoption) **does not meet
> any of the hard, numeric criteria**. This PRD does not assume acceptance. It (a)
> states the gap honestly, (b) defines the readiness work that closes the largest
> gaps, (c) prepares the strongest truthful application, and (d) sets measurable
> targets to reach *before* applying. Selection is the vendors' sole decision.

Legend: **[P]** verified on the program's primary page/form · **[S]** secondary/community source, treat as approximate · **[R]** verified against this repository.

---

## 1. Problem statement and why Clippia is a candidate

### 1.1 Problem

Maintaining an open-source project like Clippia costs money the project does not
have: LLM inference to run the moment-discovery swarm, coding-agent usage to write
tests/reviews, CI minutes, and — increasingly — the time to keep documentation,
recipes and community files healthy. Vendor programs exist precisely to offset
that, but they reward demonstrated adoption, so a young project must earn its way
in with readiness work first.

### 1.2 Why Clippia is a plausible candidate

| Attribute | Value | Evidence |
|---|---|---|
| Category | Developer tooling for media/post-production: a CPU-only CLI that turns podcasts/interviews into vertical clips | [R] `README.md`, `app/` |
| License | **MIT** (OSI-approved — passes the "OSI-approved license" screen in both programs) | [R] `LICENSE`, `pyproject.toml` (`License-Expression: MIT`) |
| Maturity | Pre-1.0 (`0.1.0`) but substantial: 24 factories, 16+ recipes, an agent swarm, a mandatory pre-flight checker | [R] `app/factories/`, `app/tests/` |
| Test health | **1389 tests pass** on a clean checkout; CI added in this change set | [R] `py -3.12 -m pytest -q` |
| Real-world use | Built to produce real Shorts/Reels for named campaigns with brand rules; in active daily use by the maintainer | [R] `settings/campaigns.yaml`, `docs/prds/` |
| Public docs | English README, contributing, security, CoC, architecture overview added in this change set | [R] root docs |
| Ecosystem relevance | Automatic speech-to-clip with an auditable, offline-capable pipeline; usable on CPU without a GPU or cloud account | [R] `app/ARCHITECTURE.md` |

### 1.3 The honest gap

Both programs are anchored on **adoption**: repository usage, dependent
projects, downloads, or contributions to the wider ecosystem ([P]). Clippia has
none of that on record yet, and its GitHub repository is currently **private**
([R] `gh repo view` → `visibility: PRIVATE`), which *disqualifies it from the
OpenAI form outright* (the form requires a public repository URL). Closing this
gap is the core of the plan.

---

## 2. Goals, non-goals and success metrics

### 2.1 Goals

| ID | Goal |
|---|---|
| G1 | Make Clippia's repository, docs and CI genuinely public-project ready (mostly done in this change set). |
| G2 | Reach threshold-adjacent, *credible* adoption signals so an application is not dismissed on numbers alone. |
| G3 | Submit a truthful, well-evidenced application to **Codex for Open Source** first (discretionary, no numeric floor), then to **Claude for Open Source**. |
| G4 | Have a clear, low-effort answer ready for the operational/reporting asks of both programs. |

### 2.2 Non-goals

- **Not** chasing metrics artificially (no star farms, no fake dependents). Both
  programs screen for fraud and may revoke benefits ([P] OpenAI §6).
- **Not** translating the whole codebase to English. Public-facing docs are English;
  internal comments/docs stay pt-BR by maintainer decision ([R] `AGENTS.md`).
- **Not** promising acceptance. Selection is discretionary; benefits are personal,
  non-transferable and have no cash value ([P] OpenAI §4).
- **Not** doing this in place of shipping the product.

### 2.3 Success metrics

| Metric | Baseline (2026-12-13) | Target before applying |
|---|---|---|
| Repository visibility | private [R] | **public** |
| GitHub stars | 0 [R] | ≥ 25 (directional, **not** a stated threshold) |
| Releases | 0 tags | ≥ 1 tagged release (`v0.1.0` or `v1.0.0`) |
| PyPI presence | not published | published with documented download counter |
| External contributors | 0 | ≥ 3 (merged PRs from others) |
| CI | lint/test workflow added here | green on Ubuntu + Windows for 4 consecutive weeks |
| Public docs | added here | issue/PR templates used by ≥ 1 outside report |
| Dependent repos | 0 | ≥ 1 (or a written "ecosystem impact" narrative) |

> Stars and downloads are shown as directional signals only. The Anthropic page
> uses *dependent repos / dependent packages / monthly downloads / external
> contributors / OpenSSF criticality* ([P]); the OpenAI page uses *repository usage,
> ecosystem importance and evidence of active maintenance* ([P]). Neither states a
> minimum star count.

---

## 3. Eligibility matrix

### 3.1 OpenAI — Codex for Open Source

Primary sources: the application form `https://openai.com/form/codex-for-oss/` and
the program page `https://developers.openai.com/codex/codex-for-oss` ([P]).

| # | Requirement (source) | Clippia today | Status |
|---|---|---|---|
| O1 | Valid **ChatGPT account** ([P] terms §2) | Any account can create one | ✅ meets (to do: create/verify) |
| O2 | **Public GitHub profile** ([P] form field) | Profile can be public | 🟡 to do |
| O3 | **Public GitHub repository URL** ([P] form field) | Repository is **private** [R] | 🔴 **blocker** — must go public |
| O4 | Applicant is a **primary or core maintainer** ([P] form field) | Sole maintainer [R] | ✅ meets |
| O5 | Repository **usage / ecosystem importance** ([P]) | No measured usage | 🔴 does not meet yet |
| O6 | **Evidence of active maintenance** — PR review, issue triage, releases ([P]) | Active development; no external PRs/issues/releases yet [R] | 🟡 partial |
| O7 | "If your project doesn't fit but plays an important role, apply anyway and explain why" ([P]) | Can submit a narrative | 🟡 the realistic path |
| O8 | Accurate info + possible identity/repository verification ([P] terms §2–§3) | Can provide | ✅ meets |
| O9 | Program capacity / OpenAI discretion ([P] terms §3) | Outside our control | ⚪ n/a |

**Verdict:** apply once O3 is cleared. O1/O4/O8 are satisfied; O5–O7 are addressed by
the "explain why it matters" narrative and by shipping adoption signals first.

### 3.2 Anthropic — Claude for Open Source

Primary source: `https://claude.com/contact-sales/claude-for-oss` ([P]). Eligibility
(any **one** row qualifies):

| # | Requirement (source) | Clippia today | Status |
|---|---|---|---|
| A1 | **Maintainer/library author:** ≥ 500 dependent repos, **or** ≥ 100 dependent packages, **or** ≥ 200,000 combined monthly downloads across registries ([P]) | 0 dependents; not on PyPI [R] | 🔴 does not meet |
| A2 | **Core contributor** to a recognized foundation/language project (CPython, Rust, Node.js TSC, Apache PMC, CNCF, Kubernetes, Linux kernel, Django, Rails, or similar) ([P]) | No [R] | 🔴 does not meet |
| A3 | **Active contributor:** ≥ 100 merged PRs into repos you do not own in the last 12 months ([P]) | Unknown for the maintainer's personal GitHub; not from this repo | ⚪ **to verify (personal)** |
| A4 | **Community builder:** a repo with ≥ 20 unique external contributors (merged PRs, last 12 months) ([P]) | 0 external contributors [R] | 🔴 does not meet |
| A5 | **Critical infrastructure:** a maintained repo with **OpenSSF criticality ≥ 0.4** ([P]) | Not on the OpenSSF radar [R] | 🔴 does not meet |
| A6 | OSI-approved license ([S] community summary) | **MIT** [R] | ✅ meets |
| A7 | Established GitHub account; OAuth can read contributions ([P] form flow) | Account exists; OAuth flow public | ✅ meets |
| A8 | "Don't quite fit? Apply anyway and tell us about it." ([P]) | Can submit a narrative | 🟡 the realistic path |
| A9 | "Ecosystem Impact Track" for projects that matter without hitting benchmarks ([S]) | Could argue offline, CPU-only clipping for the creator long tail | 🟡 to prepare |
| A10 | Star count no longer counts; ecosystem impact + real contributions do (as of ~2026-07) ([S]) | Informational | ⚪ n/a |

**Verdict:** do **not** apply to Anthropic yet on the numbers. Either (a) A3 is true
for the maintainer's personal profile — then apply now — or (b) pursue A1 by
publishing to PyPI and building dependents/downloads, then apply via the
"don't quite fit" / Ecosystem Impact route.

### 3.3 What actually blocks us (ranked)

1. **Repository is private** — hard blocker for OpenAI; disqualifying in spirit for Anthropic. [R]
2. **No release, no PyPI, no downloads, no dependents** — the core Anthropic axes. [R]
3. **No external contributors yet** — weakens both "active maintenance" and "community" reads. [R]
4. **Docs majority pt-BR** — mitigated: public docs are now English. [R]
5. **Single maintainer** — acceptable to both (they explicitly invite core maintainers), but adoption still has to be real. [P]

---

## 4. What Clippia gains and how the granted tokens/credits would be used

Both programs hand out *access*, not cash: OpenAI grants **6 months of ChatGPT Pro
(which includes Codex), conditional Codex Security, and API credits** via the Codex
Open Source Fund ([P]); Anthropic grants **6 months of free Claude Ultra** ([P]).
That maps directly onto Clippia's real inference and maintenance workload.

| Program benefit | Concrete Clippia use | Where in the code |
|---|---|---|
| **Claude Ultra** (Claude Code/web) | Day-to-day coding, writing/repairing tests, refactors, review, docs, triaging issues | whole repo; largest payoff in `app/tests/`, `app/factories/edit/` |
| **Codex (ChatGPT Pro)** | Same, on the OpenAI side; power **GitHub PR review and maintainer automation** | `.github/`, `app/` |
| **OpenAI API credits** (Codex Open Source Fund) | Automate PR review, release workflows, changelog generation, test triage in CI | `.github/workflows/` |
| **Codex Security** (conditional) | Deeper security review of the parsing/IO paths and the `.env`-handling code | `app/core/llm_client.py`, `app/core/atomicio.py` |
| **Either LLM** | Run/expand the **agent swarm**: episode mapping, moment discovery, cold-viewer scoring, B-roll planning, SEO/post copy | `app/factories/agents/swarm/`, `app/prompts/` |
| **Either LLM** | OCR-free but text-heavy work: transcript repair/health, chapter/ficha generation, visual-check prompts | `app/core/transcript_health.py`, `app/factories/motion/` |

**Why this is real, not decorative.** Clippia already ships an LLM pipeline
(`core/llm_client.py` + `core/llm_budget.py` + `core/llm_cache.py`) that is
*deliberately constrained* to free/allow-listed models today because paid inference
is unaffordable for a solo maintainer ([R] `app/ARCHITECTURE.md`, `.env.example`
`OPENROUTER_ONLY_FREE=1`). Granted credits would let the project test stronger
models for the exact tasks the product needs — better cold-viewer scoring, better
chapter/ficha extraction, better B-roll planning — and let a coding agent carry the
test/CI/review load that currently competes with feature work.

**Transcription itself stays local** (Whisper on CPU); credits are not needed for
it, which is a point in the project's favour (low marginal cost, privacy-preserving).

---

## 5. Technical readiness: what this change set already did

The following directly support an application and are **done** (see
[`checklist.md`](checklist.md) for the per-program view):

| Artefact | Purpose for the application |
|---|---|
| `README.md` (English) + `README.pt-BR.md` preserved | A stranger and a reviewer can understand the project in English |
| `CONTRIBUTING.md` | Proves a real contribution path (setup, tests, commit/PR flow, what not to commit) |
| `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1) | Community health signal explicitly named as useful by reviewers ([S]) |
| `SECURITY.md` | "Evidence of active maintenance"; defines the private-disclosure path |
| `SUPPORT.md`, `GOVERNANCE.md` | Who maintains, how to get help, how to become a maintainer |
| `CHANGELOG.md` (Keep a Changelog) + `ROADMAP.md` | Release discipline and direction |
| `.github/ISSUE_TEMPLATE/*`, `pull_request_template.md` | Lower the barrier for the first external report/PR |
| `.github/dependabot.yml` | Dependency hygiene (pip + GitHub Actions, weekly) |
| `.github/workflows/ci.yml` | **CI green on Ubuntu + Windows** + lint — "active maintenance" evidence |
| `docs/architecture/overview.md` | English architecture for outside contributors |
| `pyproject.toml` (SPDX `MIT`, `license-files`, classifiers, URLs, `[tool.ruff]`, `[tool.pytest.ini_options]`) | Machine-readable license + installable package + reproducible tests/lint |
| `CITATION.cff`, `.editorconfig` | Citation + consistent contributions |
| `LICENSE` (MIT) | OSI-approved — satisfies A6 and OpenAI's license screen |
| Local verification | `py -3.12 -m pytest -q` → **1389 passed**; `ruff check .` → clean [R] |

**Not done (needs a human/production step):** make the repository **public**; cut a
**release/tag**; optionally **publish to PyPI**; recruit the first external
contributors.

---

## 6. Application playbook

### 6.1 Order and timing

1. **OpenAI first.** Discretionary, no numeric threshold, and explicitly invites
   "apply anyway" narratives ([P]). Rolling review; decisions by email ([P]).
2. **Anthropic second.** Only after either verifying A3 (personal 100+ merged PRs)
   or accumulating downloads/dependents. Also rolling; community reports a large
   but finite cap (~10k beneficiaries) ([S]).
3. **No hard deadline** exists for either program ([P] rolling review). The real
   deadline is *before adoption momentum fades*: apply within ~1 quarter of going
   public.

### 6.2 Codex for Open Source — form fields and paste-ready answers

The form asks for: **First name, Last name, Email** (the ChatGPT account's email),
**GitHub username** (profile must be public), **GitHub repository URL** (repository
must be public), and a **role** radio (*Primary maintainer* / *Core maintainer*)
([P]). Fill the role as **Primary maintainer**.

Suggested repository description / "why it matters" (adapt; keep it truthful):

> Clippia is a CPU-only command-line tool that turns podcasts and interviews into
> vertical clips (Shorts/Reels/TikTok). It is MIT-licensed, needs no GPU and no
> cloud account, and is built for creators and small editors who cannot afford
> per-minute transcription/editing services. It ships a mandatory "cold viewer"
> pre-flight check, declarative FFmpeg recipes, and an optional LLM swarm for
> moment discovery and scoring. I am the sole maintainer; the project is in daily
> use to produce real published clips. I am applying to cover the inference and
> coding-agent costs of growing it into a general, well-tested tool and to power
> PR review and release automation.

If asked "repository usage / importance":

> Early-stage and not yet widely depended on. Its importance is the category it
> serves: reproducible, local, auditable clip generation for the creator long tail,
> with a quality gate (pre-flight) that most open tooling omits. I am publishing it
> precisely so others can build on the recipes/effects and extend it rather than
> each person rewriting FFmpeg graphs.

### 6.3 Claude for Open Source — flow and answers

The official page is `https://claude.com/contact-sales/claude-for-oss`; the form
verifies contributions through **GitHub OAuth** ([P]). The application should
select the criterion you actually meet (or use the "don't quite fit" option) and
provide specifics: **download numbers, repo/package metrics, contributions in the
last year** ([S]).

Ready answers for the specific asks:

- **"Which criterion?"** → *"Don't quite fit"* / Ecosystem Impact (until A1/A4 is met).
- **Download/repo metrics** → report real numbers or say "not yet published to a
  registry" — never inflate.
- **Last-year contributions** → list merged PRs to *other* projects from the
  maintainer's personal profile if any (this is A3 and could qualify outright).
- **Ecosystem-impact narrative** →
  > Clippia serves a group that standard tools underserve: solo creators and small
  > editors who need reproducible vertical clips without a GPU or a paid API. It is
  > MIT-licensed and privacy-preserving — transcription runs locally and only text
  > ever reaches a model. Its recipes/effects are a declarative extension surface,
  > so the value compounds for the whole category rather than one channel.

### 6.4 Links (bookmark these)

- OpenAI info: https://developers.openai.com/codex/codex-for-oss
- OpenAI application: https://openai.com/form/codex-for-oss/
- OpenAI program terms: https://developers.openai.com/codex/codex-for-oss-terms
- Anthropic program: https://claude.com/contact-sales/claude-for-oss
- Anthropic program terms: https://www.anthropic.com/claude-for-oss-terms

---

## 7. Operational and reporting requirements

| Requirement (source) | What it means for Clippia |
|---|---|
| Benefits are **personal, non-transferable, no cash value**, may expire if not redeemed ([P] OpenAI §4) | Assign to the maintainer's own account; redeem promptly |
| **API credits / Codex Security** may need separate review and extra checks ([P] OpenAI §5) | Expect a second step; be ready to prove repository control/ownership |
| Program terms may change; OpenAI may pause/limit/revoke at any time ([P] OpenAI §8, §6) | Do not build a hard dependency on free credits; keep the free-model path working |
| Applications must be **accurate**; OpenAI may verify identity, affiliation and maintainer status ([P] OpenAI §2–§3) | Keep `GOVERNANCE.md`/`CODEOWNERS`-style ownership clear; keep the repo public |
| Anthropic grant **ends after 6 months**; a prior paid plan resumes at its old rate unless cancelled ([P]) | Plan a post-grant budget (return to free/allow-listed models) |
| Anthropic asks for **download/repo metrics and last-year contributions**, verified via GitHub OAuth ([P]) | Publish metrics honestly; keep contribution history public |
| Both programs implicitly expect **continued active maintenance** ([P]) | Keep CI green, cut releases, respond to issues, update `CHANGELOG.md` |

Reporting cadence to maintain internally: a short note per release in
`CHANGELOG.md`, and a quarterly check of the readiness metrics in §2.3.

---

## 8. Risks and mitigations

| # | Risk | S | P | S×P | Mitigation |
|---|---|---|---|---|---|
| R1 | **Repository is private** → disqualified from the OpenAI form; undermines "public project" | 5 | 5 | 25 | Make it public as the first action; treat as prerequisite, not optional |
| R2 | **No adoption numbers** → dismissed by both programs | 4 | 4 | 16 | Publish to PyPI; ship a tagged release; recruit ≥ 3 external contributors; apply via the "explain why it matters" narrative |
| R3 | **Docs mostly pt-BR** → reviewers cannot assess quickly | 3 | 3 | 9 | Public docs now English (`README`, `CONTRIBUTING`, `SECURITY`, architecture overview); keep pt-BR only internally |
| R4 | **Solo maintainer** → "active maintenance" and "community" reads look thin | 3 | 4 | 12 | Both programs explicitly invite core maintainers; add `CODEOWNERS`, issue templates, a stated path to co-maintainership (`GOVERNANCE.md`) |
| R5 | **Local-media dependency** → hard to evaluate without campaign data | 2 | 3 | 6 | Tests are offline and skip cleanly; document a no-data demo path; keep golden files in-repo |
| R6 | **Program rules change / benefits revoked / cap reached** | 3 | 3 | 9 | Keep the free/allow-listed model path production-ready; do not depend on credits |
| R7 | **Perceived metric-gaming** → reputational risk and possible revocation | 4 | 2 | 8 | Never inflate; report real (possibly zero) numbers; no star/dependency farming |
| R8 | **Time cost** of the application and readiness work | 2 | 4 | 8 | Follow `checklist.md`; time-box; apply in tiers (OpenAI now, Anthropic later) |

---

## 9. References (all read 2026-12-13)

**Primary**
1. OpenAI — *Codex for Open Source* (program page): https://developers.openai.com/codex/codex-for-oss
2. OpenAI — *Codex for Open Source* (application form): https://openai.com/form/codex-for-oss/
3. OpenAI — *Codex for Open Source Program Terms*: https://developers.openai.com/codex/codex-for-oss-terms
4. Anthropic — *Claude for Open Source* (program page + eligibility): https://claude.com/contact-sales/claude-for-oss
5. Anthropic — *Claude for OSS Terms and Conditions*: https://www.anthropic.com/claude-for-oss-terms

**Secondary / community (treat as approximate)**
6. GitHub issue search showing "Claude for Open Source" in the wild, incl. the OAuth flow `/api/github/oss-callback` and the phrase "Ecosystem Impact Track": https://github.com/search?q=%22Claude+for+Open+Source%22&type=issues
7. `rinuedit-tools` issue #1 citing the Anthropic criteria list: https://github.com/rinu7/rinuedit-tools/issues/1
8. Community note tying Anthropic support programs together (Claude for Startups/Open Source/Corps): https://github.com/quintessence-lab/mdTechKnowledge/issues/338
9. Anthropic — *Claude for Startups* (adjacent, later-stage track; Team plan + \$1,000 credits, announced 2026-10-06): https://claude.com/programs/startups

**Repository evidence**
10. `LICENSE`, `pyproject.toml` (License-Expression: MIT), `README.md`, `AGENTS.md`, `app/ARCHITECTURE.md`, `settings/*.yaml`
11. Local runs on 2026-12-13: `py -3.12 -m pytest -q` → **1389 passed**; `py -3.12 -m ruff check .` → clean; `gh repo view matheusmaiberg/clippia` → `visibility: PRIVATE`, `stargazerCount: 0`

---

## 10. Decisions and open questions

| # | Decision | Rationale |
|---|---|---|
| D1 | Apply to OpenAI first | Discretionary criteria, explicit "apply anyway"; no numeric threshold |
| D2 | Make the repo public before any application | Hard blocker for the OpenAI form; expected by Anthropic |
| D3 | Keep code comments/internal docs in pt-BR | Maintainer decision; public docs are English instead |
| D4 | Write the PRD in English | It is an external-facing document |
| D5 | Do not inflate any metric | Fraud screening and integrity ([P] OpenAI §6) |

**Open questions (need the human):**
1. Is the maintainer's **personal** GitHub account eligible under A3 (≥ 100 merged
   PRs into repos they don't own in the last 12 months)? If yes, the Anthropic
   timeline shortens dramatically.
2. Who is the public contact for the Code of Conduct / support (a real email)?
3. Is making the repository public approved, and under which organization/owner?
4. Is publishing to PyPI approved (it exposes the name and download metrics)?
