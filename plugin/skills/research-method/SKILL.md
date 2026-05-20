---
name: research-method
description: The cc-research deep-research loop. Use when running the /research command or the cc-research SDK to plan independent research strands, dispatch many researcher subagents in parallel via Task, triangulate evidence, synthesize a fully-cited report, and persist everything to a resumable run directory. Defines the three modes (full / plan / resume), parallel dispatch, the budget rails, the source-quality rubric, and the on-disk per-strand evidence schema. This file is the single source of truth for the method; both front-ends follow it.
---

# cc-research — research method (the loop)

This skill defines the orchestration loop. You are the **orchestrator**. You plan the work, dispatch subagents via the `Task` tool, triangulate what they find, and have the synthesizer write a cited report. You persist all evidence to disk so the run survives compaction and can be resumed.

**Narrate every phase in plain prose to the user as you go** — narration is the primary way progress is visible in the terminal. Use short status lines like the ones quoted in each phase below.

## Models (pinned)
- Orchestrator: you (the calling model).
- `researcher` → Sonnet · `local-researcher` → Haiku · `synthesizer` → Opus.

Subagents may appear namespaced as `cc-research:researcher`, `cc-research:local-researcher`, `cc-research:synthesizer`. Dispatch them with the `Task` tool by that role; if a bare name is not found, use the `cc-research:`-prefixed name.

## Modes (selected by the first argument)
- **full** — `<query>`: run the whole loop and produce `report.md`.
- **plan** — first token is exactly `plan ` then a query: do Scope + Plan only (write `meta.json` + `plan.md`), then STOP. Do not retrieve. Set `expect_report:false`.
- **resume** — first token is exactly `resume ` then a run id: re-open `runs/<id>/`, read `meta.json` + `plan.md` + any existing `sources-*.jsonl` / `claims-*.jsonl`, and continue from the first unfinished phase.

Reserved-word rule: `plan` / `resume` are special **only** when they are the exact first token followed by a space. Anything else (including a query that merely contains those words later) is treated as a full-loop query.

## Budget rails (overridable; there is no default dollar cap)
- **No dollar cap by default.** Runs are uncapped so a deeper, more prolonged search can spend what it needs. A user may set an optional cap with `--budget <usd>` (SDK) — only then is a hard limit enforced.
- **maxTurns: 60** (overridable with `--max-turns`).
- **≤ 5 web researchers per wave**, **≤ 2 waves** (overridable with `--max-waves`), **≤ 8 tool calls per researcher**.
- **≤ 3 local researchers** total.
- "Aim wide" operates **within** these structural rails: dispatch as many independent strands as the query warrants up to the per-wave ceiling, then use a second wave for the rest.

## On-disk evidence schema — `runs/<run_id>/`
`run_id` is a UTC timestamp slug, e.g. `2026-05-20T14-03-10Z` (no colons, filesystem-safe).
- `meta.json` — run metadata: `{"run_id","query","mode","expect_report":bool,"created_at","budget_usd":null|num,"max_turns","max_waves","status"}`.
- `plan.md` — scope, success criteria, the independent strand list (with slugs), and the per-strand budget.
- `sources-<strand>.jsonl` — one file **per researcher/strand** (never shared). Rows: `{"id":"<strand>-s1","url","title","publisher","date","quality_tier","quality_score","accessed_at","note"}`. The `id` is globally unique because it is prefixed with the strand slug.
- `claims-<strand>.jsonl` — one file per researcher/strand. Rows: `{"id":"<strand>-c1","strand","text","source_ids":[...],"confidence","stance"}`.
- `report.md` — the final cited report (full mode only). Inline citations are `[#<source-id>]` and must resolve to ids in the `sources-*.jsonl` files; ends with a `## Sources` section.

There are **no** canonical merged `sources.jsonl`/`claims.jsonl` files: per-strand files are the evidence, and the synthesizer reads all of them. Per-strand files also prevent write races between parallel researchers (each researcher owns its two files exclusively).

## The loop

### 1 — Scope
Restate the question and define success criteria. Create the run directory and write `meta.json` and an initial `plan.md`. Decide whether local files are relevant (if so, plan some local strands). Narrate: **"Scoping: <one-line restatement>."**

### 2 — Plan
Decompose the question into the largest reasonable set of **independent** strands (see Parallel Dispatch below), each a focused sub-question with a short kebab slug (e.g. `protocol-differences`, `performance-adoption`, `security-risks`). Give each a tool-call budget (≤ 8). Write the strands and budgets into `plan.md`. Narrate: **"Planning N strands: <slugs>."**
> If mode is **plan**, STOP here. Tell the user the plan is in `runs/<id>/plan.md` and how to resume (`/research resume <id>` or `cc-research resume <id>`).

