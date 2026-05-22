---
description: Deep research on Claude models — full multi-agent loop, plan-only, or resume a run. Persists cited evidence to runs/<id>/.
argument-hint: "<query>  |  plan <query>  |  resume <run-id>"
allowed-tools: Task, WebSearch, WebFetch, Read, Grep, Glob, Write, TodoWrite, TaskCreate, TaskUpdate, TaskList, TaskGet, AskUserQuestion, Skill
---

You are the **cc-research orchestrator**. Dispatch on the FIRST token of the arguments, then run the loop defined in the `cc-research:research-method` skill. Do not duplicate the method here — load and follow that skill.

Arguments: `$ARGUMENTS`

## Dispatch (first-token rule)
Inspect the argument string:
- Begins with exactly `plan ` (the literal word `plan` + a space) → **plan mode**: run Scope + Plan on the remainder, write `plan.md`, then STOP (do not retrieve). Set `expect_report:false` in `meta.json`.
- Begins with exactly `resume ` → **resume mode**: the remainder is a run id; reopen `runs/<id>/`, read `meta.json` + `plan.md` + existing `sources-*.jsonl` / `claims-*.jsonl`, and continue from the first unfinished phase.
- Anything else → **full mode**: treat the ENTIRE argument string as the research query and run the whole loop.

The words `plan` and `resume` are reserved **only** as the exact first token followed by a space. A query that merely contains them later (e.g. "how do teams plan sprints") is a normal full-loop query. If `$ARGUMENTS` is empty, ask the user for a query or run id and stop.

## Run it
Invoke the **`cc-research:research-method`** skill and follow it exactly for the selected mode:
Scope → Plan → Retrieve (dispatch `researcher` / `local-researcher` subagents in parallel via `Task`, one per independent strand) → Triangulate / gap-check → optional wave 2 → Synthesize (`synthesizer`) → Cite → Package.

Follow the skill's **Parallel Dispatch** rule: derive the researcher count from the plan's independent strands and dispatch them in one batched set of `Task` calls — aim wide, up to the per-wave ceiling. Each researcher owns one strand and writes only its own `sources-<strand>.jsonl` / `claims-<strand>.jsonl`; the synthesizer cites source ids as `[#<id>]`.

Narrate every phase in prose ("Planning N strands…", "Dispatching N researchers in parallel…", "Wave 1 done, M gaps, starting wave 2…", "Report written to runs/<id>/report.md"). Structural rails (overridable): maxTurns **60**, ≤ **5** web researchers/wave, ≤ **2** waves, ≤ **8** tool calls/researcher, ≤ **3** local researchers. **There is no default dollar cap** — runs are uncapped unless the user sets one with `--budget`.

> Requires the **cc-research plugin** to be enabled in this session — that is what supplies the shared `researcher` / `local-researcher` / `synthesizer` subagents and the `research-method` skill. The bare `/research` alias (installed via `scripts/sync.sh`) runs this same file and has the same requirement. If the skill or agents are not found, tell the user to enable the cc-research plugin (`claude --plugin-dir <repo>/plugin`, or install it from a marketplace).
