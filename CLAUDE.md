# cc-research

Multi-agent deep-research tool for Claude Code with **two front-ends sharing one source of truth**, packaged as its **own self-hosted single-plugin marketplace**. A research loop — orchestrator → parallel researcher subagents → triangulate → synthesize → cite → report — runs on **Claude models only**, using **only built-in tools** (`WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob`, `Write`, `Task`). No external research APIs, no MCP servers. Orchestration logic is Python.

> **Standing rule:** Always create a task list / todo list when executing any multi-step task in this project, and keep it updated as steps complete. (Use the harness task list, or `~/.flow` / `flowctl` if a `.flow` is present in the repo.)

## Architecture & shared core (no duplicated logic)

The single source of truth lives **inside `plugin/`** and is consumed by both front-ends:

| Shared artifact | Path | Used by |
|---|---|---|
| Agent definitions | `plugin/agents/*.md` | plugin natively; SDK via `coreloader.load_agents()` → SDK `agents` option |
| Research method (the loop) | `plugin/skills/research-method/SKILL.md` | plugin invokes it as a skill; SDK injects its text into the orchestrator system prompt |
| The command | `plugin/commands/research.md` | plugin (`/cc-research:research`); symlinked to `~/.claude/commands/research.md` for bare `/research` |

- Top-level `agents/` and `skills/` are **symlinks** into `plugin/` (spec-compat / navigation only; nothing loads them). The shared core must live inside `plugin/` because Claude Code skips symlinks resolving outside a plugin's root.
- `scripts/sync.sh` installs the bare `/research` command (symlink default, `--copy` fallback). The bare alias still **requires the plugin to be enabled** — that's what supplies the shared agents + skill.

```
cc-research/
├── .claude-plugin/marketplace.json   # SELF-HOSTED MARKETPLACE (repo root) — lists the cc-research plugin
├── CHANGELOG.md                      # version history; must agree with the two version fields
├── plugin/
│   ├── .claude-plugin/plugin.json    # PLUGIN manifest (name: cc-research, version 1.0.0). ONLY the manifest lives here.
│   ├── commands/research.md          # single command, first-argument dispatch
│   ├── agents/{researcher,local-researcher,synthesizer}.md
│   ├── skills/research-method/SKILL.md
│   ├── hooks/hooks.json              # Stop hook -> ${CLAUDE_PLUGIN_ROOT}/scripts/audit.py
│   └── scripts/audit.py              # citation/report verifier (stdlib only)
├── agents -> plugin/agents           # symlink   skills -> plugin/skills  # symlink
├── sdk/  cc_research/{cli,runner,coreloader,auth,runs}.py  pyproject.toml  README.md
├── scripts/sync.sh
└── runs/<timestamp>/                 # per-run evidence (gitignored)
```

**Two manifests, do not confuse them:** `.claude-plugin/marketplace.json` at the **repo root** is the marketplace catalog; `plugin/.claude-plugin/plugin.json` is the plugin manifest. Only the plugin manifest lives inside `plugin/.claude-plugin/`; all other plugin dirs (commands, agents, skills, hooks, scripts) are at the plugin **root**. Internal references use `${CLAUDE_PLUGIN_ROOT}` — never hardcode absolute paths/usernames, or the plugin breaks after marketplace install on another machine.

## Agent roster (pinned model tiers)

| Agent | Model | Tools | Role |
|---|---|---|---|
| orchestrator | session model (SDK default **sonnet**, `--model` to override) | Task, WebSearch, WebFetch, Read, Grep, Glob, Write, TodoWrite | plans strands, dispatches researchers in parallel, triangulates, narrates; writes local strands' files on behalf of local-researchers |
| `researcher` | **sonnet** | Read, Grep, Glob, WebSearch, WebFetch, Write | ONE web strand → atomic claims + scored sources → writes its **own** `sources-<strand>.jsonl` + `claims-<strand>.jsonl` |
| `local-researcher` | **haiku** | Read, Grep, Glob | ONE local-file strand; read-only on disk, returns rows as text for the orchestrator to persist to that strand's files |
| `synthesizer` | **opus** | Read, Write | reads ALL per-strand files, writes `report.md` citing source ids as `[#<id>]` |

## Parallel Dispatch (the core scaling rule; full text in SKILL.md)
The researcher count is **derived from the plan, not fixed**. Decompose the query into the largest reasonable set of **independent** strands and dispatch **one researcher per strand in a single batched set of `Task` calls** so they run concurrently. **Aim wide** — a rich query yields many researchers, up to the per-wave ceiling; push the rest to a second wave. **Independence test:** a strand is independent if it can be investigated without another strand's findings; coupled work is merged into one researcher or sequenced across waves, never split across parallel agents. **Per-researcher contract:** exactly one strand; a fully self-contained prompt (subagents don't inherit session history); writes ONLY its own two files; a fixed prose return; and a self-check that its files are written and every claim has a source.

## Research loop phases (defined in `SKILL.md`)
1. **Scope** — restate, success criteria; create run dir + `meta.json` + `plan.md`. ("Scoping: …")
2. **Plan** — decompose into independent strands with slugs + per-strand budgets. ("Planning N strands")
3. **Retrieve** — dispatch ≤5 web `researcher`s (+ ≤3 `local-researcher`s) in one batched set of `Task` calls. ("Dispatching N researchers in parallel")
4. **Triangulate / gap-check** — read per-strand files; require ≥2 independent good-tier sources for key claims; list gaps. ("Wave 1 done, M gaps")
5. **Optional wave 2** — targeted researchers for gaps (≤2 waves). ("…starting wave 2")
6. **Synthesize** — `synthesizer` reads all per-strand files, writes `report.md`.
7. **Cite** — every `[#<id>]` must resolve to a source id in `sources-*.jsonl` (Stop hook enforces this).
8. **Package** — mark `meta.json` complete. ("Report written to runs/<id>/report.md")

