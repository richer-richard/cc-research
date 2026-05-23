# AGENTS.md — Codex guide for the cc-research monorepo

This repository ships **two independent deep-research plugins** that share a method but no code:

- **Claude Code plugin** in `plugin/` + its Python **Agent SDK** front-end in `sdk/`. These are **done and frozen** — do **not** modify them except to update docs. They are versioned in lockstep (independent of the Codex plugin) and have their own marketplace at `.claude-plugin/marketplace.json`.
- **Codex plugin** in `plugin-codex/` (described here). An independent port for the Codex CLI that reproduces the same research method and the same on-disk evidence/audit substrate; only the platform plumbing differs. **No shared core** with the Claude plugin — the two are kept in sync **by hand**.

## Codex plugin layout (`plugin-codex/`)
- `.codex-plugin/plugin.json` — manifest (name `cc-research-codex`, version `1.2.0`; points to `skills/` and `hooks/hooks.json`).
- `skills/research/SKILL.md` — the orchestrator method and the single source of truth for the Codex loop. Invoke with `$research <query>` or let Codex match it implicitly.
  - `skills/research/references/{researcher,local-researcher,synthesizer}.md` — the role contracts the orchestrator pastes into spawned subagents.
  - `skills/research/agents/openai.yaml` — invocation policy + UI metadata.
- `hooks/hooks.json` — a `Stop` hook running `scripts/audit.py`.
- `scripts/audit.py` — the Stop-hook citation/report audit (stdlib only; fail-open).
- `/.agents/plugins/marketplace.json` — the Codex repo marketplace (entry `cc-research-codex`, `source.path` `./plugin-codex`).
- `/.codex/agents/{researcher,local-researcher,synthesizer}.toml` — optional typed subagents (repo-scoped). Plugins can't bundle subagents, so these are a convenience; the skill also works by pasting the contracts into ad-hoc subagents.

## Conventions (match these when editing the Codex plugin)
- **Multi-agent is the point.** The orchestrator fans out **one researcher subagent per independent strand, in parallel** (Codex `agents.max_threads`, default 6; keep it ≥ 5). Never collapse to single-agent sequential — that defeats the loop.
- **Evidence substrate (identical to the Claude plugin):** each run writes `runs/<id>/` with `meta.json`, `plan.md`, per-strand `sources-<slug>.jsonl` / `claims-<slug>.jsonl` (never merged), and `report.md`. In-body citations use the `[#<source-id>]` sigil and must resolve to a `sources-*.jsonl` id. Keep the A/B/C/D source tiering; every figure is a scored, tiered source row (no untiered "specific-detail" citations).
- **Codex built-in tools only:** `web_search`, the shell + file edits, `update_plan` (progress), and natural-language **subagent spawn** (fan-out). No external research APIs, no MCP servers.
- **Two audit layers:** the `Stop` hook (`scripts/audit.py`, fail-open; exit 2 + stderr = continuation) AND a mandatory in-skill self-audit in `SKILL.md`, so a missing/uncited report is caught even when hooks are off (`plugin_hooks` disabled or an untrusted directory).

## Build / test the Codex plugin
- Validate the JSON/YAML/TOML; exercise the audit against a fabricated `runs/` dir: backed citation → exit 0; unbacked → exit 2; stale / garbage / no-run → exit 0.
- Install locally: `codex plugin marketplace add <path-to-this-repo>` → `codex plugin add cc-research-codex` (or the `codex /plugins` browser). Enable hooks with `[features] hooks = true` and `[features] plugin_hooks = true` in `~/.codex/config.toml`, in a trusted directory.

## Don't
- Don't modify `plugin/` or `sdk/` (the Claude side) beyond doc references — they're frozen and independently versioned.
- Don't refactor the two plugins to share code. They are intentionally independent; sync changes by hand.
