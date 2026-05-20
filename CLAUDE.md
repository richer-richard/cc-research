# cc-research

Multi-agent deep-research tool for Claude Code with **two front-ends sharing one source of truth**. A research loop — orchestrator → parallel researcher subagents → triangulate → synthesize → cite → report — runs on **Claude models only**, using **only built-in tools** (`WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob`, `Write`, `Task`). No external research APIs, no MCP servers. Orchestration logic is Python.

> **Standing rule:** Always create a task list / todo list when executing any multi-step task in this project, and keep it updated as steps complete. (Use the harness task list, or `~/.flow` / `flowctl` if a `.flow` is present in the repo.)

## Architecture & shared core (no duplicated logic)

The single source of truth lives **inside `plugin/`** and is consumed by both front-ends:

| Shared artifact | Path | Used by |
|---|---|---|
| Agent definitions | `plugin/agents/*.md` | plugin natively; SDK via `coreloader.load_agents()` → SDK `agents` option |
| Research method (the loop) | `plugin/skills/research-method/SKILL.md` | plugin invokes it as a skill; SDK injects its text into the orchestrator system prompt |
| The command | `plugin/commands/research.md` | plugin (`/cc-research:research`); symlinked to `~/.claude/commands/research.md` for bare `/research` |

- Top-level `agents/` and `skills/` are **symlinks** into `plugin/` (spec-compat / human navigation only; nothing loads them).
- The shared core must physically live inside `plugin/` because Claude Code skips symlinks that resolve outside a plugin's root.
- `scripts/sync.sh` installs the bare `/research` command (symlink by default, `--copy` for a static copy). The bare alias still **requires the plugin to be enabled** — that's what supplies the shared agents + skill.

```
plugin/
  .claude-plugin/plugin.json        name: cc-research
  commands/research.md              single command, first-argument dispatch
  agents/{researcher,local-researcher,synthesizer}.md
  skills/research-method/SKILL.md    the loop spec + rubric + budgets
  hooks/hooks.json                  Stop hook -> scripts/audit.py
  scripts/audit.py                  citation/report verifier (stdlib only)
agents -> plugin/agents             (symlink)
skills -> plugin/skills             (symlink)
sdk/                                Agent SDK front-end (package "cc-research", import cc_research)
  pyproject.toml  cc_research/{cli,runner,coreloader,auth,runs}.py  README.md
scripts/sync.sh                     install bare /research
runs/<timestamp>/                   per-run evidence (created at run time, gitignored)
```

## Agent roster (pinned model tiers)

| Agent | Model | Tools | Role |
|---|---|---|---|
| orchestrator | session model (SDK default **sonnet**, override `--model`) | Task, WebSearch, WebFetch, Read, Grep, Glob, Write, TodoWrite | plans strands, spawns researchers, triangulates, narrates |
| `researcher` | **sonnet** | Read, Grep, Glob, WebSearch, WebFetch, Write | one web strand → atomic claims + scored sources → shards |
| `local-researcher` | **haiku** | Read, Grep, Glob | one local-file strand (read-only; returns shards as text) |
| `synthesizer` | **opus** | Read, Write | merges shards → `sources.jsonl`/`claims.jsonl`, writes cited `report.md` |

## Research loop phases (defined in `SKILL.md`)
1. **Scope** — restate question, success criteria; create run dir + `meta.json` + `plan.md`.
2. **Plan** — decompose into 3–5 strands, each with a slug and tool-call budget. Narrate "Planning N strands".
3. **Retrieve** — spawn ≤5 web `researcher`s (+ ≤3 `local-researcher`s) in parallel via `Task`. Narrate "Spawning researchers".
4. **Triangulate / gap-check** — read shards; require ≥2 independent good-tier sources for key claims; list gaps. Narrate "Wave 1 done, M gaps".
5. **Optional wave 2** — targeted researchers for gaps (≤2 waves total).
6. **Synthesize** — `synthesizer` merges evidence and writes `report.md`.
7. **Cite** — every `[S<n>]` must resolve to `sources.jsonl` (Stop hook enforces this).
8. **Package** — mark `meta.json` status complete; narrate "Report written to runs/<id>/report.md".

The full-loop mode **must narrate every phase in prose** — narration is the primary progress signal in the TUI.

