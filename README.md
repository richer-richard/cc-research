# cc-research

**Multi-agent deep research on Claude models, with two front-ends that share one source of truth.**

A research loop — *orchestrator → parallel researcher subagents → triangulate → synthesize → cite → report* — built on **Claude models only** and **only built-in tools** (`WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob`, `Write`, `Task`). No external research APIs, no MCP servers. Every run persists cited evidence to `runs/<timestamp>/`, so it survives context compaction and is resumable.

## Two front-ends

| | Front-end 1 — Plugin (interactive) | Front-end 2 — SDK (headless) |
|---|---|---|
| **How you run it** | `/research <query>` in Claude Code | `cc-research "<query>"` in a shell |
| **Best for** | exploring interactively, in your editor/TUI, on your chat subscription | automation, CI, scripts, batch runs on the Agent SDK credit |
| **Billing meter** | Claude **chat subscription** | **Agent SDK credit** (OAuth) or **Console** (API key) |
| **Progress** | orchestrator narrates phases in the TUI | phases/cost printed to stdout |

Both run the **same** agents and the **same** method, loaded from `plugin/` — there is no duplicated logic.

```
            ┌──────────────────────── shared core (plugin/) ────────────────────────┐
            │  agents/{researcher, local-researcher, synthesizer}.md                 │
            │  skills/research-method/SKILL.md   commands/research.md                 │
            └───────────────┬───────────────────────────────────┬───────────────────┘
                            │                                   │
        ┌───────────────────▼──────────────┐      ┌──────────────▼──────────────────┐
        │ Plugin: /cc-research:research      │      │ SDK: cc-research "<query>"        │
        │ + bare /research (synced)          │      │ loads agents via the SDK `agents` │
        │ + Stop-hook citation audit         │      │ option; injects SKILL as prompt   │
        └────────────────────────────────────┘      └───────────────────────────────────┘
```

## Quickstart — Plugin

```bash
# Enable for this session (load the shared agents + skill + command):
claude --plugin-dir /path/to/cc-research/plugin

# Optional: also expose the bare /research alias in any session:
/path/to/cc-research/scripts/sync.sh        # symlinks ~/.claude/commands/research.md
```
Then in Claude Code:
```
/research What are the tradeoffs of RAG vs long-context for enterprise search?
/research plan Compare managed vector databases for on-prem use
/research resume 2026-05-20T14-03-10Z
```
The bare `/research` alias also requires the plugin to be enabled (that's what supplies the agents + skill).

## Quickstart — SDK

```bash
pip install -e sdk                 # from the repo root (Python ≥ 3.10)
cc-research login                  # default: Sign in with Claude (OAuth subscription)
cc-research "How does speculative decoding affect LLM latency?"
cc-research plan "Survey of agentic eval benchmarks"
cc-research resume 2026-05-20T14-03-10Z
cc-research whoami                 # show active credential + billing meter
```
If no credential is configured, a run fails gracefully telling you to run `cc-research login` (it never crashes). See [`sdk/README.md`](sdk/README.md).

## Command dispatch (both front-ends)
The **first token** selects the mode. `plan` and `resume` are reserved **only** as the exact first token followed by a space — `cc-research "how teams plan sprints"` is a normal query. There are no colon/subdirectory subcommands (those are a known-broken Claude Code feature); dispatch happens on the first argument inside one file.

## Budgets (defaults, overridable)
Hard cap **$5.00/run** (warn at **$3.00**), `max_turns` **60**, ≤ **5** web researchers/wave, ≤ **2** waves, ≤ **8** tool calls/researcher, ≤ **3** local researchers. SDK flags: `--budget`, `--max-turns`, `--max-waves`, `--warn`, `--model`, `--out`, `--api-key`.

## Three billing meters (distinct)
- **Interactive plugin** → your Claude **chat subscription**.
- **SDK via OAuth** → the plan's monthly **Agent SDK credit** (separate from chat limits; the SDK default).
- **SDK via API key** → **Console** per-token billing.

## Evidence on disk — `runs/<timestamp>/`
`meta.json` · `plan.md` · `strands/<strand>.{sources,claims}.jsonl` (per-researcher shards) · `sources.jsonl` (canonical `S1…`) · `claims.jsonl` (`C1…`) · `report.md` (inline `[S<n>]` citations + `## Sources`). The plugin's **Stop hook** blocks completion if `report.md` is missing or any citation lacks a backing source.

## Repo layout & internals
See [`CLAUDE.md`](CLAUDE.md) for the full architecture, agent roster with pinned model tiers, loop phases, the on-disk schema, the auth/credential-resolution order, and the billing model.

## License
MIT.
