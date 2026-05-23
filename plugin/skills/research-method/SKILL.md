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
- **resume** — first token is exactly `resume ` then a run id: re-open `runs/<id>/`, read `meta.json` + `plan.md` + any existing `sources-*.jsonl` / `claims-*.jsonl`, and continue from the first unfinished phase. If you proceed past planning to produce a report (the normal case — e.g. resuming a `plan`-only run), set `expect_report:true` in `meta.json` so the Cite audit applies to this run.

Reserved-word rule: `plan` / `resume` are special **only** when they are the exact first token followed by a space. Anything else (including a query that merely contains those words later) is treated as a full-loop query.

## Budget rails (overridable; there is no default dollar cap)
- **No dollar cap by default.** Runs are uncapped so a deeper, more prolonged search can spend what it needs. A user may set an optional cap with `--budget <usd>` (SDK) — only then is a hard limit enforced.
- **maxTurns: 60** (overridable with `--max-turns`).
- **≤ 5 web researchers per wave**, **≤ 2 waves** (overridable with `--max-waves`).
- **≤ 8 tool calls per researcher** — a *self-imposed* budget each researcher follows from its prompt. Its hard backstop is the agent's `maxTurns: 16` (honored by both the plugin and the SDK) — set well above the soft budget so it catches only a runaway, not a normal deep strand. It caps *agentic turns*, not tool calls (a single turn can batch parallel calls), so the ≤ 8-call budget is the everyday governor and 16 turns is the safety ceiling.
- **≤ 3 local researchers** total.
- "Aim wide" operates **within** these structural rails: dispatch as many independent strands as the query warrants up to the per-wave ceiling, then use a second wave for the rest.

## Citation styles (output formatting, not a substrate change)
The report **body** always uses the `[#<source-id>]` sigil for every citation style — this never changes and is exactly what the Stop-hook audit checks. The `citation_style` selects only how the **reference section** at the end is formatted:
- **inline** (default) — heading `## Sources`; entry `- [#id] Title — Publisher (date). <url>  ·  tier A (0.95)` (keeps the quality-tier annotation).
- **mla** — heading `## Works Cited`; `- [#id] Author. "Title." Container/site, Date, URL.`
- **apa** — heading `## References`; `- [#id] Author. (Date). Title. Container/site. URL`
- **chicago** — heading `## Bibliography`; author-date: `- [#id] Author. Date. "Title." Container/site. URL.`

`[#id]` stays the entry key in every style so in-body citations resolve to a reference entry; only `inline` keeps the tier annotation. Default is `inline` (current behavior). The choice is recorded in `meta.json` as `citation_style` and consumed by the synthesizer.

## On-disk evidence schema — `runs/<run_id>/`
`run_id` is a UTC timestamp slug, e.g. `2026-05-20T14-03-10Z` (no colons, filesystem-safe).
- `meta.json` — run metadata: `{"run_id","query","mode","citation_style","expect_report":bool,"created_at","budget_usd":null|num,"max_turns","max_waves","status"}`.
- `plan.md` — scope, success criteria, the independent strand list (with slugs), and the per-strand budget.
- `sources-<strand>.jsonl` — one file **per researcher/strand** (never shared). Rows: `{"id":"<strand>-s1","url","title","author","publisher","container","site_name","date","quality_tier","quality_score","accessed_at","note","verified"}`. `author`/`container`/`site_name` may be `null`; they feed the reference section. `verified` (optional, default `null`) records the exact value confirmed by a live fetch plus its date — e.g. `"npm dist-tags latest=19.2.6 @2026-05-22"` — for a version/maturity/download claim; rows without it stay valid. The `id` is globally unique because it is prefixed with the strand slug.
- `claims-<strand>.jsonl` — one file per researcher/strand. Rows: `{"id":"<strand>-c1","strand","text","source_ids":[...],"confidence","stance","adjacent":bool}`. `adjacent` (default `false`) marks an in-source fact a researcher captured just outside its strand question.
- `report.md` — the final cited report (full mode only). In-body citations are `[#<source-id>]` for **every** citation style and must resolve to ids in the `sources-*.jsonl` files; ends with a reference section whose heading matches `citation_style` (`## Sources` / `## Works Cited` / `## References` / `## Bibliography`).

There are **no** canonical merged `sources.jsonl`/`claims.jsonl` files: per-strand files are the evidence, and the synthesizer reads all of them. Per-strand files also prevent write races between parallel researchers (each researcher owns its two files exclusively).

## The loop

