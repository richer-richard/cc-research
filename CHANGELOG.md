# Changelog

All notable changes to **cc-research** are documented here. Versions follow [Semantic Versioning](https://semver.org).

> The `version` in `plugin/.claude-plugin/plugin.json` and the `cc-research` entry `version` in `.claude-plugin/marketplace.json` must match the latest Claude-side entry below (currently 1.1.3); the SDK package (`sdk/pyproject.toml` + `sdk/cc_research/__init__.py`) is bumped in lockstep. To ship an update: bump all of them, push, and users refresh with `/plugin marketplace update`. The **Codex plugin** (`plugin-codex/.codex-plugin/plugin.json`) is versioned **independently** (currently 1.2.0) and is not part of this Claude-side lockstep.

## [1.1.3] - 2026-05-23

_Claude plugin + SDK track. (The Codex plugin remains independent at 1.2.0, below.)_

### Changed
- **Researcher turn backstop raised from `maxTurns: 8` to `maxTurns: 16`** (`researcher` and `local-researcher`). The hard turn cap is a runaway backstop, but at 8 it sat *below* the soft "≤ 8 tool calls" budget — a turn can batch several tool calls, so 8 turns is fewer than 8 calls' worth of room — and could cut a normal deep strand off mid-work, before it wrote its evidence files. Doubling it to 16 gives clearance so the backstop only catches a genuine runaway; the self-imposed ≤ 8 tool-call budget stays the everyday governor. The SDK inherits this automatically through the shared agent definitions (`coreloader` → `AgentDefinition(maxTurns=…)`).

### Unchanged
- The ≤ 8 tool-call soft budget, ≤ 5 web researchers/wave, ≤ 2 waves, ≤ 3 local researchers, the orchestrator's `maxTurns: 60`, and the `[#id]` / per-strand / tier substrate. The independent Codex plugin (`plugin-codex/`, 1.2.0) is unaffected — its spawned researchers are soft-budgeted only, with no hard turn cap to raise.

## [1.2.0] - 2026-05-23

### Added — Codex plugin (independent sibling, `plugin-codex/`)
- A standalone **Codex CLI** edition of cc-research, ported from the Claude Code plugin. It reproduces the same research loop and the same on-disk evidence/audit substrate: `runs/<id>/` with `meta.json`, `plan.md`, per-strand `sources-<slug>.jsonl` / `claims-<slug>.jsonl`, and `report.md`; the `[#<id>]` citation sigil; A/B/C/D source tiering; citation styles; the Frame step; load-bearing-claim verification; version-isn't-maturity; the recency + security/CVE pass; quantitative-maturity capture; the `verified` raw-value field; the outlook strand; caveat discipline; and recommendation-not-on-one-weak-source.
- **Independent, no shared core.** `plugin-codex/` keeps its own copy of the method (`skills/research/SKILL.md`), the role contracts (`skills/research/references/*.md`), the Stop-hook audit (`scripts/audit.py`), and the manifest (`.codex-plugin/plugin.json`). The Claude plugin (`plugin/`) and SDK (`sdk/`) are unchanged; the two are kept in sync by hand.
- **Multi-agent fan-out preserved.** The orchestrator spawns one researcher subagent per strand in parallel (Codex `agents.max_threads`, default 6) via natural-language dispatch — Codex has no `Task` tool — and the roles live in the skill because Codex plugins cannot bundle subagents. Optional typed roles ship in `.codex/agents/*.toml`.
- **Audit gate, two layers.** A bundled `Stop` hook (`scripts/audit.py`, fail-open) blocks an uncited/missing report by exiting 2 with a reason — Codex turns that into a continuation prompt to fix it — and the skill self-audits in-band, so the check still runs when `plugin_hooks` is off or the directory isn't trusted.
- **Codex marketplace** at `.agents/plugins/marketplace.json` (entry `cc-research-codex`, `source.path` `./plugin-codex`). Install with `codex plugin marketplace add` → `codex plugin add cc-research-codex` after enabling `[features] hooks` + `plugin_hooks`. New `AGENTS.md` documents the two-plugin layout.

### Versioning
- The Codex plugin (`plugin-codex/.codex-plugin/plugin.json`) is versioned **independently at 1.2.0**; it does not share the Claude plugin's lockstep. The Claude plugin, its marketplace entry, and the SDK remain at **1.1.2**.

## [1.1.2] - 2026-05-22

### Fixed
- **The live task tracker no longer silently no-ops in team-mode sessions.** It now names both real tool families — `TaskCreate` / `TaskUpdate` (with `TaskList` / `TaskGet`) for team-enabled sessions, and `TodoWrite` for standard single-agent sessions (including the headless SDK) — and describes the tracker tool-agnostically so the orchestrator uses whichever its session exposes. Previously only `TodoWrite` was named, so the tracker did nothing in a team session, where the task tools are `TaskCreate`/`TaskUpdate`. Semantics are unchanged: the orchestrator owns the list, subagents never get it, ~one item is `in_progress` at a time, and it is rebuilt from disk on resume.

### Synthesis quality
- **Production-readiness security pass** — for "should I adopt / build on X" questions, the recency self-check widens from "what changed" to "changed *or broke*": one targeted search per main entity for security advisories, CVEs, or breaking incidents in the last ~12 months, persisted as scored, citable per-strand evidence. Skipped cleanly when the question has no adoption/production dimension; incidents are never invented.
- **Maturity is quantified, not just labeled** — the load-bearing-claim step now captures a quantitative adoption signal (e.g. weekly downloads from the package registry it already queries for dist-tags, plus at most one independent usage figure such as a survey %) as scored evidence, so the report can state maturity in real numbers rather than adjectives.
- **Caveat discipline for soft data** — the synthesizer flags a figure whose source is not cleanly extractable (interactive chart, paywalled / JS-rendered table) and prefers a more-extractable prior period or a corroborating second source; a headline usage / adoption / market-share number that carries weight is cross-checked against ≥ 2 independent sources, else stated as single-sourced with lower confidence.
- **Recommendations can't rest on one weak source** — a recommendation's primary quantitative justification may no longer rest on a single C/D-tier source; it must be corroborated by an A/B source, or the claim is softened to match the evidence.

### Added
- **`verified` source field** (optional, nullable) — records the exact value confirmed by a live fetch plus its date (e.g. `"npm dist-tags latest=19.2.6 @2026-05-22"`) for version / maturity / download claims, making "verified live" reproducible. Existing source rows without it remain valid, and the Stop-hook audit is unaffected (it checks only each row's `id`).

### Unchanged
- The in-body `[#<id>]` citation sigil and what the Stop-hook audit checks (still fail-open), the per-strand file set / `plan.md` / `meta.json` / `report.md` substrate, the tier + `[#id]` provenance system, the budget rails, the aim-wide / independence rules, and the v1.1.x citation-style / task-tracker / Frame / outlook / recency machinery. Built-in tools + Claude models only; no new dependencies.

## [1.1.1] - 2026-05-22

### Synthesis quality
- **Per-entity load-bearing-claim verification** — before synthesis, the orchestrator re-confirms each main entity's single most decision-relevant claim (current architecture / conflict-resolution model / maturity / status) against the actual current text of that entity's highest-tier **primary / first-party** source — never a competitor's description or a researcher's paraphrase — and persists any correction as normal per-strand evidence. The synthesizer enforces the same rule and lowers confidence when only a secondary/competitor source backs such a claim.
- **Version strings are not maturity** — a bare semver no longer reads as stability/GA; the release channel / dist-tag (alpha/beta/rc/stable) and the project's own roadmap/status language outrank it, and any discrepancy is stated explicitly.
- **Recency widened from figures to architecture** — the recency self-check now also catches an entity with a rewrite, major-version transition, acquisition, or license change (one targeted "what changed in the last ~12 months" search) and feeds the finding back before synthesis.

### Fixed
- **The SDK install is now self-contained.** The wheel bundles the shared `plugin/` core (agents + `research-method` skill) at `cc_research/_core/plugin/`, so `pipx install` / `pip install` of the SDK works from any directory; previously only an editable install (`pip install -e`) could locate the core. `coreloader` prefers the packaged copy and still falls back to the repo layout for development.
- **The synthesizer no longer silently misses late strands.** It now has `Glob` and discovers every `sources-*.jsonl` / `claims-*.jsonl` itself (the orchestrator's strand list is a hint), matching what the Stop-hook audit already globs — wave-2, `outlook`, and load-bearing-claim correction strands can no longer be dropped.
- **The Stop-hook audit is session-scoped (still fail-open).** A run whose evidence files are all older than a staleness window is treated as abandoned, so an earlier unfinished run can't block an unrelated later turn; and a plan-only run resumed past planning (sources present) is now correctly audited for a report.
- **`--budget 0`** is honored as a real $0 cap and labeled correctly in the banner (was shown as "unlimited").
- **SDK `resume`** restores the run's stored `budget` / `max_turns` / `max_waves` from `meta.json` instead of reverting to defaults; an explicit flag overrides and is persisted.

### Docs / tests
- Clarified that `≤ 8 tool calls per researcher` is a self-imposed budget while `maxTurns: 8` is a turn-cap backstop (it caps agentic turns, not tool calls). Corrected the SDK install ordering in the READMEs. Added unit tests for auth credential resolution + env scrubbing, frontmatter parsing, and the citation audit.

### Unchanged
- The in-body `[#<id>]` citation sigil and what the Stop-hook audit checks, the per-strand file set / `plan.md` / `meta.json` / `report.md` substrate, the budget rails, the aim-wide / independence rules, and the v1.1 citation-style / TodoWrite / Frame / outlook / recency machinery.

## [1.1.0] - 2026-05-21

### Added
- **Citation styles** — choose `inline` (default), `mla`, `apa`, or `chicago` for the report's reference section. The interactive plugin asks once at Scope and records the choice in `meta.json` as `citation_style`; the SDK takes `--citation-style`. The in-body `[#<id>]` sigil and the Stop-hook audit are unchanged — only the reference section's heading/format changes (`## Sources` / `## Works Cited` / `## References` / `## Bibliography`), with the quality-tier annotation kept for `inline` only. Source rows gain `author` + optional `container`/`site_name`.
- **TodoWrite live progress** — the orchestrator maintains a TodoWrite list (one todo per phase + one per strand), flipping items as researchers return; prose narration stays the primary signal. On resume the list is rebuilt from disk.
- **Quality upgrades** — a **Frame** step (one orienting search → a shared "framing fact" passed to every researcher); up to 2 flagged **adjacent** in-source facts per researcher; **forward-looking** synthesis (the orchestrator captures the market-implied path + ≥1 named-institution forecast per entity into an `outlook` strand, and the synthesizer surfaces disagreement); and a **recency self-check** that flags stale anchors before synthesis.

### Unchanged
- The Stop-hook audit (`plugin/scripts/audit.py`) and what it checks (in-body `[#<id>]` resolving to a `sources-*.jsonl` id), the per-strand file set and paths (no merged files), `plan.md`, the budget rails, and the aim-wide / independence rules. The `meta.json` / `sources` / `claims` row *schemas* gained fields (see Added); the files and their roles are otherwise the same.

## [1.0.0] - 2026-05-20

Initial release.

### Added
- **Multi-agent deep-research loop** on Claude models, built-in tools only (WebSearch, WebFetch, Read, Grep, Glob, Write, Task) — no external research APIs, no MCP.
- **Two front-ends sharing one source of truth**:
  - Interactive **plugin**: `/cc-research:research` + bare `/research` (synced via `scripts/sync.sh`), with a Stop-hook citation audit.
  - Headless **Agent SDK** program (`cc-research` console scripts: run/plan/resume/login/whoami/logout).
- **Shared core**: `researcher` (Sonnet), `local-researcher` (Haiku), `synthesizer` (Opus) agents; the `research-method` skill; one flat command with first-argument dispatch (reserved words `plan`/`resume`).
- **Parallel Dispatch**: researcher count derived from independent strands, dispatched in one batched set of Task calls (aim wide, up to the per-wave ceiling).
- **Per-strand evidence** on disk (`sources-<strand>.jsonl` / `claims-<strand>.jsonl`, no shared files) + `report.md` with `[#<id>]` citations; runs are resumable.
- **Auth**: OAuth subscription (Agent SDK credit) by default, API-key fallback (validated before storing); keyring/0600-file storage.
- **Self-hosted single-plugin marketplace** (`.claude-plugin/marketplace.json` at the repo root).
- **No default budget cap** — runs are uncapped; an optional `--budget` enforces a hard cap. Structural rails remain: maxTurns 60, ≤5 web researchers/wave, ≤2 waves, ≤8 tool calls/researcher, ≤3 local researchers.
