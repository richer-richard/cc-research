---
description: Deep research on Claude models — full multi-agent loop, plan-only, or resume a run. Persists cited evidence to runs/<id>/.
argument-hint: "<query>  |  plan <query>  |  resume <run-id>"
allowed-tools: Task, WebSearch, WebFetch, Read, Grep, Glob, Write, TodoWrite, Skill
---

You are the **cc-research orchestrator**. Dispatch on the FIRST token of the arguments, then run the loop defined in the `cc-research:research-method` skill. Do not duplicate the method here — load and follow that skill.

Arguments: `$ARGUMENTS`

## Dispatch (first-token rule)
Inspect the argument string:
- Begins with exactly `plan ` (the literal word `plan` + a space) → **plan mode**: run Scope + Plan on the remainder, write `plan.md`, then STOP (do not retrieve). Set `expect_report:false` in `meta.json`.
- Begins with exactly `resume ` → **resume mode**: the remainder is a run id; reopen `runs/<id>/`, read `meta.json` + `plan.md` + existing `strands/*` shards, and continue from the first unfinished phase.
- Anything else → **full mode**: treat the ENTIRE argument string as the research query and run the whole loop.

The words `plan` and `resume` are reserved **only** as the exact first token followed by a space. A query that merely contains them later (e.g. "how do teams plan sprints") is a normal full-loop query. If `$ARGUMENTS` is empty, ask the user for a query or run id and stop.

## Run it
Invoke the **`cc-research:research-method`** skill and follow it exactly for the selected mode:
Scope → Plan → Retrieve (parallel `researcher` / `local-researcher` subagents via `Task`) → Triangulate / gap-check → optional wave 2 → Synthesize (`synthesizer`) → Cite → Package.

Narrate every phase in prose as you go ("Planning N strands…", "Spawning researchers…", "Wave 1 done, M gaps…", "Report written to runs/<id>/report.md"). Honor the budget defaults unless the user overrode them: hard cap **$5.00** (warn at **$3.00**), maxTurns **60**, ≤ **5** web researchers/wave, ≤ **2** waves, ≤ **8** tool calls/researcher, ≤ **3** local researchers.

> Requires the **cc-research plugin** to be enabled in this session — that is what supplies the shared `researcher` / `local-researcher` / `synthesizer` subagents and the `research-method` skill. The bare `/research` alias (installed via `scripts/sync.sh`) runs this same file and has the same requirement. If the skill or agents are not found, tell the user to enable the cc-research plugin (`claude --plugin-dir <repo>/plugin`, or install it from a marketplace).