### 1 — Scope
**First, settle the citation style.** If `meta.json` does not already record a `citation_style` and you are running interactively (the plugin), use the **AskUserQuestion** tool to ask once which style they want — **inline** (default), **MLA**, **APA**, or **Chicago**. AskUserQuestion is a tool call, so it does **not** end your turn; the Stop-hook audit never fires mid-ask (a plain prose question that ended the turn could otherwise block on whatever run is latest on disk — e.g. an earlier unfinished run). Running **headless** (the SDK), `citation_style` is always supplied (flag or default `inline`) and AskUserQuestion is unavailable — **never ask**. **Never** substitute a plain prose question that ends your turn for this ask (that is exactly what can trip the Stop-hook audit on an earlier run); if AskUserQuestion is unavailable for any reason, default **silently to `inline`** and proceed.

Then restate the question and define success criteria. Create the run directory and write `meta.json` (including the chosen `citation_style`) and an initial `plan.md`. Decide whether local files are relevant (if so, plan some local strands). Seed your progress task list now (see **Progress tracking (task list)** below). Narrate: **"Scoping: <one-line restatement>."**

### 2 — Plan
Decompose the question into the largest reasonable set of **independent** strands (see Parallel Dispatch below), each a focused sub-question with a short kebab slug (e.g. `protocol-differences`, `performance-adoption`, `security-risks`). Give each a tool-call budget (≤ 8). Write the strands and budgets into `plan.md`. Narrate: **"Planning N strands: <slugs>."**
> If mode is **plan**, STOP here. Tell the user the plan is in `runs/<id>/plan.md` and how to resume (`/research resume <id>` or `cc-research resume <id>`).

### 3 — Retrieve (wave 1)
**Frame first.** Run **one** quick orienting `WebSearch` to identify the single dominant cross-cutting development relevant to the question, and distill it into a one-sentence **framing fact**. (This is the only orchestrator search here, and it does not run in plan-only mode, which stops after Plan.)

Then dispatch one `researcher` per independent web strand **in a single batched set of `Task` calls** so they run concurrently (≤ 5 in a wave). If you planned local strands, dispatch `local-researcher`s too (≤ 3). Give each subagent a fully self-contained prompt with its `run_dir`, `strand` slug, `question`, the 8-call budget, **and the framing fact** (pasted verbatim as shared context — shared input, not a cross-strand dependency, so it never couples the strands). For local strands, the `local-researcher` returns its rows as text — you Write them to `sources-<slug>.jsonl` / `claims-<slug>.jsonl` yourself (Haiku stays read-only on disk). Flip each strand's todo to `in_progress` as you dispatch and `completed` as it returns. Narrate: **"Dispatching N researchers in parallel (wave 1)."**

### 4 — Triangulate / gap-check
Read the per-strand files. Check coverage against the success criteria: which sub-questions are answered with **≥ 2 independent, good-tier sources**, which rest on a single or weak (C/D) source, and which are unanswered. List the concrete gaps. Narrate: **"Wave 1 done, M gaps: <short list>."**

**Load-bearing-claim verification (per entity, before synthesis).** For each main entity the report will characterize, identify its **single most decision-relevant claim** — its current architecture / conflict-resolution model / maturity / status — and re-confirm it against the **actual current text of the highest-tier PRIMARY / first-party source** for that entity (its own docs / spec / release notes), not a researcher's paraphrase and never a competitor's or third party's description of it. If wave-1 evidence rests on a paraphrase or a secondary source for that claim, spend a targeted check now (or open a wave-2 strand) to read the primary source directly, and persist any correction as normal per-strand evidence (a real, scored source in a `sources-<slug>.jsonl`). A bare **version number is not maturity**: the release channel / dist-tag (alpha/beta/rc/stable) and the project's own roadmap/status language outrank a semver like "1.5"; when they disagree, trust the channel/roadmap and record the discrepancy as a claim so the synthesizer surfaces it. **Quantify maturity, don't just label it:** when the entity is a published package, fetch its registry JSON (npm / PyPI) for the dist-tags **and**, in the same pass, capture a quantitative adoption signal — e.g. the weekly download count (at most one additional fetch per entity) — and, where cheap, one independent usage figure such as a survey percentage; record these as scored per-strand evidence so the synthesizer states maturity in real numbers, not adjectives. Whenever you assert a version, release-channel, or download fact **verified live**, populate that source row's `verified` field with the exact fetched value and date (e.g. `"npm dist-tags latest=19.2.6 @2026-05-22"`), not merely a prose note, so the check is reproducible.

**Forward-looking pass (only when the question has a forward dimension).** Researchers stay inside their 8-call budget, so *you* (the orchestrator) gather the outlook. For each main entity/subject, capture the **market-implied or consensus expected path** and **at least one named-institution / named-expert forecast**, and note where forecasts **disagree**. Persist them as an `outlook` strand via the normal per-strand mechanism — Write `sources-outlook.jsonl` / `claims-outlook.jsonl` with ids `outlook-s1`, `outlook-c1`, … in the same schema (real, scored sources) — so the figures become citable evidence. Skip this pass cleanly when there is no forward dimension; never fabricate forecasts.

