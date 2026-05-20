# cc-research

**Multi-agent deep research on Claude models, with two front-ends that share one source of truth — packaged as its own self-hosted plugin marketplace.**

A research loop — *orchestrator → parallel researcher subagents → triangulate → synthesize → cite → report* — built on **Claude models only** and **only built-in tools** (`WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob`, `Write`, `Task`). No external research APIs, no MCP servers. Every run persists cited, per-strand evidence to `runs/<timestamp>/`, so it survives context compaction and is resumable. **Runs are uncapped by default** — set `--budget` only if you want a hard cost cap.

## Two front-ends

| | Front-end 1 — Plugin (interactive) | Front-end 2 — SDK (headless) |
|---|---|---|
| **How you run it** | `/research <query>` in Claude Code | `cc-research "<query>"` in a shell |
| **Best for** | exploring interactively in your editor/TUI | automation, CI, scripts, batch runs |
| **Billing meter** | Claude **chat subscription** | **Agent SDK credit** (OAuth) or **Console** (API key) |
| **Progress** | orchestrator narrates phases in the TUI | phases/cost printed to stdout |

Both run the **same** agents and the **same** method, loaded from `plugin/` — no duplicated logic.

```
        ┌──────────────── shared core (plugin/) ────────────────┐
        │ agents/{researcher, local-researcher, synthesizer}.md  │
        │ skills/research-method/SKILL.md   commands/research.md  │
        └───────────────┬───────────────────────────┬───────────┘
                        │                           │
   ┌────────────────────▼─────────────┐  ┌───────────▼───────────────────────┐
   │ Plugin: /cc-research:research      │  │ SDK: cc-research "<query>"          │
   │ + bare /research (synced)          │  │ loads agents via the SDK `agents`   │
   │ + Stop-hook citation audit         │  │ option; injects SKILL as prompt     │
   └────────────────────────────────────┘  └─────────────────────────────────────┘
```

## Install via the self-hosted marketplace (Path 1)

This repo **is** its own single-plugin marketplace (`.claude-plugin/marketplace.json` at the root), published at **`github.com/richer-richard/cc-research`**. Install it from inside Claude Code:

```
/plugin marketplace add richer-richard/cc-research      # 1. add the catalog
/plugin install cc-research@cc-research                 # 2. install the plugin (or use the /plugin browser)
/cc-research:research <your question>                   # 3. run it
```

The plugin's `source` is the relative path `./plugin`, which resolves because the marketplace is added via Git (GitHub clones the whole repo). If you fork it, swap `richer-richard` for your own GitHub owner in the `add` command.

### Publish & update (maintainer)
1. Push this repo to `https://github.com/richer-richard/cc-research`.
2. Ship updates by bumping the version in **all three** places — `plugin/.claude-plugin/plugin.json`, the `cc-research` entry in `.claude-plugin/marketplace.json`, and a new `CHANGELOG.md` entry — then `git push`.
3. Users refresh with `/plugin marketplace update` and `/plugin` to upgrade.

### Test locally before publishing
```
claude --plugin-dir ./plugin                       # load the plugin for one session
# or exercise the marketplace path end-to-end:
claude plugin marketplace add "$(pwd)"             # add this repo as a local marketplace
claude plugin install cc-research@cc-research
# cleanup: claude plugin uninstall cc-research -y && claude plugin marketplace remove cc-research
```

## Quickstart — Plugin
After enabling the plugin (above), optionally expose the bare `/research` alias in every session:
```bash
./scripts/sync.sh        # symlinks ~/.claude/commands/research.md -> plugin/commands/research.md
```
Then in Claude Code:
```
/research What are the tradeoffs of RAG vs long-context for enterprise search?
/research plan Compare managed vector databases for on-prem use
/research resume 2026-05-20T14-03-10Z
```
The bare `/research` alias also requires the plugin to be enabled (it supplies the agents + skill).

## Quickstart — SDK
Install the `cc-research` CLI onto your PATH (Python ≥ 3.10):
```bash
pipx install ./sdk                 # recommended: isolated install, puts `cc-research` on your PATH
# or  pipx install "git+https://github.com/richer-richard/cc-research.git#subdirectory=sdk"   # straight from GitHub, no clone
# or  pip install ./sdk            # into the current environment
# or  pip install -e sdk           # editable, for development
cc-research login                  # default: Sign in with Claude (OAuth subscription)
cc-research "How does speculative decoding affect LLM latency?"
cc-research plan "Survey of agentic eval benchmarks"
cc-research resume 2026-05-20T14-03-10Z
cc-research whoami                 # active credential + billing meter
```
With no credential configured, a run fails gracefully telling you to run `cc-research login` (it never crashes). See [`sdk/README.md`](sdk/README.md).

## Command dispatch (both front-ends)
The **first token** selects the mode. `plan` and `resume` are reserved **only** as the exact first token followed by a space — `cc-research "how teams plan sprints"` is a normal query. No colon/subdirectory subcommands (those are a known-broken Claude Code feature); dispatch is first-argument inside one file.

## Parallel dispatch (aim wide)
The number of researchers is **derived from the plan, not fixed**: the orchestrator decomposes the query into the largest reasonable set of **independent** strands and dispatches **one researcher per strand in a single batched set of `Task` calls**, up to the per-wave ceiling, then a second wave for the rest. Each researcher owns one strand and writes only its own files. See `plugin/skills/research-method/SKILL.md`.

## Budgets (no default cap)
**Runs are uncapped by default** — deeper, longer searches can spend what they need. `--budget <usd>` sets an optional hard cap. Structural rails (overridable): `--max-turns` 60, ≤5 web researchers/wave, ≤2 waves (`--max-waves`), ≤8 tool calls/researcher, ≤3 local researchers.

## Three billing meters (distinct)
- **Interactive plugin** → your Claude **chat subscription**.
- **SDK via OAuth** → the plan's monthly **Agent SDK credit** (separate from chat limits; the SDK default).
- **SDK via API key** → **Console** per-token billing.

## Evidence on disk — `runs/<timestamp>/`
Per-strand files (one pair per researcher, never shared → no write races); no canonical merged files:
`meta.json` · `plan.md` · `sources-<strand>.jsonl` · `claims-<strand>.jsonl` · `report.md` (inline `[#<id>]` citations + `## Sources`). The plugin's **Stop hook** blocks completion if `report.md` is missing or any `[#<id>]` citation lacks a backing source id in the `sources-*.jsonl` files.

## Internals
The research method (loop phases, parallel dispatch, source-quality rubric, on-disk schema) lives in the skill at [`plugin/skills/research-method/SKILL.md`](plugin/skills/research-method/SKILL.md); the agent roster with pinned model tiers is in [`plugin/agents/`](plugin/agents); the SDK wiring (auth, credential resolution, runner) is in [`sdk/cc_research/`](sdk/cc_research).

## License
[MIT](LICENSE) © 2026 Richard Huang.
