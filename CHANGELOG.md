# Changelog

All notable changes to **cc-research** are documented here. Versions follow [Semantic Versioning](https://semver.org).

> The `version` in `plugin/.claude-plugin/plugin.json` and the `cc-research` entry `version` in `.claude-plugin/marketplace.json` must match the latest released version below. To ship an update: bump all three, push, and users refresh with `/plugin marketplace update`.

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