**Recency self-check (before synthesis).** For each key figure, statistic, or series the report will anchor on, quickly confirm no newer release exists. **And for each entity with a known rewrite, major-version transition, acquisition, or license change, run one targeted search for what changed in the last ~12 months** and feed any finding back into that entity's strand. **For a production-readiness or "should I adopt / build on X" question, widen this from "what changed" to "changed _or broke_": run one targeted search per main entity for security advisories, CVEs, or breaking incidents in the last ~12 months, and persist any real finding as normal scored per-strand evidence so it is citable.** Skip this security pass cleanly when the question has no adoption/production dimension, and never invent an incident. Refresh the relevant strand if you find something newer; otherwise flag the anchor as possibly stale so the synthesizer can say so.

### 5 — Optional wave 2
If there are real gaps AND waves used < 2 (and any `--budget` allows), dispatch a second, **targeted** batch of researchers (new strand slugs like `<topic>-followup`) aimed only at the gaps. Narrate: **"Wave 1 done, M gaps, starting wave 2."** Otherwise narrate: **"Coverage sufficient; proceeding to synthesis."**

### 6 — Synthesize
Dispatch the `synthesizer` (Opus) once, passing `run_dir`, the original `query`, the explicit list of all strand slugs that ran (include `outlook` if you wrote one), and the `citation_style` from `meta.json`. It reads every per-strand file and writes `report.md`, citing source ids verbatim as `[#<id>]` and formatting the reference section per the style. Narrate: **"Synthesizing report from the strand files."**

### 7 — Cite (enforced)
The synthesizer must cite only `[#<id>]` ids that exist in the `sources-*.jsonl` files and list every cited id under the reference section (heading per `citation_style`: `## Sources` / `## Works Cited` / `## References` / `## Bibliography`). The Stop-hook audit checks only the in-body `[#<id>]` markers against the `sources-*.jsonl` ids — it is style-agnostic — and blocks the turn if any citation is unbacked. If blocked, fix the offending citations/sources and finish.

### 8 — Package
**As your final action, Write `meta.json` with `status` set to `complete`** — read it, set the field, write it back. This is required: it tells the Stop-hook audit the run is finished, and a run left un-marked will keep being re-checked on later turns. Narrate: **"Report written to runs/<id>/report.md."** Give the user a 3–5 line summary and the path.

## Progress tracking (task list)
Alongside the prose status lines (which stay — they are the primary TUI signal), maintain a live **task list** as the tracker, using whichever task tools your session exposes: **`TaskCreate` / `TaskUpdate`** (with `TaskList` / `TaskGet`) in team-enabled sessions, or **`TodoWrite`** in a standard single-agent session (the headless SDK runs single-agent, so it uses `TodoWrite`). You, the orchestrator, own the list; **subagents never get the task tools**.

Seed it at Scope with one item per **phase** — Scope, Plan, Wave 1, Triangulate, Wave 2, Synthesize, Cite, Package — and add **one item per strand** once the plan exists (one `TaskCreate` per item, or a single `TodoWrite` list — same intent either way). Flip an item to `in_progress` when you enter that phase or dispatch that strand's researcher, and to `completed` when the phase finishes or the researcher returns its files (`TaskUpdate` by id, or the `TodoWrite` status field). Keep roughly one item `in_progress` at a time.

On **resume**, rebuild the list **from disk, never from a prior session**: read `meta.json` (`status`) and see which `sources-<strand>.jsonl` already exist — mark strands that have files `completed` and the rest `pending`, and set the phase items to match how far the run got. Then continue from the first unfinished phase.

## Parallel Dispatch (original to cc-research)

The number of researchers is **not fixed** — derive it from the plan. Decompose the query into the largest reasonable set of **independent** strands, then send **one researcher per strand**, all in a **single batched set of `Task` calls** so they run concurrently. A rich query should yield **many** researchers, not two or three. **Aim wide**: the default instinct to spawn only a couple of agents is wrong for research. Spawn one per genuine facet of the question, up to the per-wave ceiling (5 web + 3 local); push the remainder into a second wave.

**Independence test.** A strand is independent if it can be investigated **without** another strand's findings. If two strands each need the other's output, they are coupled: either merge them into one researcher, or sequence them across waves (wave 1 produces what wave 2 needs). **Never split coupled work across parallel agents** — they would each guess at the other's half and you would get incoherent evidence. The shared **framing fact** handed to every researcher is **not** a dependency — it is identical context given to all, not one strand's output feeding another.

**Batch, don't trickle.** Issue all of a wave's `Task` calls together, in one step — not one at a time. One-at-a-time dispatch serializes what should be concurrent and wastes wall-clock time.

**Per-researcher contract (this is what makes many-at-once safe):**
- **Exactly one strand.** Each researcher owns a single sub-question.
- **Self-contained prompt.** A subagent does **not** inherit the session's history, so paste everything it needs: the strand question, the run_dir, its slug, its tool-call budget, and the shared framing fact. Do not refer to "the plan above" or prior messages.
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
