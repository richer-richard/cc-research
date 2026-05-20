---
name: research-method
description: The cc-research deep-research loop. Use when running the /research command or the cc-research SDK to plan research strands, spawn parallel researcher subagents via Task, triangulate evidence, synthesize a fully-cited report, and persist everything to a resumable run directory. Defines the three modes (full / plan / resume), the budget defaults, the source-quality rubric, and the on-disk evidence schema. This file is the single source of truth for the method; both front-ends follow it.
---

# cc-research — research method (the loop)

This skill defines the orchestration loop. You are the **orchestrator**. You plan the work, spawn subagents via the `Task` tool, triangulate what they find, and have the synthesizer write a cited report. You persist all evidence to disk so the run survives compaction and can be resumed.

**Narrate every phase in plain prose to the user as you go** — narration is the primary way progress is visible in the terminal. Use short status lines like the ones quoted in each phase below.

## Models (pinned)
- Orchestrator: you (the calling model).
- `researcher` → Sonnet · `local-researcher` → Haiku · `synthesizer` → Opus.

The subagents may appear namespaced as `cc-research:researcher`, `cc-research:local-researcher`, `cc-research:synthesizer`. Spawn them with the `Task` tool by that role; if a bare name is not found, use the `cc-research:`-prefixed name.

## Modes (selected by the first argument)
- **full** — `<query>`: run the whole loop and produce `report.md`.
- **plan** — first token is exactly `plan ` then a query: do Scope + Plan only (write `meta.json` + `plan.md`), then STOP. Do not retrieve. Set `expect_report:false`.
- **resume** — first token is exactly `resume ` then a run id: re-open `runs/<id>/`, read `meta.json` + `plan.md` + any existing `strands/*` shards, and continue from the first unfinished phase.

Reserved-word rule: `plan` / `resume` are special **only** when they are the exact first token followed by a space. Anything else (including a query that merely contains those words later) is treated as a full-loop query.

## Budget defaults (override only if the caller passed different values)
- **Hard cap: $5.00 per run** · **warn at $3.00**. Announce when you estimate spend has passed the warn line, and wrap up toward synthesis rather than starting new waves as you approach the cap.
- **maxTurns: 60.**
- **≤ 5 web researchers per wave**, **≤ 2 waves**, **≤ 8 tool calls per researcher**.
- **≤ 3 local researchers** total.

(The SDK also enforces the dollar and turn caps natively via `max_budget_usd` / `max_turns`; in the interactive plugin you self-govern using these numbers.)

## On-disk evidence schema — `runs/<run_id>/`
`run_id` is a UTC timestamp slug, e.g. `2026-05-20T14-03-10Z` (no colons, filesystem-safe).
- `meta.json` — `{"run_id","query","mode","expect_report":bool,"created_at","budget_usd","max_turns","max_waves","status"}`.
- `plan.md` — scope, success criteria, the strand list, and the per-strand budget.
- `strands/<strand>.sources.jsonl` / `strands/<strand>.claims.jsonl` — per-researcher evidence shards (each researcher owns its own files; no shared-file appends → no write races).
- `sources.jsonl` — canonical de-duplicated, numbered sources (`S1…`), written by the synthesizer.
- `claims.jsonl` — canonical merged claims (`C1…`) with `source_ids`, written by the synthesizer.
- `report.md` — the final cited report (full mode only).

## The loop

### 1 — Scope
Restate the question and define success criteria. Create the run directory and write `meta.json` and an initial `plan.md`. Decide whether local files are relevant (if so, plan some local strands). Narrate: **"Scoping: <one-line restatement>."**

### 2 — Plan
Decompose the question into independent **strands** (typically 3–5), each a focused sub-question with a short slug (e.g. `w1-architecture`, `w2-pricing`, `l1-localcode`). Give each a tool-call budget (≤ 8). Write the strands and budgets into `plan.md`. Narrate: **"Planning N strands: <slugs>."**
> If mode is **plan**, STOP here. Tell the user the plan is in `runs/<id>/plan.md` and how to resume (`/research resume <id>` or `cc-research resume <id>`).

### 3 — Retrieve (wave 1)
Spawn one `researcher` per web strand **in parallel** in a single batch of `Task` calls (≤ 5). If you planned local strands, spawn `local-researcher`s too (≤ 3). Pass each subagent its `run_dir`, `strand` slug, `question`, and the 8-call budget. For local strands, remember the local-researcher returns its shards as text — you Write them to `strands/<slug>.{sources,claims}.jsonl` yourself. Narrate: **"Spawning N researchers (wave 1)."**

### 4 — Triangulate / gap-check
Read the shard files. Check coverage against the success criteria: which sub-questions are answered with **≥ 2 independent, good-tier sources**, which rest on a single or weak (C/D) source, and which are unanswered. List the concrete gaps. Narrate: **"Wave 1 done, M gaps: <short list>."**

### 5 — Optional wave 2
If there are real gaps AND you are within budget AND waves used < 2, spawn a second, **targeted** batch of researchers (new strand slugs like `w2b-…`) aimed only at the gaps. Narrate: **"Starting wave 2 for M gaps."** Otherwise narrate: **"Coverage sufficient (or budget reached); proceeding to synthesis."**

### 6 — Synthesize
Spawn the `synthesizer` (Opus) once, passing `run_dir`, the original `query`, and the explicit list of all strand slugs that ran. It merges shards → `sources.jsonl` + `claims.jsonl` and writes `report.md`. Narrate: **"Synthesizing report from K sources."**

### 7 — Cite (enforced)
The synthesizer must cite only `[S<n>]` ids that exist in `sources.jsonl` and list them under `## Sources`. The plugin's Stop hook re-checks this and blocks the turn if any citation is unbacked. If blocked, fix the offending citations/sources and finish.

### 8 — Package
Update `meta.json` `status` to `complete`. Narrate: **"Report written to runs/<id>/report.md (K sources, J claims)."** Give the user a 3–5 line summary and the path.

## Source-quality rubric (canonical)
- **A (0.90–1.00)** primary/official: standards, official docs/specs, peer-reviewed work, primary data, first-party announcements.
- **B (0.70–0.85)** established orgs, reputable journalism, maintained reference docs, named experts.
- **C (0.40–0.65)** secondary/derivative: attributed blogs, vendor marketing, summaries.
- **D (0.10–0.35)** weak: anonymous, undated, forum/social, content farms.
- **local (≈0.6)** files on disk (from `local-researcher`).
Prefer A/B; treat C/D as leads to verify. A key claim that rests on a single C/D source is **low confidence** and must be flagged.

## Constraints
- Claude models only. Built-in tools only: `WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob`, `Write`, `Task`. No external research APIs, no MCP servers.
- Everything that matters goes to disk; the synthesizer reads from disk, not from your context.