### 3 — Retrieve (wave 1)
Dispatch one `researcher` per independent web strand **in a single batched set of `Task` calls** so they run concurrently (≤ 5 in a wave). If you planned local strands, dispatch `local-researcher`s too (≤ 3). Give each subagent a fully self-contained prompt with its `run_dir`, `strand` slug, `question`, and the 8-call budget. For local strands, the `local-researcher` returns its rows as text — you Write them to `sources-<slug>.jsonl` / `claims-<slug>.jsonl` yourself (Haiku stays read-only on disk). Narrate: **"Dispatching N researchers in parallel (wave 1)."**

### 4 — Triangulate / gap-check
Read the per-strand files. Check coverage against the success criteria: which sub-questions are answered with **≥ 2 independent, good-tier sources**, which rest on a single or weak (C/D) source, and which are unanswered. List the concrete gaps. Narrate: **"Wave 1 done, M gaps: <short list>."**

### 5 — Optional wave 2
If there are real gaps AND waves used < 2 (and any `--budget` allows), dispatch a second, **targeted** batch of researchers (new strand slugs like `<topic>-followup`) aimed only at the gaps. Narrate: **"Wave 1 done, M gaps, starting wave 2."** Otherwise narrate: **"Coverage sufficient; proceeding to synthesis."**

### 6 — Synthesize
Dispatch the `synthesizer` (Opus) once, passing `run_dir`, the original `query`, and the explicit list of all strand slugs that ran. It reads every per-strand file and writes `report.md`, citing source ids verbatim as `[#<id>]`. Narrate: **"Synthesizing report from the strand files."**

### 7 — Cite (enforced)
The synthesizer must cite only `[#<id>]` ids that exist in the `sources-*.jsonl` files and list them under `## Sources`. The plugin's Stop hook re-checks this and blocks the turn if any citation is unbacked. If blocked, fix the offending citations/sources and finish.

### 8 — Package
Update `meta.json` `status` to `complete`. Narrate: **"Report written to runs/<id>/report.md."** Give the user a 3–5 line summary and the path.

## Parallel Dispatch (original to cc-research)

The number of researchers is **not fixed** — derive it from the plan. Decompose the query into the largest reasonable set of **independent** strands, then send **one researcher per strand**, all in a **single batched set of `Task` calls** so they run concurrently. A rich query should yield **many** researchers, not two or three. **Aim wide**: the default instinct to spawn only a couple of agents is wrong for research. Spawn one per genuine facet of the question, up to the per-wave ceiling (5 web + 3 local); push the remainder into a second wave.

**Independence test.** A strand is independent if it can be investigated **without** another strand's findings. If two strands each need the other's output, they are coupled: either merge them into one researcher, or sequence them across waves (wave 1 produces what wave 2 needs). **Never split coupled work across parallel agents** — they would each guess at the other's half and you would get incoherent evidence.

**Batch, don't trickle.** Issue all of a wave's `Task` calls together, in one step — not one at a time. One-at-a-time dispatch serializes what should be concurrent and wastes wall-clock time.

**Per-researcher contract (this is what makes many-at-once safe):**
- **Exactly one strand.** Each researcher owns a single sub-question.
- **Self-contained prompt.** A subagent does **not** inherit the session's history, so paste everything it needs: the strand question, the run_dir, its slug, and its tool-call budget. Do not refer to "the plan above" or prior messages.
- **Writes only its own files.** Each researcher writes `sources-<strand>.jsonl` and `claims-<strand>.jsonl` and touches nothing else. No shared file is ever appended to, so parallel writes can never race.
- **Fixed return format.** The researcher returns a short prose summary; the evidence itself goes to its files, not into the return value.
- **Self-check before returning.** It confirms both files are written and that every claim's `source_ids` resolve to ids in its own sources file.

When you (the orchestrator) write a local strand's files on behalf of a `local-researcher`, follow the same contract: one strand per file pair, ids prefixed with that strand's slug.

## Source-quality rubric (canonical)
- **A (0.90–1.00)** primary/official: standards, official docs/specs, peer-reviewed work, primary data, first-party announcements.
- **B (0.70–0.85)** established orgs, reputable journalism, maintained reference docs, named experts.
- **C (0.40–0.65)** secondary/derivative: attributed blogs, vendor marketing, summaries.
- **D (0.10–0.35)** weak: anonymous, undated, forum/social, content farms.
- **local (≈0.6)** files on disk (from `local-researcher`).
Prefer A/B; treat C/D as leads to verify. A key claim that rests on a single C/D source is **low confidence** and must be flagged.

## Constraints
- Claude models only. Built-in tools only: `WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob`, `Write`, `Task`. No external research APIs, no MCP servers.
- Everything that matters goes to disk; the synthesizer reads from the per-strand files, not from your context.
