# cc-research

cc-research runs deep, multi-agent research on Claude models. An orchestrator breaks your question into independent strands, sends a researcher to work on each strand in parallel, cross-checks what they find, and then writes a single report with citations. It comes in two forms that share the same agents and the same method: an interactive Claude Code plugin, and a command-line tool built on the Claude Agent SDK. A separate, independent Codex CLI plugin (in [`plugin-codex/`](plugin-codex)) ports the same method to OpenAI's Codex; it keeps its own copy of everything rather than sharing code, and is described below.

It uses Claude models only, and only the built-in tools (WebSearch, WebFetch, Read, Grep, Glob, Write, and Task). There are no external research APIs and no MCP servers. Every run saves its evidence to disk under `runs/<timestamp>/`, so a run survives a restart and can be resumed later. By default a run has no spending cap, which lets a longer, deeper search take the time it needs.

## The two front-ends

The plugin is the better choice when you want to explore interactively inside Claude Code, and it draws on your Claude chat subscription. The command-line tool is the better choice for automation, scripts, and batch runs, and it draws on either your monthly Agent SDK credit (the default, through subscription sign-in) or the Console (if you choose to use an API key). Both run the same loop and load the same agents and skill from the `plugin/` directory, so nothing is duplicated between them.

## Install the plugin

This repository is its own single-plugin marketplace, with the catalog at `.claude-plugin/marketplace.json`. From inside Claude Code:

```
/plugin marketplace add richer-richard/cc-research
/plugin install cc-research@cc-research
/cc-research:research <your question>
```

If you would also like the shorter `/research` alias available in every session, run `./scripts/sync.sh` once. It links `~/.claude/commands/research.md` to the plugin's command file. That alias still needs the plugin enabled, because the plugin is what provides the agents and the skill.

## Install the command-line tool

This puts a `cc-research` command on your PATH. It needs Python 3.10 or newer. The install bundles the shared agents and research method into the package, so the command is self-contained and runs from any directory.

```bash
pipx install "git+https://github.com/richer-richard/cc-research.git#subdirectory=sdk"
# or, from a local clone:           pipx install ./sdk
# or, into the current environment: pip install ./sdk
```

Then sign in and run a query:

```bash
cc-research login        # default is Sign in with Claude, using your subscription
cc-research "How does speculative decoding affect LLM latency?"
cc-research plan "Survey of agentic eval benchmarks"
cc-research resume 2026-05-20T14-03-10Z
cc-research whoami       # shows the active credential and which meter it bills
```

If no credential is set up, a run stops politely and asks you to run `cc-research login` rather than crashing. There is more detail in [`sdk/README.md`](sdk/README.md).

## Using it in Codex (independent sibling plugin)

There is also a Codex CLI version of cc-research, in [`plugin-codex/`](plugin-codex). It runs the same loop — break the question into strands, fan out parallel researchers, triangulate, synthesize, cite — and writes the same evidence files and the same `[#id]`-cited report. It is an independent port: it keeps its own copy of the method and agents instead of sharing code with the Claude plugin, and the two are kept in sync by hand.

Install it from this repo's Codex marketplace, then enable hooks so the citation audit runs:

```
codex plugin marketplace add richer-richard/cc-research
codex plugin add cc-research-codex
```

```toml
# in ~/.codex/config.toml (and trust the directory)
[features]
hooks = true
plugin_hooks = true
```

On Codex builds without the `codex plugin add` subcommand (for example codex-cli 0.128.0, which exposes only `codex plugin marketplace`), register the marketplace as above and then install or enable `cc-research-codex` from the `codex /plugins` browser, where Space toggles it on.

Invoke it with `$research <your question>`, or just describe a research task and let Codex pick the skill. A few Codex-specific notes:

