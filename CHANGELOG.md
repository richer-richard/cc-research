# Changelog

All notable changes to **cc-research** are documented here. Versions follow [Semantic Versioning](https://semver.org).

> The `version` in `plugin/.claude-plugin/plugin.json` and the `cc-research` entry `version` in `.claude-plugin/marketplace.json` must match the latest released version below; the SDK package (`sdk/pyproject.toml` + `sdk/cc_research/__init__.py`) is bumped in lockstep. To ship an update: bump all of them, push, and users refresh with `/plugin marketplace update`.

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