Full-loop mode **must narrate every phase in prose** — narration is the primary TUI progress signal.

### Source-quality rubric
A (0.90–1.00) primary/official · B (0.70–0.85) established orgs/reputable journalism · C (0.40–0.65) secondary/blogs/marketing · D (0.10–0.35) anonymous/undated · `local` (~0.6) on-disk files. Prefer A/B; a key claim on a single C/D source is low-confidence and must be flagged.

## On-disk evidence schema — `runs/<run_id>/`
`run_id` = UTC timestamp slug, e.g. `2026-05-20T14-03-10Z`. **Per-strand files (one pair per researcher) prevent write races; there are no canonical merged files.**
- `meta.json` — run metadata (not evidence): `{run_id, query, mode, expect_report, created_at, budget_usd|null, max_turns, max_waves, status}`. Drives resume and the Stop-hook audit.
- `plan.md` — scope, success criteria, the independent strand list (slugs), per-strand budgets.
- `sources-<strand>.jsonl` — that strand's sources: `{id:"<strand>-s1", url, title, publisher, date, quality_tier, quality_score, accessed_at, note}`. The `id` is globally unique via the strand-slug prefix.
- `claims-<strand>.jsonl` — that strand's claims: `{id:"<strand>-c1", strand, text, source_ids, confidence, stance}`.
- `report.md` — final report; inline citations `[#<source-id>]` resolving to ids in `sources-*.jsonl`, plus a `## Sources` section.

The synthesizer reads from the per-strand files, not from in-context state. The Stop hook (`audit.py`) blocks completion if `report.md` is missing, has no citations, or cites an id absent from every `sources-*.jsonl`.

## The `/research` command (single command, first-argument dispatch)
- `/research <query>` — full loop · `/research plan <query>` — plan only · `/research resume <run-id>` — resume.
- **Reserved-word rule:** `plan` / `resume` are special **only** as the exact first token followed by a space; anything else is a full-loop query. No colon/subdirectory subcommands (subdirectory-namespaced commands are known-broken); dispatch is first-argument inside one file. Forms: `/cc-research:research` (plugin) and bare `/research` (synced).
- **SDK equivalents:** `cc-research "<query>"`, `cc-research plan "<query>"`, `cc-research resume <run-id>`, plus `login` / `whoami` / `logout`.

## Auth / login (OAuth subscription is the default)
`cc-research login`: (1) **Sign in with Claude (default)** → `claude setup-token` browser OAuth → stored subscription token; reuses an existing Claude Code login if detected. (2) **Paste an API key (fallback)** → validated with one free `GET /v1/models` call before saving. Stored in the OS keyring if available, else a `0600` file at `~/.config/cc-research/credentials.json`; never in the repo or logs.

**Credential resolution order:** `--api-key` → stored OAuth → stored API key → `CLAUDE_CODE_OAUTH_TOKEN` env → `ANTHROPIC_API_KEY` env → existing Claude Code login → else error ("run `cc-research login`"). On any OAuth/subscription path we **scrub `ANTHROPIC_API_KEY`/`ANTHROPIC_AUTH_TOKEN` from the subprocess env**, because in Claude Code's own precedence the API key outranks the OAuth token and would silently bill the wrong meter.

## Three billing meters (keep distinct)
- **Interactive plugin** → Claude **chat subscription**.
- **SDK via OAuth** → monthly **Agent SDK credit** (separate from chat limits; the SDK default).
- **SDK via API key** → **Console** per-token billing.

## Budget controls (no default dollar cap)
- **There is no default dollar cap** — runs are uncapped so a deeper search can run as long as it needs. `--budget <usd>` sets an optional hard cap (enforced natively via the SDK `max_budget_usd`).
- Structural rails (overridable): `max_turns` **60** (`--max-turns`), ≤ **5** web researchers/wave, ≤ **2** waves (`--max-waves`), ≤ **8** tool calls/researcher, ≤ **3** local researchers. "Aim wide" operates within these rails.

## Self-hosted marketplace (Path 1 publishing)
- `.claude-plugin/marketplace.json` (repo root) is the catalog: `name`, `owner.name`, and one `plugins[]` entry for `cc-research` whose `source` is the relative path **`./plugin`** (resolves from the repo root when added via Git). `<owner>` is a `YOUR_GITHUB_USERNAME` placeholder to fill in.
- **Versioning:** `plugin.json` `version`, the marketplace entry `version`, and the latest `CHANGELOG.md` entry must agree (currently **1.0.0**). To ship updates: bump all three, push; users run `/plugin marketplace update`.
- **Install flow:** push to GitHub → users `\/plugin marketplace add <owner>/cc-research` → install `cc-research@cc-research` via the `/plugin` browser. **Local testing:** `claude --plugin-dir ./plugin`, or `claude plugin marketplace add <abs-path>` then install.

## Verification / dev
- `claude plugin validate .` (marketplace) and `claude plugin validate ./plugin` (plugin).
- Bare command: `scripts/sync.sh` then check `~/.claude/commands/research.md`.
- Audit: pipe a Stop payload to `plugin/scripts/audit.py` against a fabricated `runs/` dir with `sources-<strand>.jsonl` + a `[#id]`-citing `report.md`.
- SDK: `pip install -e sdk`; `cc-research --help | whoami | login`. A run needs a credential; with none it fails gracefully telling you to run `cc-research login`.