### Source-quality rubric
A (0.90–1.00) primary/official · B (0.70–0.85) established orgs/reputable journalism · C (0.40–0.65) secondary/blogs/marketing · D (0.10–0.35) anonymous/undated · `local` (~0.6) on-disk files. Prefer A/B; a key claim on a single C/D source is low-confidence and must be flagged.

## On-disk evidence schema — `runs/<run_id>/`
`run_id` = UTC timestamp slug, e.g. `2026-05-20T14-03-10Z`.
- `meta.json` — `{run_id, query, mode, expect_report, created_at, budget_usd, max_turns, max_waves, status}`. Drives resume and the Stop-hook audit.
- `plan.md` — scope, success criteria, strand list, per-strand budgets.
- `strands/<strand>.sources.jsonl` / `.claims.jsonl` — per-researcher shards (each researcher owns its files → no write races). Join key is the source `url`.
- `sources.jsonl` — canonical de-duplicated, numbered sources: `{id:"S1", url, title, publisher, date, quality_tier, quality_score, accessed_at, strands}`.
- `claims.jsonl` — canonical merged claims: `{id:"C1", strand, text, source_ids, confidence, corroboration, stance}`.
- `report.md` — final report with inline `[S<n>]` citations + a `## Sources` section.

## The `/research` command (single command, first-argument dispatch)
One flat command file. The first token selects the mode:
- `/research <query>` — full research loop.
- `/research plan <query>` — plan only (writes `plan.md`, then stops).
- `/research resume <run-id>` — resume `runs/<run-id>/`.

**Reserved-word rule:** `plan` and `resume` are special **only** as the exact first token followed by a space. Anything else (including a query that merely contains those words later) is a full-loop query. There are **no** colon/subdirectory subcommands — subdirectory-namespaced slash commands are a known-broken feature, so dispatch is done on the first argument inside one file.

Two invocation forms, same file: `/cc-research:research` (plugin) and bare `/research` (synced to `~/.claude/commands/`).

### SDK console-script equivalents
- `cc-research "<query>"` — full loop (owns stdout; prints phase/progress/cost).
- `cc-research plan "<query>"` — plan only.
- `cc-research resume <run-id>` — resume.
- `cc-research login | whoami | logout` — auth management.

## Auth / login (OAuth subscription is the default)
`cc-research login` offers:
1. **Sign in with Claude (default).** Runs `claude setup-token` (browser OAuth) → long-lived subscription token stored as our credential. Reuses an existing Claude Code login if one is detected.
2. **Paste an Anthropic API key (fallback).** Validated with one free `GET /v1/models` call before saving. Metered Console billing.

Credentials are stored in the OS keyring if available, else a `0600` file at `~/.config/cc-research/credentials.json`. Secrets are never written to the repo or logs.

**Runtime credential resolution order:** `--api-key` flag → stored OAuth token → stored API key → `CLAUDE_CODE_OAUTH_TOKEN` env → `ANTHROPIC_API_KEY` env → existing Claude Code login → else error ("run `cc-research login`"). On any OAuth/subscription path we **scrub `ANTHROPIC_API_KEY`/`ANTHROPIC_AUTH_TOKEN` from the subprocess env**, because in Claude Code's own precedence the API key outranks the OAuth token and would silently bill the wrong meter.

## Three billing meters (keep them distinct)
- **Interactive plugin** → your Claude **chat subscription** (interactive limits).
- **SDK via OAuth** → the plan's monthly **Agent SDK credit** (separate from chat limits). This is the SDK default.
- **SDK via API key** → **Console** per-token billing.

## Budget controls & defaults
- **Hard cap $5.00/run** (`max_budget_usd`), **warn at $3.00**. `max_turns` **60**.
- **≤5** web researchers/wave, **≤2** waves, **≤8** tool calls/researcher (`maxTurns: 8` in the agent), **≤3** local researchers.
- SDK flags: `--budget`, `--max-turns`, `--max-waves` (also `--warn`, `--model`, `--api-key`, `--out`). Dollar/turn caps are enforced natively by the SDK; the per-wave/per-researcher caps are governed by the skill.

## Verification / dev
- Plugin: `claude plugin validate ./plugin`; load with `claude --plugin-dir ./plugin`.
- Bare command: `scripts/sync.sh` then check `~/.claude/commands/research.md`.
- Audit: pipe a Stop payload to `plugin/scripts/audit.py` with a fabricated `runs/` dir.
- SDK: `pip install -e sdk`; `cc-research --help | whoami | login`. A run needs a credential; with none it fails gracefully telling you to run `cc-research login`.