- **Multi-agent fan-out is native.** Codex spawns one researcher per strand in parallel, governed by `agents.max_threads` (default 6). There is no `Task` tool as in Claude Code, so the orchestrator skill requests the parallel fan-out in plain language, and the researcher/synthesizer roles live inside the skill because a Codex plugin cannot bundle subagents. Optional typed roles ship in `.codex/agents/` for per-role sandboxing.
- **Two audit layers.** A bundled `Stop` hook checks the report's citations; on a problem it exits with a reason and Codex continues to fix it. The skill also self-audits in-band, so the check still happens when `plugin_hooks` is off or the directory is not trusted.
- **Hooks and Windows.** Hooks run on macOS, Linux, and Windows. (A separate known Codex bug makes `PreToolUse`/`PostToolUse` hooks skip very large file edits; it does not affect this plugin's `Stop` hook.)
- **Web freshness.** Codex's `web_search` is cached by default; run with `--search` (or set `web_search = "live"`) for the freshest results on recency- and security-sensitive questions.

See [`AGENTS.md`](AGENTS.md) for the contributor's view of the two-plugin layout.

## How a query is dispatched

The first word of your input selects the mode. The words `plan` and `resume` are treated as keywords only when one of them is the very first word followed by a space, so an ordinary question such as "how teams plan sprints" still runs a full search. There are no namespaced or subdirectory subcommands.

## How the research fans out

The number of researchers is decided by the plan rather than fixed ahead of time. The orchestrator splits your question into the largest sensible set of independent strands and sends one researcher per strand, all at once, up to five web researchers in a wave. If important gaps remain, it runs a second wave to fill them. Each researcher works on a single strand and writes only its own evidence files, which is what makes running many of them at the same time safe. For production-readiness questions, such as "should I adopt or build on X," the orchestrator also runs a targeted security pass, checking each main entity for advisories, CVEs, or breaking incidents in the last year, and records any finding as a cited source. The full method is written out in [`plugin/skills/research-method/SKILL.md`](plugin/skills/research-method/SKILL.md).

## Citation styles and live progress

The report body always marks citations inline as `[#id]`, but you can choose how the reference section at the end is formatted: `inline` (the default, a Sources list with a quality-tier note on each entry), `mla` (Works Cited), `apa` (References), or `chicago` (Bibliography, author-date). In the plugin the orchestrator asks once near the start of a run and remembers your choice; on the command line you pass `--citation-style inline|mla|apa|chicago`. The choice is saved in `meta.json`, so a resumed run keeps the same style. To support the author-based styles, each source now also records its author and, when relevant, its container or site name.

As a run proceeds, the orchestrator keeps a live task list — using your session's task tools (`TaskCreate`/`TaskUpdate` in team-enabled sessions, or `TodoWrite` in a standard single-agent session, which is what the command-line tool uses) — with one item per phase and one per research strand, flipping each to in-progress and then done as the work lands. The prose status lines are still there; the task list just makes the shape of a long run easier to follow at a glance.

## Cost and limits

A run has no dollar cap by default, so a deeper search can spend what it needs. You can set an optional hard cap with `--budget`. A few structural limits keep a run bounded and can all be overridden: 60 turns (`--max-turns`), at most five web researchers per wave, at most two waves (`--max-waves`), at most eight tool calls per researcher, and at most three local researchers.

## How you are billed

There are three separate meters. The interactive plugin draws on your Claude chat subscription. The command-line tool, when signed in over OAuth, draws on your plan's monthly Agent SDK credit, which is kept separate from the chat limits. The command-line tool with an API key bills per token through the Console.

## What a run leaves on disk

Each run writes a folder under `runs/<timestamp>/` containing run metadata in `meta.json`, the plan in `plan.md`, one sources file and one claims file per strand (`sources-<strand>.jsonl` and `claims-<strand>.jsonl`), and the final `report.md`. The report cites sources inline as `[#id]` and lists them in a reference section whose heading depends on the citation style (Sources, Works Cited, References, or Bibliography). When a version, release channel, or download figure is confirmed by a live fetch, the source row stores the exact value and its date in an optional `verified` field, so those numbers are reproducible. In the plugin, a Stop hook checks the report when the turn ends and blocks it if the report is missing or if any citation has no matching source.

## Where to look in the code

The research method, meaning the loop, how researchers fan out, the source-quality rubric, and the on-disk format, lives in the skill at [`plugin/skills/research-method/SKILL.md`](plugin/skills/research-method/SKILL.md). The agents and their pinned model tiers are in [`plugin/agents/`](plugin/agents). The command-line wiring for auth, credential resolution, and the runner is in [`sdk/cc_research/`](sdk/cc_research).

## License

Released under the [MIT License](LICENSE), copyright 2026 Richard Huang.
