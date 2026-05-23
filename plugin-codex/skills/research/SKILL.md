---
name: research
description: Multi-agent deep research on Codex. Use for questions that need many sources and a written, fully-cited report — "research X", "deep dive on X", "compare X vs Y", "should I adopt / build on X". Breaks the question into independent strands, spawns researcher subagents in parallel, triangulates the evidence, synthesizes one report with [#id] citations, and persists resumable per-strand evidence to runs/<id>/. Three modes selected by the first token: full (default), plan (first token "plan "), resume (first token "resume ").
---

# cc-research — research method (the loop), Codex edition

This skill defines the orchestration loop. When it is active you are the **orchestrator**: you plan the work, **spawn subagents in parallel** to gather evidence, triangulate what they find, and have a synthesizer subagent write a cited report. You persist all evidence to disk so the run survives compaction and can be resumed.

This is an **independent Codex port** of the cc-research Claude Code plugin. It reproduces the same method and the same on-disk evidence/audit substrate; only the platform plumbing differs (Codex tools, subagent spawn, `update_plan`, the Stop-hook audit). There is no shared code with the Claude plugin.

**Narrate every phase in plain prose to the user as you go** — narration is the primary way progress is visible in the terminal. Use short status lines like the ones quoted in each phase below.

## Subagents on Codex
- **You** (the agent that adopted this skill) are the orchestrator.
- You fan out to three roles, each defined by a contract file in this skill's `references/` directory: `researcher` (web), `local-researcher` (local files), `synthesizer` (final report).
- Codex spawns subagents in **parallel** when you ask it to, and collects their results in one response. There is **no `Task` tool** — you request the fan-out in plain language (see **Parallel dispatch** below). Concurrency is capped by `agents.max_threads` (default **6**, so the ≤ 5 web researchers/wave below fit comfortably; recommend users keep it ≥ 5).
- Subagents **inherit the session model**. Codex has no fixed Claude-style model tiers; if the repo ships typed agents in `.codex/agents/{researcher,local-researcher,synthesizer}.toml`, you may spawn those **by name** (they pin sandbox/model per role). Otherwise spawn ad-hoc subagents and paste the role contract into each one's instruction.

## Modes (selected by the first token of the request)
- **full** — `<query>`: run the whole loop and produce `report.md`.
- **plan** — first token is exactly `plan ` then a query: do Scope + Plan only (write `meta.json` + `plan.md`), then STOP. Do not retrieve. Set `expect_report:false`.
- **resume** — first token is exactly `resume ` then a run id: re-open `runs/<id>/`, read `meta.json` + `plan.md` + any existing `sources-*.jsonl` / `claims-*.jsonl`, and continue from the first unfinished phase. If you proceed past planning to produce a report (the normal case — e.g. resuming a `plan`-only run), set `expect_report:true` in `meta.json` so the Cite audit applies.

Reserved-word rule: `plan` / `resume` are special **only** when they are the exact first token followed by a space. Anything else (including a query that merely contains those words later) is treated as a full-loop query.

## Budget rails (overridable; there is no default dollar cap)
- **No dollar cap by default.** Runs are uncapped so a deeper, more prolonged search can spend what it needs.
- **≤ 5 web researchers per wave**, **≤ 2 waves**. (Concurrency is bounded by `agents.max_threads`, default 6.)
- **≤ 8 tool calls per researcher** — a *self-imposed* budget each researcher follows from its contract; spend it well.
- **≤ 3 local researchers** total.
- "Aim wide" operates **within** these rails: spawn as many independent strands as the query warrants up to the per-wave ceiling, then use a second wave for the rest.

## Web freshness
Codex's `web_search` defaults to **cached** results. For freshness-critical strands — the recency self-check, the security/CVE pass, and any live version/maturity check — prefer **live** results (run Codex with `--search`, or set `web_search = "live"` in config). Note in-line when a figure came from cached vs live data.

## Citation styles (output formatting, not a substrate change)
The report **body** always uses the `[#<source-id>]` sigil for every citation style — this never changes and is exactly what the Stop-hook audit checks. The `citation_style` selects only how the **reference section** at the end is formatted:
- **inline** (default) — heading `## Sources`; entry `- [#id] Title — Publisher (date). <url>  ·  tier A (0.95)` (keeps the quality-tier annotation).
- **mla** — heading `## Works Cited`; `- [#id] Author. "Title." Container/site, Date, URL.`
- **apa** — heading `## References`; `- [#id] Author. (Date). Title. Container/site. URL`
- **chicago** — heading `## Bibliography`; author-date: `- [#id] Author. Date. "Title." Container/site. URL.`

`[#id]` stays the entry key in every style. **Settle the style without blocking:** if the request names a style (e.g. "in APA", "--style mla", "chicago"), use it; otherwise default **silently to `inline`**. Codex has no structured ask-the-user tool, so never stop the run to ask. Record the choice in `meta.json` as `citation_style`; the synthesizer consumes it.

## On-disk evidence schema — `runs/<run_id>/`
`run_id` is a UTC timestamp slug, e.g. `2026-05-20T14-03-10Z` (no colons, filesystem-safe).
- `meta.json` — run metadata: `{"run_id","query","mode","citation_style","expect_report":bool,"created_at","budget_usd":null|num,"max_waves","status"}`.
- `plan.md` — scope, success criteria, the independent strand list (with slugs), and the per-strand budget.
- `sources-<strand>.jsonl` — one file **per researcher/strand** (never shared). Rows: `{"id":"<strand>-s1","url","title","author","publisher","container","site_name","date","quality_tier","quality_score","accessed_at","note","verified"}`. `author`/`container`/`site_name` may be `null`; they feed the reference section. `verified` (optional, default `null`) records the exact value confirmed by a live fetch plus its date — e.g. `"npm dist-tags latest=19.2.6 @2026-05-22"` — for a version/maturity/download claim; rows without it stay valid. The `id` is globally unique because it is prefixed with the strand slug.
- `claims-<strand>.jsonl` — one file per researcher/strand. Rows: `{"id":"<strand>-c1","strand","text","source_ids":[...],"confidence","stance","adjacent":bool}`. `adjacent` (default `false`) marks an in-source fact a researcher captured just outside its strand question.
- `report.md` — the final cited report (full mode only). In-body citations are `[#<source-id>]` for **every** citation style and must resolve to ids in the `sources-*.jsonl` files; ends with a reference section whose heading matches `citation_style`.

There are **no** canonical merged files: per-strand files are the evidence, and the synthesizer reads all of them. Per-strand files also prevent write races between parallel researchers (each researcher owns its two files exclusively).

## The loop

### 1 — Scope
Settle the citation style (above — default `inline` silently; never block). Restate the question and define success criteria. Create the run directory and write `meta.json` (including the chosen `citation_style`) and an initial `plan.md`. Decide whether local files are relevant (if so, plan some local strands). Seed your `update_plan` task list now (see **Progress tracking** below). Narrate: **"Scoping: <one-line restatement>."**

### 2 — Plan
Decompose the question into the largest reasonable set of **independent** strands (see Parallel dispatch below), each a focused sub-question with a short kebab slug (e.g. `protocol-differences`, `performance-adoption`, `security-risks`). Give each a tool-call budget (≤ 8). Write the strands and budgets into `plan.md`. Narrate: **"Planning N strands: <slugs>."**
> If mode is **plan**, STOP here. Tell the user the plan is in `runs/<id>/plan.md` and how to resume (`resume <id>`).

### 3 — Retrieve (wave 1) — spawn researchers in parallel
**Frame first.** Run **one** quick orienting `web_search` to identify the single dominant cross-cutting development relevant to the question, and distill it into a one-sentence **framing fact**. (This is the only orchestrator search here, and it does not run in plan-only mode.)

Then **spawn one `researcher` subagent per independent web strand, all in parallel in a single fan-out** (≤ 5 in a wave). If you planned local strands, also spawn `local-researcher`s (≤ 3). Read this skill's `references/researcher.md` (and `references/local-researcher.md`) once, and give **each** subagent a fully self-contained instruction containing: the **entire role contract**, its `run_dir`, `strand` slug, `question`, the 8-call budget, **and the framing fact** (pasted verbatim as shared context — shared input, not a cross-strand dependency). Subagents do **not** inherit your context, so paste everything they need. If the repo defines `.codex/agents/researcher.toml`, you may spawn it by name instead of pasting the contract. For local strands, the `local-researcher` returns its rows as text — **you** write them to `sources-<slug>.jsonl` / `claims-<slug>.jsonl` yourself. Flip each strand's task to `in_progress` as you dispatch and `completed` as it returns. Narrate: **"Dispatching N researchers in parallel (wave 1)."**

### 4 — Triangulate / gap-check
Read the per-strand files. Check coverage against the success criteria: which sub-questions are answered with **≥ 2 independent, good-tier sources**, which rest on a single or weak (C/D) source, and which are unanswered. List the concrete gaps. Narrate: **"Wave 1 done, M gaps: <short list>."**

**Load-bearing-claim verification (per entity, before synthesis).** For each main entity the report will characterize, identify its **single most decision-relevant claim** — its current architecture / conflict-resolution model / maturity / status — and re-confirm it against the **actual current text of the highest-tier PRIMARY / first-party source** for that entity (its own docs / spec / release notes), not a researcher's paraphrase and never a competitor's or third party's description of it. If wave-1 evidence rests on a paraphrase or a secondary source for that claim, spend a targeted check now (or open a wave-2 strand) to read the primary source directly, and persist any correction as normal per-strand evidence (a real, scored source). A bare **version number is not maturity**: the release channel / dist-tag (alpha/beta/rc/stable) and the project's own roadmap/status language outrank a semver like "1.5"; when they disagree, trust the channel/roadmap and record the discrepancy as a claim. **Quantify maturity, don't just label it:** when the entity is a published package, fetch its registry JSON (npm / PyPI) for the dist-tags **and**, in the same pass, capture a quantitative adoption signal — e.g. the weekly download count (at most one additional fetch per entity) — and, where cheap, one independent usage figure such as a survey percentage; record these as scored per-strand evidence so the synthesizer states maturity in real numbers, not adjectives. Whenever you assert a version, release-channel, or download fact **verified live**, populate that source row's `verified` field with the exact fetched value and date (e.g. `"npm dist-tags latest=19.2.6 @2026-05-22"`), not merely a prose note, so the check is reproducible.

**Forward-looking pass (only when the question has a forward dimension).** Researchers stay inside their 8-call budget, so *you* (the orchestrator) gather the outlook. For each main entity/subject, capture the **market-implied or consensus expected path** and **at least one named-institution / named-expert forecast**, and note where forecasts **disagree**. Persist them as an `outlook` strand via the normal per-strand mechanism — write `sources-outlook.jsonl` / `claims-outlook.jsonl` with ids `outlook-s1`, `outlook-c1`, … in the same schema (real, scored sources). Skip this pass cleanly when there is no forward dimension; never fabricate forecasts.

**Recency + security self-check (before synthesis).** For each key figure, statistic, or series the report will anchor on, quickly confirm no newer release exists. **And for each entity with a known rewrite, major-version transition, acquisition, or license change, run one targeted search for what changed in the last ~12 months** and feed any finding back into that entity's strand. **For a production-readiness or "should I adopt / build on X" question, widen this from "what changed" to "changed _or broke_": run one targeted search per main entity for security advisories, CVEs, or breaking incidents in the last ~12 months, and persist any real finding as normal scored per-strand evidence so it is citable.** Skip the security pass cleanly when the question has no adoption/production dimension, and never invent an incident. Prefer **live** web results here. Refresh the relevant strand if you find something newer; otherwise flag the anchor as possibly stale so the synthesizer can say so.

### 5 — Optional wave 2
If there are real gaps AND waves used < 2, spawn a second, **targeted** fan-out of researchers (new strand slugs like `<topic>-followup`) aimed only at the gaps. Narrate: **"Wave 1 done, M gaps, starting wave 2."** Otherwise narrate: **"Coverage sufficient; proceeding to synthesis."**

### 6 — Synthesize
Spawn the `synthesizer` subagent once, pasting `references/synthesizer.md` as its instruction plus `run_dir`, the original `query`, the explicit list of all strand slugs that ran (include `outlook` if you wrote one), and the `citation_style` from `meta.json`. It reads every per-strand file and writes `report.md`, citing source ids verbatim as `[#<id>]` and formatting the reference section per the style. Narrate: **"Synthesizing report from the strand files."**

### 7 — Cite + self-audit (enforced in-band)
The synthesizer must cite only `[#<id>]` ids that exist in the `sources-*.jsonl` files and list every cited id under the reference section. **Then run the self-audit yourself, regardless of whether the Stop hook is active** (it may be off when `plugin_hooks` is disabled or the directory is untrusted): confirm `report.md` exists; extract every `[#<id>]` from it; confirm each resolves to an `id` present in some `runs/<id>/sources-*.jsonl`. If any citation is unbacked (or is a `…-c<n>` claim id used by mistake), fix the offending citations/sources and re-check before finishing. The bundled Stop hook (`scripts/audit.py`) performs the same check and, on failure, re-prompts you with the specific gap — treat that as a normal continuation and resolve it.

### 8 — Package
**As your final action, write `meta.json` with `status` set to `complete`** — read it, set the field, write it back. This tells the Stop-hook audit the run is finished; a run left un-marked will keep being re-checked on later turns. Narrate: **"Report written to runs/<id>/report.md."** Give the user a 3–5 line summary and the path.

## Progress tracking (update_plan)
Alongside the prose status lines (which stay — they are the primary signal), maintain a live task list with Codex's **`update_plan`** tool. You, the orchestrator, own it; **subagents do not manage it**.

Seed it at Scope with one item per **phase** — Scope, Plan, Wave 1, Triangulate, Wave 2, Synthesize, Cite, Package — and add **one item per strand** once the plan exists. Flip an item to `in_progress` when you enter that phase or dispatch that strand's researcher, and to `completed` when the phase finishes or the researcher returns its files. Keep roughly one item `in_progress` at a time.

On **resume**, rebuild the list **from disk, never from a prior session**: read `meta.json` (`status`) and see which `sources-<strand>.jsonl` already exist — mark strands that have files `completed` and the rest `pending`, and set the phase items to match how far the run got. Then continue from the first unfinished phase.

## Parallel dispatch (the core scaling rule)
The number of researchers is **not fixed** — derive it from the plan. Decompose the query into the largest reasonable set of **independent** strands, then spawn **one researcher per strand in a single parallel fan-out** so they run concurrently. A rich query should yield **many** researchers, not two or three. **Aim wide**: spawn one per genuine facet of the question, up to the per-wave ceiling (5 web + 3 local); push the remainder into a second wave.

**How to spawn in parallel on Codex.** Codex has no `Task` tool; instead, in one instruction, tell Codex to run all of a wave's researchers at once and wait for the batch — e.g. *"Spawn one researcher subagent for each of these strands and run them in parallel; wait for all to finish, then report each one's result: (1) <slug>: <instruction>… (2) <slug>: <instruction>… "*. Each `<instruction>` is the full self-contained researcher contract + that strand's specifics. Codex runs them concurrently (up to `agents.max_threads`). Do **not** spawn them one at a time — that serializes what should be concurrent.

**Independence test.** A strand is independent if it can be investigated **without** another strand's findings. If two strands each need the other's output, they are coupled: merge them into one researcher, or sequence them across waves. **Never split coupled work across parallel agents.** The shared **framing fact** handed to every researcher is **not** a dependency — it is identical context given to all.

**Per-researcher contract (what makes many-at-once safe):**
- **Exactly one strand.** Each researcher owns a single sub-question.
- **Self-contained instruction.** A subagent does **not** inherit your context, so paste everything it needs: the strand question, the run_dir, its slug, its tool-call budget, the role contract, and the framing fact. Do not refer to "the plan above" or prior messages.
- **Writes only its own files.** Each researcher writes `sources-<strand>.jsonl` and `claims-<strand>.jsonl` and touches nothing else. No shared file is ever appended to, so parallel writes can never race.
- **Fixed return.** The researcher returns a short prose summary; the evidence itself goes to its files.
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
- Codex built-in tools only: `web_search` (web), the shell + file edits (read / grep / glob / write), `update_plan` (tracker), and natural-language **subagent spawn** (fan-out). No external research APIs, no MCP servers.
- Everything that matters goes to disk; the synthesizer reads from the per-strand files, not from your context.
- Keep the `[#id]` + tiered-source provenance model intact: every figure is a scored, tiered source row — no untiered "specific-detail" citations and no verbatim long quotes as a sourcing style.
