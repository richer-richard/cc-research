# Changelog

All notable changes to **cc-research** are documented here. Versions follow [Semantic Versioning](https://semver.org).

> The `version` in `plugin/.claude-plugin/plugin.json` and the `cc-research` entry `version` in `.claude-plugin/marketplace.json` must match the latest released version below; the SDK package (`sdk/pyproject.toml` + `sdk/cc_research/__init__.py`) is bumped in lockstep. To ship an update: bump all of them, push, and users refresh with `/plugin marketplace update`.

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
